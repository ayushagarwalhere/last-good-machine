import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Words a newcomer can't read on the README's first screen. Each may come back further down,
# after the "Words used below" glossary gives it a plain meaning.
BANNED = (
    "bisect",
    "deny-all",
    "N3",
    "N5b",
    "fallback",
    "cosine",
    "RRF",
    "isolate_shared",
    "post hoc",
    "controller",
)
FIRST_SCREEN = 60


def visible(line):
    """The text a reader sees: link targets and HTML comments dropped (the desk's URL has 'controller' in it)."""
    line = re.sub(r"<!--.*?-->", "", line)
    return re.sub(r"\]\([^)]*\)", "]", line)


def banned_in(lines):
    found = []
    for n, line in enumerate(lines, 1):
        text = visible(line)
        for word in BANNED:
            pattern = "[ -]".join(map(re.escape, word.split(" ")))
            if re.search(rf"(?<![\w-]){pattern}(?![\w-])", text, re.IGNORECASE):
                found.append((n, word))
    return found


class ReadmeFirstScreen(unittest.TestCase):
    def test_no_banned_word_in_the_first_60_lines(self):
        lines = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual(banned_in(lines[:FIRST_SCREEN]), [])

    def test_every_banned_word_is_explained_below_the_first_screen(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        glossary = text[text.index("## Words used below") :].split("\n## ", 1)[0]
        self.assertGreaterEqual(
            text[: text.index("## Words used below")].count("\n"), FIRST_SCREEN - 5
        )
        for word in BANNED:
            self.assertIn(word, glossary, word)

    def test_the_film_link_is_on_the_first_screen(self):
        head = "\n".join(
            (ROOT / "README.md").read_text(encoding="utf-8").splitlines()[:FIRST_SCREEN]
        )
        self.assertIn("<!-- FILM_LINK -->", head)
        self.assertIn("https://youtu.be/rs6UuF9j4XA", head)

    def test_the_check_sees_what_a_reader_sees(self):
        self.assertEqual(
            banned_in(["[live desk](https://lgm-controller-main.example)"]), []
        )
        self.assertEqual(banned_in(["LGM forks a deny-all lab"]), [(1, "deny-all")])
        self.assertEqual(banned_in(["read post-hoc, labelled so"]), [(1, "post hoc")])
        self.assertEqual(banned_in(["the Controller Sprite"]), [(1, "controller")])
        self.assertEqual(banned_in(["N3: shared deps", "not N30"]), [(1, "N3")])


if __name__ == "__main__":
    unittest.main()
