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
