"""CPU serving regressions for prefix collisions, cancellation and restart."""
import unittest

import torch

from hybridinfer import ContinuousBatcher, Engine, EngineConfig
from hybridinfer.core.snapshot import pack_page, unpack_page


class CpuServingExtraTests(unittest.TestCase):
    def make_engine(self, *, packed=False, **config):
        engine = Engine(EngineConfig(device="cpu", window=8, **config), packed_decode=packed)
        self.addCleanup(engine.close)
        return engine

    def test_probe_collisions_and_longest_prefix(self):
        batch = self.make_engine(prefix_capacity=18)
        single = self.make_engine(prefix_capacity=18)
        batch.prime([7])
        batch.prime([7, 2])
        # The first two keys differ only at token three. Eight keys share each probe.
        for i in range(16):
            batch.prime([7, 2, i % 2, i // 2, 4])
        single.import_state(batch.export_state())
        prompts = [
            [7, 2, 1, 7, 4],       # Last candidate in its bucket.
            [7, 2, 1, 99, 4],      # Same probe, only the shorter prefix matches.
            [7, 2, 0, 5, 4, 6],
            [7, 9, 0, 5, 4],
            [6, 2, 0, 5, 4],
            [7, 2, 1, 7, 4],
        ]
        self.assertEqual(batch.admit(prompts), [5, 2, 5, 1, 0, 5])
        for prompt in prompts:
            single.admit([prompt])
        self.assertEqual(list(batch.prefixes.entries), list(single.prefixes.entries))
        self.assertEqual(batch.decode(4), single.decode(4))
        self.assertTrue(batch.health())

    def test_pending_only_and_single_cancellations(self):
        queue = ContinuousBatcher(self.make_engine())
        for rid in (1, "1", 2, 3, 4):
            queue.submit(rid, [7, 8], max_new_tokens=2)
        self.assertEqual(queue.cancel_many([]), [])
        self.assertEqual(queue.cancel_many([1, 9, 1, 3]), [True, False, False, True])
        self.assertEqual(tuple(queue.pending), ("1", 2, 4))
        self.assertEqual(queue.cancel_many((2,)), [True])
        self.assertEqual([ev.request_id for ev in queue.tick()], ["1", 4])
        self.assertEqual(queue.cancel_many(["1"]), [True])
        self.assertEqual(queue.cancel_many(["1"]), [False])
        self.assertEqual([ev.request_id for ev in queue.tick()], [4])
        self.assertFalse(queue.busy)
        self.assertTrue(queue.engine.health())

    def test_cancel_dirty_and_pending_rows_matches_sequential_events(self):
        batch = ContinuousBatcher(self.make_engine(max_batch_size=4, packed=True))
        single = ContinuousBatcher(self.make_engine(max_batch_size=4))
        for rid in range(6):
            for queue in (batch, single):
                queue.submit(rid, [2, 3, rid], max_new_tokens=5)
        for _ in range(2):
            self.assertEqual(batch.tick(), single.tick())
        # No snapshot here, since exporting it would flush the dirty packed rows.
        ids = [1, 5, 1, 9, 2]
        self.assertEqual(batch.cancel_many(ids), [single.cancel(rid) for rid in ids])
        self.assertEqual(batch.engine.active_ids, (0, 3))
        self.assertEqual(tuple(batch.pending), (4,))
        for _ in range(5):
            self.assertEqual(batch.tick(), single.tick())
        self.assertFalse(batch.busy)
        self.assertTrue(batch.engine.health())

    def test_repeated_page_decodes_own_independent_storage(self):
        for dtype in (torch.float32, torch.float16, torch.bfloat16, torch.float64):
            with self.subTest(dtype=dtype):
                template = torch.tensor([1.0, -0.0, 2.5], dtype=dtype, device="cpu")
                packed = pack_page(template)
                first = unpack_page(packed, template)
                second = unpack_page(packed, template)
                first.zero_()
                self.assertEqual(pack_page(second), packed)
                second.fill_(7)
                self.assertEqual(first.tolist(), [0.0] * 3)
                self.assertEqual(pack_page(template), packed)

    def test_nonfinite_late_page_preserves_live_session(self):
        queue = ContinuousBatcher(self.make_engine(max_batch_size=2))
        for rid in range(3):
            queue.submit(rid, [rid, 4], max_new_tokens=4)
        queue.tick()
        old = queue.export_state()
        reference = ContinuousBatcher(self.make_engine(max_batch_size=2))
        reference.import_state(old)
        pages = queue.engine.pages
        for invalid in (float("inf"), float("-inf"), float("nan")):
            with self.subTest(invalid=invalid):
                bad = queue.export_state()
                # Detect an early write to the live pool before the last page fails.
                bad["engine"]["pages"][0] = pack_page(torch.ones_like(pages.data[0]))
                late = pages.data[1].clone()
                late.view(-1)[-1] = invalid
                bad["engine"]["pages"][1] = pack_page(late)
                with self.assertRaisesRegex(ValueError, "non-finite KV page"):
                    queue.import_state(bad)
                self.assertIs(queue.engine.pages, pages)
                self.assertEqual(queue.export_state(), old)
        for _ in range(7):
            self.assertEqual(queue.tick(), reference.tick())
        self.assertFalse(queue.busy)
        self.assertTrue(queue.engine.health())

    def test_both_live_restart_schemas_and_direct_engine_entry(self):
        from copy import deepcopy
        from hybridinfer.core.snapshot import prepare_state

        for chunked in (True, False):
            e = self.make_engine(prefill_chunk=1, max_batch_size=2, packed=True)
            q = ContinuousBatcher(e, chunked_prefill=chunked)
            q.submit("a", [3], max_new_tokens=1024)
            q.submit("b", [3, 2, 1], max_new_tokens=1024)
            q.tick()
            q.tick()
            saved = q.export_state()
            self.assertEqual("prefill_chunk" in saved, chunked)
            self.assertEqual(saved["version"], 1 + int(chunked))
            q.import_state(saved)
            self.assertEqual(q.export_state(), saved)
            for wrong in (1.0, True):
                inner = deepcopy(saved["engine"])
                inner["version"] = wrong
                with self.assertRaises(ValueError):
                    prepare_state(e, inner)
                for field in (("version", "prefill_chunk") if chunked else ("version",)):
                    bad = deepcopy(saved)
                    bad[field] = float(bad[field]) if type(wrong) is float else wrong
                    with self.assertRaises(ValueError):
                        q.import_state(bad)
                self.assertEqual(q.export_state(), saved)
            with torch.no_grad():
                origin = e.model.embedding[1, 0].clone()
                e.model.embedding[1, 0].add_(0.125)
                try:
                    with self.assertRaises(ValueError):
                        q.import_state(saved)
                finally:
                    e.model.embedding[1, 0].copy_(origin)
            self.assertEqual(q.export_state(), saved)
            live = q.tick()
            q.import_state(saved)
            self.assertEqual(q.tick(), live)
            self.assertTrue(e.health())

    def test_packet_lengths_crossing_former_frequency_threshold(self):
        from hybridinfer.core.timing import delivery_stats

        for n in (1023, 1024, 4096):
            for gaps in ([1 + (i * 17) % 31 for i in range(n)],
                         [1] * 256 + list(range(n - 256))):
                rows = [(0, 1)]
                for dt in gaps:
                    rows.append((rows[-1][0] + dt, 1))
                stats = delivery_stats(rows, 0, rows[-1][0], n + 1)
                for q in (50, 90, 95, 99):
                    self.assertEqual(stats[f"token_gap_p{q}_ms"],
                                     sorted(gaps)[(q * n + 99) // 100 - 1] / 1e6)
