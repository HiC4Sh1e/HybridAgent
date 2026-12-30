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
