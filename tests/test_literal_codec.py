import unittest
from bs_skye_workbench.literal_codec import LiteralError, represent, decode_representation, whitespace_alerts


class LiteralCodecTests(unittest.TestCase):
    def test_preserve_text(self):
        for value in (" ", "   ", " ABC", "ABC ", "A B", "0", "False", "00125", "NULL",
                      "O'Brien", "a\\b", "a\r\nb", "ação", "😀", "/*", "*/", "\u00a0", "\u200b", "\t"):
            with self.subTest(value=repr(value)):
                literal = represent(value)
                self.assertEqual(decode_representation(literal), value)
                self.assertTrue(literal.sql.isascii())
                self.assertNotIn("\\", literal.sql)
                self.assertNotIn("\r", literal.sql)
                self.assertNotIn("\n", literal.sql)
        self.assertEqual(represent("O'Brien").sql, "'O''Brien'")
        self.assertEqual(represent("a\\b").sql, "_utf8mb4 X'615C62'")

    def test_whitespace(self):
        self.assertEqual(whitespace_alerts(""), ())
        self.assertEqual(whitespace_alerts("A B"), ())
        self.assertEqual(whitespace_alerts(" "), ("WHITESPACE_ONLY", "LEADING_WHITESPACE", "TRAILING_WHITESPACE"))
        self.assertEqual(whitespace_alerts("\u00a0A "), ("LEADING_WHITESPACE", "TRAILING_WHITESPACE"))
        self.assertEqual(whitespace_alerts("a\u200b"), ("CONTROL_OR_FORMAT",))
        self.assertIn("WHITESPACE_ONLY", whitespace_alerts("\t\r\n"))

    def test_refuse(self):
        for value in ("", None, "\x00", "\ud800", "x"*4097):
            with self.assertRaises(LiteralError):
                represent(value)
        self.assertEqual(decode_representation(represent("x"*4096)), "x"*4096)
