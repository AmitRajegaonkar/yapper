"""The S1-mini prompt protocol replaces the retired rule-based list formatter."""
import io
import json
import unittest
from unittest.mock import patch

from yapper.cleanup import Cleanup, SYSTEM_PROMPT


class S1MiniFormattingTests(unittest.TestCase):
    def test_native_controls_and_empty_result(self):
        cleanup = Cleanup()
        cleanup._port = 12345
        with patch.object(cleanup, 'prepare'), patch('urllib.request.urlopen', return_value=io.BytesIO(b'{"content":""}')) as request:
            self.assertEqual(cleanup.apply('um', 'formal', structure='lists', context='email'), '')
        payload = json.loads(request.call_args.args[0].data)
        self.assertEqual(payload['temperature'], 0)
        self.assertEqual(payload['prompt'], f'<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n<|im_start|>user\n[Styling: formal] [Structure: lists] [Context: email]\num<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')

    def test_truncated_output_falls_back(self):
        cleanup = Cleanup()
        cleanup._port = 12345
        with patch.object(cleanup, 'prepare'), patch('urllib.request.urlopen', return_value=io.BytesIO(b'{"content":"partial","stopped_limit":true}')):
            self.assertEqual(cleanup.apply('Keep all the original words'), 'Keep all the original words')

    def test_invalid_control_is_rejected(self):
        with self.assertRaises(ValueError):
            Cleanup().apply('some words', structure='unknown')


if __name__ == '__main__':
    unittest.main()
