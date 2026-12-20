import unittest

from yapper.voice_commands import split_send_command, selected_command, transform_selection
from unittest.mock import Mock


class VoiceCommandTests(unittest.TestCase):
    def test_explicit_send(self):
        for raw, expected in (
            ("Do it.", ""),
            ("Just do it.", ""),
            ("Send it.", ""),
            ("Send it, enter.", ""),
            ("Press Enter", ""),
            ("Press enter.", ""),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(split_send_command(raw), (expected, True))

    def test_ordinary_dictation(self):
        for raw in ("I can do it", "Please explain how to press Enter", "Send it tomorrow", "Redo it", "Send it enter and wait", "Please update the UI. Press Enter.", "Please fix the bug. Do it!", "Please fix the bug send it enter"):
            with self.subTest(raw=raw):
                self.assertEqual(split_send_command(raw), (raw, False))

    def test_selected_commands(self):
        for phrase, action in (("Can you bold it?", "bold"), ("Italicize it", "italic"), ("Underline it", "underline"), ("Make it uppercase", "uppercase"), ("Lowercase", "lowercase"), ("Fix grammar and punctuation", "grammar"), ("Make it a bullet point", "bullets")):
            self.assertEqual(selected_command(phrase), action)
        self.assertIsNone(selected_command("Tell him to bold it"))
        self.assertEqual(transform_selection("uppercase", "MiXeD"), "MIXED")
        self.assertEqual(transform_selection("lowercase", "MiXeD"), "mixed")
        self.assertEqual(transform_selection("markdown_bold", "My text"), "**My text**")
        self.assertEqual(transform_selection("markdown_italic", "My text"), "*My text*")

    def test_cleanup_commands(self):
        cleanup = Mock()
        cleanup.apply.return_value = "I am ready."
        self.assertEqual(transform_selection("grammar", "i am ready", cleanup), "I am ready.")
        cleanup.apply.assert_called_with("i am ready", "semi-formal", structure="prose", context="general")
        cleanup.apply.return_value = "- Milk\n- Bread\n- Oil"
        self.assertEqual(transform_selection("bullets", "Milk bread oil", cleanup), "- Milk\n- Bread\n- Oil")
        cleanup.apply.return_value = "- Invented words"
        self.assertEqual(transform_selection("bullets", "Milk", cleanup), "- Milk")


if __name__ == '__main__':
    unittest.main()
