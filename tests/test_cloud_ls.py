import unittest

from lgm.cloud import SpriteBackend


class CloudListTests(unittest.TestCase):
    def test_bare_ls_lists_registered_files_like_local(self):
        backend = SpriteBackend.__new__(SpriteBackend)
        backend.prefixes = ["project-a", ".local/bin"]
        backend.manifest = lambda machine: {
            "project-a/app.py": {},
            ".local/bin/lgm-report": {},
        }
        result = backend.perform(
            "lgm-workbench-x", {"kind": "execute", "command": "ls"}
        )
        self.assertEqual(
            result["stdout"].split("\n"), ["project-a/app.py", ".local/bin/lgm-report"]
        )
        self.assertEqual(result["exit_status"], 0)
