"""The S1-mini prompt protocol replaces the retired rule-based list formatter."""
import io
import json
import unittest
from unittest.mock import patch

from yapper.cleanup import Cleanup, SYSTEM_PROMPT
from yapper.list_format import validate_and_number, preserve_prose


class S1MiniFormattingTests(unittest.TestCase):
    def test_valid_list_is_numbered(self):
        raw = 'I need to buy an apple, a bottle and a pen.'
        proposed = 'I need to buy:\n- An apple\n- A bottle\n- A pen'
        self.assertEqual(validate_and_number(raw, proposed), 'I need to buy:\n\n1. An apple\n2. A bottle\n3. A pen')

    def test_invalid_items_fall_back(self):
        raw = 'Pack a red bag, two chargers and a pen.'
        for proposed in (
            'Pack:\n- A red bag\n- Two chargers\n- Paper',
            'Pack:\n- A red bag\n- A pen',
            'Pack:\n- Two chargers\n- A red bag\n- A pen',
            'Pack:\n- A red bag\n- Three chargers\n- A pen',
        ):
            with self.subTest(proposed=proposed):
                self.assertEqual(validate_and_number(raw, proposed), raw)

    def test_repeated_predicate_and_spoken_order(self):
        raw = 'I need to buy an apple buy a bottle and a pen.'
        proposed = 'I need to buy:\n- An apple\n- A bottle\n- A pen'
        self.assertIn('3. A pen', validate_and_number(raw, proposed))
        self.assertEqual(validate_and_number('First open the file second save it', '- Open the file\n- Save it'), '1. Open the file\n2. Save it')

    def test_negation_and_technical_symbols(self):
        raw = 'Use C++ and do not use Python.'
        self.assertEqual(validate_and_number(raw, '- Use C++\n- Do use Python'), raw)
        self.assertEqual(validate_and_number(raw, '- Use C\n- Do not use Python'), raw)
        self.assertEqual(validate_and_number(raw, '- Use C++\n- Do not use Python'), '1. Use C++\n2. Do not use Python')

    def test_model_integration(self):
        cleanup = Cleanup()
        cleanup._port = 12345
        raw = 'Bring milk, bread and oil.'
        payload = json.dumps({'content': 'Bring:\n- Milk\n- Bread\n- Oil'}).encode()
        with patch.object(cleanup, 'prepare'), patch('urllib.request.urlopen', return_value=io.BytesIO(payload)):
            self.assertEqual(cleanup.apply(raw), 'Bring:\n\n1. Milk\n2. Bread\n3. Oil')

    def test_clear_list_when_model_returns_prose(self):
        raw = 'Use C++ version 17, Python version 3.12 and GGUF models.'
        self.assertEqual(validate_and_number(raw, raw), 'Use:\n\n1. C++ version 17\n2. Python version 3.12\n3. GGUF models')
        self.assertEqual(validate_and_number(raw, 'Use C version 17, Python and GGUF.'), 'Use:\n\n1. C++ version 17\n2. Python version 3.12\n3. GGUF models')
        prose = 'We met Sarah on Tuesday and discussed the report.'
        self.assertEqual(validate_and_number(prose, prose), prose)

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

    def test_prose_protects_values_and_meaning(self):
        source = 'Do not deploy C++ version 17 to the server.'
        for edited in ('Do deploy C++ version 17 to the server.',
                       'Do not deploy C++ version 18 to the server.',
                       'Do not deploy Python version 17 to the server.', ''):
            self.assertEqual(preserve_prose(source, edited), source)
        self.assertEqual(preserve_prose('Um, I cannot attend at three.', "I can't attend at 3."), "I can't attend at 3.")

    def test_list_inside_longer_dictation(self):
        raw = 'The trip starts tomorrow. We need milk, bread, and oil. I will drive home.'
        output = validate_and_number(raw, raw)
        self.assertIn('1. Milk\n2. Bread\n3. Oil', output)
        self.assertIn('The trip starts tomorrow.', output)
        self.assertIn('I will drive home.', output)


if __name__ == '__main__':
    unittest.main()
