import tempfile
import unittest
from pathlib import Path

from yapper.developer import DEFAULT_TERMS, finalize, format_text, normalize_pack


class DeveloperFormatTests(unittest.TestCase):
    def test_numbers_and_terms(self):
        for raw, expected in (
            ("Move thirty seven point five pixels left", "Move 37.5px left"),
            ("Wait one hundred and twenty milliseconds", "Wait 120ms"),
            ("Use negative 5 pixels", "Use -5px"),
            ("Set point five pixels", "Set 0.5px"),
            ("Use s l i and g g u f", "Use SLI and GGUF"),
            ("It is not just as a lie", "It is not just as a lie"),
            ("Use two three pixels", "Use two three pixels"),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(format_text(raw, DEFAULT_TERMS)[0], expected)

    def test_custom_alias_and_collision(self):
        pack = normalize_pack({"MyWidget": ["my widget"], "Other": ["ambiguous"], "Another": ["ambiguous"]})
        self.assertEqual(format_text("Use my widget and ambiguous", pack)[0], "Use MyWidget and ambiguous")

    def test_workspace_lookup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in ("assets", "public", "node_modules"):
                (root / folder).mkdir()
                (root / folder / "unusual_widget.otf").touch()
            (root / "assets" / "brand color.ts").touch()
            self.assertEqual(format_text("Read file unusual widget", {}, directory)[0], "Read file unusual widget")
            self.assertEqual(format_text("Read file unusual widget in assets.", {}, directory)[0], "Read file @assets/unusual_widget.otf in assets.")
            self.assertEqual(format_text("Read file assets slash unusual underscore widget dot otf.", {}, directory)[0], "Read file @assets/unusual_widget.otf.")
            self.assertEqual(format_text("In assets we have font unusual_widget.", {}, directory)[0], "In assets we have font @assets/unusual_widget.otf.")
            self.assertEqual(format_text("Read file brand color", {}, directory)[0], 'Read file @"assets/brand color.ts"')
            self.assertEqual(format_text("Read file @assets/unusual_widget.otf", {}, directory)[0], "Read file @assets/unusual_widget.otf")
            self.assertEqual(format_text("Read file missing file", {}, directory)[0], "Read file missing file")

    def test_cleanup_preserves_quantities_and_terms(self):
        self.assertEqual(finalize("Move 5px left", "Move 6px left", DEFAULT_TERMS), "Move 5px left")
        self.assertEqual(finalize("um use g g u f", "Use GGUF.", DEFAULT_TERMS), "Use GGUF.")
        self.assertEqual(finalize("Use SLI", "Use SLA", DEFAULT_TERMS), "Use SLI")


if __name__ == "__main__":
    unittest.main()
