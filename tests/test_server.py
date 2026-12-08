import json
import tempfile
import unittest
from pathlib import Path

import server


class ConfigTests(unittest.TestCase):
    def write_config(self, payload):
        temporary = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        json.dump(payload, temporary)
        temporary.close()
        self.addCleanup(Path(temporary.name).unlink)
        return Path(temporary.name)

    def test_accepts_url_and_app_actions(self):
        path = self.write_config({"actions": [
            {"id": "site", "label": "Site", "type": "url", "target": "https://example.com"},
            {"id": "finder", "label": "Finder", "type": "app", "target": "Finder"},
        ]})
        self.assertEqual(len(server.load_config(path)["actions"]), 2)

    def test_accepts_hotkey_builtin_and_shortcut_actions(self):
        path = self.write_config({"actions": [
            {"id": "copy", "label": "Copy", "type": "hotkey", "key": "c", "modifiers": ["command"]},
            {"id": "shot", "label": "Screenshot", "type": "builtin", "target": "screenshot-full"},
            {"id": "focus", "label": "Focus", "type": "shortcut", "target": "Start Focus"},
        ]})
        self.assertEqual(len(server.load_config(path)["actions"]), 3)

    def test_rejects_shell_action(self):
        path = self.write_config({"actions": [
            {"id": "bad", "label": "Bad", "type": "shell", "target": "rm something"}
        ]})
        with self.assertRaisesRegex(ValueError, "unsupported action type"):
            server.load_config(path)

    def test_rejects_non_http_url(self):
        path = self.write_config({"actions": [
            {"id": "bad", "label": "Bad", "type": "url", "target": "file:///etc/passwd"}
        ]})
        with self.assertRaisesRegex(ValueError, "must use http or https"):
            server.load_config(path)

    def test_rejects_unknown_builtin(self):
        path = self.write_config({"actions": [
            {"id": "bad", "label": "Bad", "type": "builtin", "target": "erase-everything"}
        ]})
        with self.assertRaisesRegex(ValueError, "is not supported"):
            server.load_config(path)

    def test_rejects_invalid_hotkey(self):
        path = self.write_config({"actions": [
            {"id": "bad", "label": "Bad", "type": "hotkey", "key": "c", "modifiers": ["super"]}
        ]})
        with self.assertRaisesRegex(ValueError, "invalid modifiers"):
            server.load_config(path)


if __name__ == "__main__":
    unittest.main()
