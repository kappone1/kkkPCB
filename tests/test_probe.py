import json
import unittest
from unittest.mock import patch

from tools import probe


class IndexTests(unittest.TestCase):
    @patch.object(probe, "query")
    def test_missing_method_is_reported(self, query):
        query.return_value = json.dumps({
            "ok": True, "value": {"methods": [{"name": "read", "visibility": "beta"}]}
        })
        self.assertEqual(probe.scan("cli", {"Board": "read write"}),
                         ({"Board.read": "beta"}, {"Board.write": "not indexed"}))

    @patch.object(probe, "query")
    def test_failed_queries_do_not_hide_other_classes(self, query):
        query.side_effect = ["bad JSON", '{"ok":false}',
                             '{"ok":true,"value":{"methods":[{"name":"read"}]}}']
        found, errors = probe.scan("cli", dict(A="read", B="read", C="read"))
        self.assertEqual(set(errors), {"A", "B"})
        self.assertEqual(found, {"C.read": "unspecified"})
