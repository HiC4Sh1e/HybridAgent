"""Interchangeable execution policies on the experimental CPU branch."""
import unittest

from hybridinfer import Engine, EngineConfig, ContinuousBatcher
from hybridinfer.core.routes import Routes
from hybridinfer.core.cache import encode_ids


class PolicyTests(unittest.TestCase):
    policies = (None, Routes("X", "X"), Routes("Y", "Y"), Routes("X", "Y"), Routes("Y", "X"))

    def engine(self):
        engine = Engine(EngineConfig(prefix_capacity=6, prefill_chunk=4), packed_decode=True)
        self.addCleanup(engine.close)
        return engine

    def test_routes(self):
        with self.assertRaises(ValueError):
            Routes("X", "x")
        with self.assertRaises(ValueError):
            Routes("X", "Y").select(1)

    def test_root_revoke_rollback_and_continuation(self):
        e = self.engine()
        for ids in ([1], [1, 2], [3], [4]):
            e.prime(ids)
        e.admit([[1, 2]], ["live"])
        state = e.export_state()
        expected = e.decode(1024)
        root = encode_ids([1], e.config)
        for route in self.policies:
            e.import_state(state)
            with self.assertRaises(ValueError):
                e.prefixes.invalidate([root, b""], route=route)
            self.assertEqual(e.export_state(), state)
            keys = [k for k in e.prefixes.entries if k.startswith(root)]
            self.assertEqual(e.prefixes.invalidate([root, root], route=route), keys)
            e.import_state(e.export_state())
            self.assertEqual(e.decode(1024), expected)
            self.assertTrue(e.health())

    def test_fanout_reentry_rollback_and_aliases(self):
        for chunk in (False, True):
            q = ContinuousBatcher(self.engine(), chunked_prefill=chunk)
            q.submit("running", [3], 1024)
            q.tick()
            q.submit("long", [5] * 25, 1024)
            q.tick()
            before = q.export_state()
            for route in self.policies:
                q.import_state(before)

                def broken():
                    yield (7, [2], 1024, None)
                    q.cancel("running")

                with self.assertRaises(RuntimeError):
                    q.submit_group(broken(), route=route)
                self.assertEqual(q.export_state(), before)

                def mutable():
                    prompt = [2, 3]
                    yield (7, prompt, 1024, None)
                    prompt[1] = 4
                    yield (8, prompt, 1024, None)

                q.submit_group(mutable(), route=route)
                self.assertNotEqual(q.pending[7].ids, q.pending[8].ids)
                a, b = [1], [2]
                q.submit_group([(10 + i, x, 1024, None)
                                for i, x in enumerate([a, b, a, b])], route=route)
                a.clear()
                q.cancel(10)
                self.assertTrue(q.pending[12].ids)
                snapshot = q.export_state()
                events = q.tick()
                q.import_state(snapshot)
                self.assertEqual(q.tick(), events)

    def test_page_fifo_and_corrupt_retry(self):
        import torch
        from copy import deepcopy
        from hybridinfer.core import snapshot, cache

        e = self.engine()
        q = ContinuousBatcher(e, chunked_prefill=True)
        q.submit(7, [1, 3], 1024)
        q.tick()
        state = q.export_state()
        expected = q.tick()
        bad = deepcopy(state)
        bad["engine"]["pages"][-1] = "!"
        for policy in self.policies:
            q.import_state(state)
            with self.assertRaises(ValueError):
                q.import_state(bad, route=policy, migrating=True)
            self.assertEqual(q.export_state(), state)
            self.assertEqual(q.tick(), expected)
            q.import_state(state, route=policy, migrating=True)
            self.assertEqual(q.tick(), expected)
            pool = cache.WindowPages(EngineConfig(max_batch_size=16),
                                     torch.device("cpu"), torch.float32)
            strings = [snapshot.pack_page(pool.data[0] + i + 1) for i in range(9)]
            snapshot.load_pages(strings + [strings[8], strings[0], strings[0].encode()],
                                pool, route=policy, migrating=True)
            pool.data[8].zero_()
            for i, value in enumerate((9, 1, 1), 9):
                self.assertTrue((pool.data[i] == value).all())
            self.assertFalse(any(pool.refs))

    def test_shrinking_hints_never_skip_validation(self):
        from hybridinfer.core.timing import batch_gaps

        for route in self.policies:
            for hint in (True, False):
                def gaps(rows):
                    return batch_gaps(rows, route=route, shrinking=hint)

                for n, p99 in ((98, 7), (99, 0)):
                    self.assertEqual(gaps([[(3, n), (3, 1), (10, 1)], [(0, 1)]]),
                                     (0, 0, p99, 7))
                row = [(9, 10**400), (12, 128), (15, False)]
                with self.assertRaises(ValueError):
                    gaps([row])
                row[-1] = (15, 17)
                self.assertEqual(gaps([row]), (0, 0, 0, 3))

    def test_budget_compression(self):
        from itertools import combinations, product
        from hybridinfer.core.scheduler import plan_wave

        for route in self.policies:
            for costs, slots, budget, expected in (
                ([64, 63] + [65] * 3063 + [9] * 7, 8, 127, (0, *range(3065, 3072))),
                ([64] + [9] * 383, 8, 127, tuple(range(8))),
                ([1, 5, 3, 2, 0], 4, 6, (0, 2, 3, 4)),
                ([1, 5, 3, 2, 0], 3, 6, (0, 1, 4)),
                ([1, 0, 0], 3, 0, ()),
                ([1, 0, 0], 3, 1, (0, 1, 2)),
                ([1, 0, 0], 3, 2, (0, 1, 2)),
            ):
                copy = costs[:]
                self.assertEqual(plan_wave(costs, slots, budget, route=route), expected)
                self.assertEqual(copy, costs)
                with self.assertRaises(ValueError):
                    plan_wave(costs + [False], slots, budget, route=route)
        for rows in product((0, 1, 3), repeat=5):
            for budget in range(7):
                allowed = (ids for size in range(4, 0, -1)
                           for ids in combinations(range(5), size)
                           if ids[0] == 0 and sum(rows[i] for i in ids) <= budget)
                expected = next(allowed, ())
                for route in self.policies:
                    self.assertEqual(plan_wave(list(rows), 4, budget, route=route), expected)
