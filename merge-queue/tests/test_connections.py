"""Reading what GraphQL answers, incomplete answers included."""

import unittest
from datetime import datetime, timezone

from context import connections


class Connections(unittest.TestCase):
    def test_nodes_skips_what_is_not_there(self) -> None:
        self.assertEqual(connections.nodes(None), [])
        self.assertEqual(connections.nodes({"nodes": None}), [])
        self.assertEqual(connections.nodes({"nodes": [None, {"a": 1}]}), [{"a": 1}])

    def test_truncated_compares_the_count_with_what_was_read(self) -> None:
        self.assertTrue(connections.truncated({"totalCount": 2, "nodes": [{}]}))
        self.assertFalse(connections.truncated({"totalCount": 1, "nodes": [{}]}))
        self.assertFalse(connections.truncated({"nodes": [{}]}))

    def test_a_missing_timestamp_is_older_than_any_other(self) -> None:
        self.assertEqual(connections.ts("2026-11-01T10:00:00Z"), datetime(2026, 11, 1, 10, tzinfo=timezone.utc))
        self.assertLess(connections.ts(None), connections.ts("1970-01-01T00:00:00Z"))
