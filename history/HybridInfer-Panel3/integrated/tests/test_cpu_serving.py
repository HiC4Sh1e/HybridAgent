"""Contract checks for the local single-owner continuous serving path."""
import random
import unittest

import torch

from hybridinfer import ContinuousBatcher, Engine, EngineConfig
from hybridinfer.core.cache import Cursor, PrefixStore, encode_ids


class BulkLookupTests(unittest.TestCase):
    def test_order_after_interleaved_duplicates_and_restore(self):
        engine = Engine(EngineConfig(prefix_capacity=3, max_batch_size=8))
        self.addCleanup(engine.close)
        for p in ([1], [1, 2], [3]):
            engine.prime(p)
        snap = engine.export_state()
        engine.clear_prefixes()
        engine.import_state(snap)
        self.assertEqual(engine.admit([[1], [1, 2], [1], [1, 4]]), [1, 2, 1, 1])
        engine.prime([4])
        self.assertNotIn(encode_ids([3], engine.config), engine.prefixes.entries)
        self.assertTrue(engine.health())

    def test_identity_and_lru_in_both_lookup_paths(self):
        rng = random.Random(4092)
        for count in (0, 1, 8, 16, 128):
            plain, bulk = PrefixStore(count, None), PrefixStore(count, None)
            for i in range(count):
                key = bytes([0, i, 3, 4]) + bytes(64 + 4 * (i % 2))
                plain.entries[key] = Cursor(i, len(key) // 4, None)
            bulk.entries.update(plain.entries)
            pool = list(plain.entries) + [bytes(72)]
            for width in (0, 1, 2, 4, 8):
                for _ in range(24):
                    keys = [rng.choice(pool) + bytes(4 * rng.randrange(2)) for _ in range(width)]
                    expected = [plain.match(k) for k in keys]
                    actual = bulk.match_many(keys)
                    self.assertEqual(len(expected), len(actual))
                    self.assertTrue(all(x is y for x, y in zip(expected, actual)))
                    self.assertEqual(list(plain.entries), list(bulk.entries))


class BatchCancelTests(unittest.TestCase):
    def test_bad_input_is_atomic_and_bool_is_not_a_request_id(self):
        e = Engine(EngineConfig(prefill_chunk=2))
        self.addCleanup(e.close)
        q = ContinuousBatcher(e, chunked_prefill=True)
        q.submit(1, [1, 2, 3, 4], max_new_tokens=1024)
        q.submit("1", [1, 2], max_new_tokens=1024)
        self.assertEqual(q.tick(), [])
        before = q.export_state()

        def broken():
            yield 1
            raise LookupError("stream interrupted")

        with self.assertRaises(LookupError):
            q.cancel_many(broken())
        with self.assertRaises(TypeError):
            q.cancel_many([1, True])
        with self.assertRaises(TypeError):
            q.cancel(True)
        self.assertEqual(q.export_state(), before)
        self.assertEqual(q.cancel_many(iter(["1", 2, "1"])), [True, False, False])
        self.assertIsNotNone(q._partial)
        self.assertEqual(q.cancel_many((1, 1)), [True, False])
        self.assertIsNone(q._partial)
        self.assertFalse(q.busy)
        self.assertTrue(e.health())

    def test_cancel_with_dirty_rows(self):
        e = Engine(EngineConfig(), packed_decode=True)
        self.addCleanup(e.close)
        q = ContinuousBatcher(e)
        for i in range(4):
            q.submit(i, [2, 3, i], max_new_tokens=1024)
        q.tick()
        q.tick()
        self.assertEqual(q.cancel_many([1, 2, 1, 9]), [True, True, False, False])
        self.assertEqual(e.active_ids, (0, 3))
        self.assertEqual([event.request_id for event in q.tick()], [0, 3])
        self.assertTrue(e.health())


class RecoveryTests(unittest.TestCase):
    def test_reject_equal_wrong_types_without_state_change(self):
        from copy import deepcopy

        e = Engine(EngineConfig(prefill_chunk=2))
        self.addCleanup(e.close)
        q = ContinuousBatcher(e, chunked_prefill=True)
        q.submit("a", [2, 3, 4, 5], max_new_tokens=1024)
        q.tick()
        old = q.export_state()
        for key in ("version", "engine", "prefill_chunk", "partial"):
            bad = deepcopy(old)
            if key == "engine":
                bad[key]["version"] = True
            elif key == "partial":
                bad[key]["page"] = "!"
            else:
                bad[key] = float(bad[key])
            with self.assertRaises(ValueError):
                q.import_state(bad)
            self.assertEqual(q.export_state(), old)
        q.import_state(old)
        self.assertEqual(q.tick()[0].request_id, "a")

    def test_page_finiteness_alias_and_legacy_encoding(self):
        from hybridinfer.core.snapshot import pack_page, unpack_page

        for dtype in (torch.float32, torch.float16, torch.bfloat16, torch.float64):
            x = torch.tensor([-0.0, 1.0], dtype=dtype)
            packed = pack_page(x)
            y = unpack_page(packed, x)
            y.zero_()
            self.assertEqual(pack_page(x), packed)
            alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
            pos = -3 if packed.endswith("==") else -2
            alternate = packed[:pos] + alpha[alpha.index(packed[pos]) ^ 1] + packed[pos + 1:]
            self.assertEqual(pack_page(unpack_page(alternate, x)), packed)
            for invalid in (float("inf"), float("-inf"), float("nan")):
                x[-1] = invalid
                with self.assertRaises(ValueError):
                    unpack_page(pack_page(x), x)


class MetricsTests(unittest.TestCase):
    def test_packet_zeros_and_exact_rank_boundary(self):
        from hybridinfer.core.timing import delivery_stats, round_timing

        for packets, expected in [([(1, 99), (11, 1)], 0.00001),
                                  ([(1, 99), (11, 1), (11, 1)], 0.0)]:
            row = delivery_stats(packets, 0, 11, sum(k for _, k in packets))
            self.assertEqual(row["token_gap_p99_ms"], expected)
            self.assertEqual(row["max_gap_ms"], 0.00001)
            self.assertEqual(row["token_gap_p90_ms"], 0)
        self.assertEqual(round_timing([(0.0, 1), (6.0, 3)])["itl_ms"], 6.0)

    def test_very_large_delivery_and_inconsistent_count(self):
        from hybridinfer.core.timing import delivery_stats

        n = 2**54 + 1
        self.assertEqual(delivery_stats([(1, n)], 0, 2, n)["token_gap_p99_ms"], 0)
        self.assertIsNone(delivery_stats([(1, 1)], 0, 2, 1)["max_gap_ms"])
        for entries, count in [([(1, 5)], 4), ([(1, True)], 1), ([(2, 1), (1, 1)], 2)]:
            with self.assertRaises(ValueError):
                delivery_stats(entries, 0, 3, count)


class FreeHitTests(unittest.TestCase):
    def test_following_hits_can_fill_slots_without_bypassing_a_blocker(self):
        e = Engine(EngineConfig(prefill_chunk=4, max_batch_size=4))
        self.addCleanup(e.close)
        e.prime([8])
        e.prime([9])
        q = ContinuousBatcher(e, chunked_prefill=True)
        for rid, prompt in enumerate(([1, 2, 3, 4], [9], [9], [8, 1], [9])):
            q.submit(rid, prompt, max_new_tokens=1024)
        events = q.tick()
        self.assertEqual([t.request_id for t in events], [0, 1, 2])
        self.assertEqual([t.prefix_hits for t in events], [0, 1, 1])
        self.assertEqual(e.stats()["prefill_tokens"], 4)
        self.assertEqual(list(q.pending), [3, 4])
        self.assertIsNone(q._partial)
        self.assertEqual(next(iter(e.prefixes.entries)), encode_ids([8], e.config))
        snapshot = q.export_state()
        q.import_state(snapshot)
        q.cancel(1)
        self.assertEqual([x.request_id for x in q.tick()], [0, 2, 3, 4])
        self.assertTrue(e.health())

    def test_interrupted_partial_cannot_be_bypassed(self):
        e = Engine(EngineConfig(prefill_chunk=4, max_batch_size=2))
        self.addCleanup(e.close)
        e.prime([7])
        q = ContinuousBatcher(e, chunked_prefill=True)
        q.submit(1, [4] * 8, max_new_tokens=1024)
        q.submit(2, [7], max_new_tokens=1024)
        self.assertEqual(q.tick(), [])
        self.assertEqual(q._partial.offset, 4)
        self.assertEqual([x.request_id for x in q.tick()], [1, 2])

    def test_blocked_head_keeps_full_state_and_rechecks_current_keys(self):
        for packed in (True, False):
            e = Engine(EngineConfig(prefill_chunk=2, max_batch_size=4, prefix_capacity=2),
                       packed_decode=packed)
            self.addCleanup(e.close)
            e.prime([3])
            e.prime([4])
            q = ContinuousBatcher(e, chunked_prefill=True)
            q.submit(0, [6] * 4, max_new_tokens=1024)
            q.submit(1, [3, 2], max_new_tokens=1024)
            q.submit(2, [4], max_new_tokens=1024)
            self.assertEqual(q.tick(), [])
            saved = q.export_state()
            self.assertEqual(saved["pending"][0]["token_ids"], [6] * 4)
            q.import_state(saved)
            self.assertEqual([ev.request_id for ev in q.tick()], [0])
            self.assertEqual(list(q.pending), [1, 2])
            self.assertIsNone(q._partial)
            state = q.export_state()
            counts, refs, free = e.stats(), list(e.pages.refs), list(e.pages.free)
            data = e.pages.data.clone()
            self.assertIsNone(e._admit_chunk(1, q.pending[1].ids, None, 0))
            self.assertEqual(q.export_state(), state)
            self.assertEqual(e.stats(), counts)
            self.assertEqual(e.pages.refs, refs)
            self.assertEqual(e.pages.free, free)
            torch.testing.assert_close(e.pages.data, data, equal_nan=True)
            # Replace the old entries after enqueue. No cached decision or stale page is usable.
            e.prime([9])
            e.prime([3, 2])
            events = q.tick()
            self.assertEqual([(ev.request_id, ev.prefix_hits) for ev in events],
                             [(0, None), (1, 2), (2, 0)])
            self.assertTrue(e.health())
