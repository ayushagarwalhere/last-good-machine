import unittest

from lgm.sprites import ARG_PIECE, ARGS_TOTAL, split_arg


class SplitArgTest(unittest.TestCase):
    def test_pieces_fit_the_live_limit_and_rejoin(self):
        text = "x" * 20001
        pieces = split_arg(text)
        self.assertTrue(all(0 < len(p) <= ARG_PIECE for p in pieces))
        self.assertEqual("".join(pieces), text)

    def test_over_total_is_refused(self):
        with self.assertRaises(ValueError):
            split_arg("x" * (ARGS_TOTAL + 1))


if __name__ == "__main__":
    unittest.main()
