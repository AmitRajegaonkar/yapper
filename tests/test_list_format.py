"""Regression checks for transcript shapes produced by streaming speech recognition."""
import unittest

from yapper.cleanup import format_spoken_list


class SpokenListTests(unittest.TestCase):
    def test_natural_compact_request(self):
        source = "I want to have milk, bread and oil."
        self.assertEqual(format_spoken_list(source),
                         "I want to have:\n1. milk\n2. bread\n3. oil")

    def test_natural_compact_request_with_oxford_comma(self):
        source = "I want to buy milk, bread, and oil."
        self.assertEqual(format_spoken_list(source),
                         "I want to buy:\n1. milk\n2. bread\n3. oil")

    def test_different_topic_and_opening(self):
        source = "Please pack jackets, chargers and notebooks."
        self.assertEqual(format_spoken_list(source),
                         "Please pack:\n1. jackets\n2. chargers\n3. notebooks")

    def test_multiword_items(self):
        source = "We should bring a carton of milk, a loaf of bread, and a bottle of oil."
        self.assertEqual(format_spoken_list(source),
                         "We should bring:\n1. a carton of milk\n2. a loaf of bread\n3. a bottle of oil")

    def test_intro_then_actions(self):
        source = "For tomorrow, email Maya, finish the report and call John."
        self.assertEqual(format_spoken_list(source),
                         "For tomorrow:\n1. email Maya\n2. finish the report\n3. call John")

    def test_two_item_request_stays_a_sentence(self):
        source = "I want to have milk and bread."
        self.assertEqual(format_spoken_list(source), source)

    def test_parallel_sentences_with_periods(self):
        source = "I want to buy milk. I want to buy bread. I want to buy oil."
        self.assertEqual(format_spoken_list(source),
                         "1. I want to buy milk.\n2. I want to buy bread.\n3. I want to buy oil.")

    def test_parallel_clauses_with_commas(self):
        source = "I want to buy milk, I want to buy bread, and I want to buy oil"
        self.assertEqual(format_spoken_list(source),
                         "1. I want to buy milk.\n2. I want to buy bread.\n3. I want to buy oil.")

    def test_parallel_clauses_without_punctuation(self):
        source = "I want to buy milk I want to buy bread I want to buy oil"
        self.assertEqual(format_spoken_list(source),
                         "1. I want to buy milk.\n2. I want to buy bread.\n3. I want to buy oil.")

    def test_spoken_numbers_without_punctuation(self):
        source = "one I want to buy milk two I want to buy bread three I want to buy oil"
        self.assertEqual(format_spoken_list(source),
                         "1. I want to buy milk\n2. I want to buy bread\n3. I want to buy oil")

    def test_short_repeated_phrase(self):
        source = "I want milk, I want bread, I want oil"
        self.assertEqual(format_spoken_list(source),
                         "1. I want milk.\n2. I want bread.\n3. I want oil.")

    def test_short_imperative_sentences(self):
        source = "Buy milk. Buy bread. Buy oil."
        self.assertEqual(format_spoken_list(source),
                         "1. Buy milk.\n2. Buy bread.\n3. Buy oil.")

    def test_newline_separated_phrases(self):
        source = "I want to buy milk\nI want to buy bread\nI want to buy oil"
        self.assertEqual(format_spoken_list(source),
                         "1. I want to buy milk.\n2. I want to buy bread.\n3. I want to buy oil.")

    def test_word_ending_in_and_is_preserved(self):
        source = "I want to buy a brand I want to buy bread I want to buy oil"
        self.assertEqual(format_spoken_list(source),
                         "1. I want to buy a brand.\n2. I want to buy bread.\n3. I want to buy oil.")

    def test_normal_prose_stays_unchanged(self):
        source = "I went to the shop. I bought some bread. Then I came home."
        self.assertEqual(format_spoken_list(source), source)


if __name__ == "__main__":
    unittest.main()
