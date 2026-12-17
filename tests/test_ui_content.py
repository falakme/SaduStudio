"""Guard application copy, never text entered by a customer or weaver."""

from html import unescape
from pathlib import Path
import re
import unittest


class ApplicationCopyTests(unittest.TestCase):
    def test_application_icons_are_not_emoji(self):
        root = Path(__file__).resolve().parents[1]
        sources = [*root.glob("*.py"), *root.glob("templates/**/*.html")]
        for pattern in ("*.js", "*.css", "*.webmanifest"):
            sources.extend(root.glob("static/" + pattern))
        # Include regional indicators, pictographs, dingbats, keycaps,
        # variation selectors and escaped emoji literals in JavaScript.
        emoji = re.compile(
            r"[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f\u20e3]"
            r"|\\u(?:\{1f[0-9a-f]{3}\}|d83[c-f]|fe0f)", re.IGNORECASE)
        for path in sources:
            if path.name == "three-core.js":
                continue  # Third-party engine.
            with self.subTest(path=path.relative_to(root)):
                content = unescape(path.read_text(encoding="utf-8"))
                self.assertIsNone(emoji.search(content))
