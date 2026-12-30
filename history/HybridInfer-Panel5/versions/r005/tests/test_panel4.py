"""Public CPU interfaces introduced by the fourth BenchRSI study."""
from copy import deepcopy
from itertools import combinations
import random
import unittest

from hybridinfer import ContinuousBatcher, Engine, EngineConfig
from hybridinfer.core.cache import encode_ids


class ServingPolicies(unittest.TestCase):
    def make_engine(self, **kwargs):
        e = Engine(EngineConfig(**kwargs), packed_decode=True)
        self.addCleanup(e.close)
        return e

    def test_invalidate_retains_active_cursor_and_surviving_lru(self):
        for reverse in (False, True):
            e = self.make_engine(prefix_capacity=5)
            for k in ([2], [2, 3], [2, 4], [7], [8]):
                e.prime(k)
            e.admit([[2, 3]], ["a"])
            a, b, c = (encode_ids(x, e.config) for x in ([2], [7], [8]))
            for key in ([b, c, b] if reverse else [c, b, c]):
                e.prefixes.match(key)
            state = e.export_state()
            expected = e.decode(1024)
            e.import_state(state)
            for wrong in ([a, b""], [a, b"x"], [a, bytearray(a)], (a,)):
                with self.assertRaises(ValueError):
                    e.prefixes.invalidate(wrong)
                self.assertEqual(state, e.export_state())
            keys = [k for k in e.prefixes.entries if k.startswith(a)]
            removed = e.prefixes.invalidate([a, a, encode_ids([2, 4], e.config)])
            self.assertEqual(removed, keys)
            self.assertEqual(e.prefixes.invalidate([a]), [])
            self.assertTrue(e.health())
            e.import_state(e.export_state())
            for n in range(10, 14):
                e.prime([n])
            self.assertNotIn(c if reverse else b, e.prefixes.entries)
            self.assertEqual(e.decode(1024), expected)
            self.assertTrue(e.health())

    def test_invalidate_probe_collisions_and_mixed_lengths(self):
        e = self.make_engine(prefix_capacity=20)
        for i in range(16):
            e.prime([7, i // 2, i % 2, 3])
        roots = [encode_ids([7, i, 0], e.config) for i in range(8)]
        before = list(e.prefixes.entries)
        self.assertEqual(e.prefixes.invalidate(roots), before[::2])
        self.assertEqual(list(e.prefixes.entries), before[1::2])
        self.assertEqual(e.prefixes.invalidate(roots + [encode_ids([7], e.config)]), before[1::2])
        self.assertTrue(e.health())

    def test_invalidate_reads_same_roots_it_validates(self):
        class Shifted(list):
            def __getitem__(self, i):
                return b""

        e = self.make_engine()
        e.prime([7])
        e.prime([8])
        key = encode_ids([7], e.config)
        self.assertEqual(e.prefixes.invalidate(Shifted([key])), [key])
        self.assertEqual(list(e.prefixes.entries), [encode_ids([8], e.config)])

    def test_submit_group_rollback_and_mutable_input(self):
        for chunk in (False, True):
            q = ContinuousBatcher(self.make_engine(prefill_chunk=4), chunked_prefill=chunk)
            control = ContinuousBatcher(self.make_engine(prefill_chunk=4), chunked_prefill=chunk)
            q.submit(1, [5] * 17, 1024)
            q.tick()
            before = q.export_state()
            control.import_state(before)

            def bad():
                yield (2, [5], 1024, None)
                yield (3, [6], 1024, None)
                raise RuntimeError("last row")

            def nested():
                yield (2, [5], 1024, None)
                q.submit_group([])

            for it in (bad(), nested()):
                with self.assertRaises(RuntimeError):
                    q.submit_group(it)
                self.assertEqual(q.export_state(), before)
            for row in ((1, [2], 1024, None), (3, [True], 1024, None),
                        (3, [2], False, None), (3, [2], 1024, 256)):
                with self.assertRaises((ValueError, TypeError)):
                    q.submit_group([(2, [2], 1024, None), row])
                self.assertEqual(q.export_state(), before)

            def stream():
                x = [3]
                yield (2, x, 1024, None)
                x.append(4)
                yield ("2", x, 1024, None)
                x.clear()

            q.submit_group(stream())
            control.submit(2, [3], 1024)
            control.submit("2", [3, 4], 1024)
            x = [6, 8]
            q.submit_group([(i, x, 1024, None) for i in (4, 5)])
            for i in (4, 5):
                control.submit(i, x, 1024)
            x.clear()
            self.assertEqual(q.export_state(), control.export_state())
            q.import_state(q.export_state())
            for _ in range(10):
                self.assertEqual(q.tick(), control.tick())
            self.assertTrue(q.engine.health())

    def test_group_iterator_cannot_write_through_scheduler(self):
        q = ContinuousBatcher(self.make_engine())
        q.submit(3, [3], 1024)
        q.tick()
        state = q.export_state()
        for write in (lambda: q.submit(4, [3], 1024), lambda: q.cancel(3),
                      lambda: q.cancel_many([3]), q.tick, lambda: q.import_state(state)):
            def rows():
                yield (4, [4], 1024, None)
                write()
            with self.assertRaisesRegex(RuntimeError, "write during"):
                q.submit_group(rows())
            self.assertEqual(q.export_state(), state)
        q.submit_group([(4, [4], 1024, None)])
        self.assertIn(4, q.pending)

    def test_restore_repeated_pages_and_last_failure(self):
        import torch
        from hybridinfer.core.snapshot import load_pages, pack_page
        from hybridinfer.core.cache import WindowPages

        e = self.make_engine()
        for dtype in (torch.float16, torch.bfloat16, torch.float32, torch.float64):
            pages = WindowPages(e.config, torch.device("cpu"), dtype)
            a, b = [pack_page(pages.data[0] + i) for i in (1, 2)]
            load_pages([a, a, b, b, a.encode()], pages)
            pages.data[0].zero_()
            for slot, val in enumerate((0, 1, 2, 2, 1, 0)):
                self.assertTrue((pages.data[slot] == val).all())
            bad = pack_page(pages.data[0] + float("inf"))
            for last in (bad, False, "!", a[:-4], a + "!", bytearray(a.encode())):
                with self.assertRaises(ValueError):
                    load_pages([a, b, last], pages)
            self.assertFalse(any(pages.refs))
        q = ContinuousBatcher(e, chunked_prefill=True)
        q.submit(1, [3, 4], 1024)
        q.tick()
        original = q.export_state()
        expected = q.tick()
        q.import_state(original)
        current = e.pages
        invalid = deepcopy(original)
        invalid["engine"]["pages"][-1] = "!"
        with self.assertRaises(ValueError):
            q.import_state(invalid)
        self.assertIs(e.pages, current)
        self.assertEqual(q.export_state(), original)
        self.assertEqual(q.tick(), expected)
        q.import_state(original)
        self.assertEqual(q.tick(), expected)
        self.assertTrue(e.health())

    def test_page_exact_type_and_capacity(self):
        import torch
        from hybridinfer.core.snapshot import load_pages, pack_page
        from hybridinfer.core.cache import WindowPages

        class Pretend(type):
            def __eq__(cls, other):
                return True

        class Bad(bytes, metaclass=Pretend):
            pass

        class Hidden(list):
            def __len__(self):
                return 0

        e = self.make_engine()
        for dtype in (torch.float32, torch.float64):
            pool = WindowPages(e.config, torch.device("cpu"), dtype)
            x = pack_page(pool.data[0])
            self.assertIsNone(load_pages([], pool))
            for pages in ([Bad(x.encode())], Hidden([x] * (pool.capacity + 1))):
                with self.assertRaises(ValueError):
                    load_pages(pages, pool)

    def test_packet_contract_and_precision(self):
        from hybridinfer.core.timing import batch_gaps

        self.assertEqual(batch_gaps([[(100, 1)], [(0, 1)]]), (None,) * 4)
        self.assertEqual(batch_gaps([[(100, 2)], [(0, 1)]]), (0,) * 4)
        for n, p99 in ((98, 7), (99, 0)):
            traces = [[(4, n), (4, 1), (11, 1)], [(0, 1)]]
            self.assertEqual(batch_gaps(traces), (0, 0, p99, 7))
        for n in (99, 100, 101, 10**400):
            self.assertEqual(batch_gaps([[(0, n), (2**60 - 1, 2)]]), (0, 0, 0, 2**60 - 1))
        for bad in ((0, True), (2**60, 128), (0, 0), (-1, 128), [1, 128]):
            with self.assertRaises(ValueError):
                batch_gaps([[(0, 128), (0, 128), bad]])
        self.assertEqual(batch_gaps([[(0, 128), (7, 128)]]), (0, 0, 0, 7))

    def test_gaps_match_token_expansion_in_one_request_at_a_time(self):
        from hybridinfer.core.timing import batch_gaps

        rng = random.Random(438)
        for n in [10, 256, 1024, 2048, 4096]:
            rows, gaps = [], []
            for _ in range(3):
                row, delivered, t = [], [], 0
                for _ in range(n):
                    t += rng.choice((0, 1, 3, 12))
                    k = rng.randint(1, 4)
                    delivered.extend([t] * k)
                    row.append((t, k))
                gaps.extend(b - a for a, b in zip(delivered, delivered[1:]))
                rows.append(row)
            gaps.sort()
            self.assertEqual(batch_gaps(rows), tuple(
                gaps[(p * len(gaps) - 1) // 100] for p in (50, 90, 99, 100)))

    def test_wave_order_against_exhaustive_subsets(self):
        from hybridinfer.core.scheduler import plan_wave

        rng = random.Random(773)
        for _ in range(800):
            slots = rng.randrange(1, 9)
            budget = rng.randrange(20)
            costs = [rng.randrange(7) for _ in range(rng.randrange(1, 12))]
            valid = [(0, *tail) for k in range(min(slots, len(costs)))
                     for tail in combinations(range(1, len(costs)), k)
                     if costs[0] + sum(costs[j] for j in tail) <= budget]
            want = min(valid, key=lambda v: (-len(v), v), default=())
            before = costs.copy()
            self.assertEqual(plan_wave(costs, slots, budget), want)
            self.assertEqual(costs, before)
        self.assertEqual(plan_wave([1, 5, 3, 2, 0], 4, 6), (0, 2, 3, 4))
        self.assertEqual(plan_wave([1, 5] + [2] * 4094, 8, 6), (0, 2, 3))
        self.assertEqual(plan_wave([2, 0, 0], 3, 2), (0, 1, 2))
        self.assertEqual(plan_wave([3, 0, 0], 3, 2), ())
        for args in (([9, True], 1, 2), ([0, 1, False], 1, 2), ([], True, 4), ([], 1, -1)):
            with self.assertRaises(ValueError):
                plan_wave(*args)
