import subprocess
import sys
import unittest
from unittest.mock import patch

from lgm.sprites import ARG_PIECE, ARGS_TOTAL, Response, Sprites, split_arg


class SplitArgTest(unittest.TestCase):
    def test_pieces_fit_the_live_limit_and_rejoin(self):
        text = "x" * 20001
        pieces = split_arg(text)
        self.assertTrue(all(0 < len(p) <= ARG_PIECE for p in pieces))
        self.assertEqual("".join(pieces), text)

    def test_over_total_is_refused(self):
        with self.assertRaises(ValueError):
            split_arg("x" * (ARGS_TOTAL + 1))

    def test_large_code_is_compressed_into_one_runnable_arg(self):
        code = "import json\n" + "#" * 12000 + "\nprint(json.dumps({'ok': 1}))"
        sent = {}

        def fake(self, method, path, body=None):
            sent.update(body)
            return Response(
                200, [{"type": "exec", "exit_status": 0, "stdout": '{"ok": 1}'}]
            )

        with patch.object(Sprites, "request", fake):
            Sprites("t").exec_python("lgm-x", code)
        packed = sent["argv"][2]
        self.assertLessEqual(len(packed), ARG_PIECE)
        out = subprocess.run(
            [sys.executable, "-c", packed], capture_output=True, text=True
        )
        self.assertEqual(out.stdout.strip(), '{"ok": 1}')


if __name__ == "__main__":
    unittest.main()
