"""Lexer tests."""

from __future__ import annotations

import unittest

from gglang.errors import GGSyntaxError, IncompleteInputError
from gglang.lexer import InterpSource, Lexer, Token, tokenize


def kinds(source):
    return [(t.kind, t.value) for t in tokenize(source)
            if t.kind not in ("NEWLINE", "EOF")]


def string_value(tok):
    return "".join(p for p in tok.value if isinstance(p, str))


class LexerTests(unittest.TestCase):
    def test_numbers(self):
        toks = tokenize("0 42 1_000 3.5 1e3 2.5e-2 0xff 0b1010 0o17")
        values = [(t.kind, t.value) for t in toks
                  if t.kind not in ("NEWLINE", "EOF")]
        self.assertEqual(values, [
            ("INT", 0), ("INT", 42), ("INT", 1000),
            ("FLOAT", 3.5), ("FLOAT", 1000.0), ("FLOAT", 0.025),
            ("INT", 255), ("INT", 10), ("INT", 15),
        ])

    def test_dot_after_integer_is_not_float(self):
        toks = [t for t in tokenize("1..3")]
        self.assertEqual([(t.kind, t.value) for t in toks],
                         [("INT", 1), ("OP", ".."), ("INT", 3), ("EOF", None)])

    def test_bad_number_raises(self):
        with self.assertRaises(GGSyntaxError):
            tokenize("0x")
        with self.assertRaises(GGSyntaxError):
            tokenize("0b2")

    def test_strings_and_escapes(self):
        toks = [t for t in tokenize(r'''"a\nb\t\"c" 'x\ny\\' ''')
                if t.kind == "STRING"]
        self.assertEqual(len(toks), 2)
        # Single-quoted strings only decode \\ and \'; \n stays literal.
        self.assertEqual(string_value(toks[0]), "a\nb\t\"c")
        self.assertEqual(string_value(toks[1]), "x\\ny\\")

    def test_single_string_unknown_escape_kept(self):
        toks = [t for t in tokenize(r"'a\zb'") if t.kind == "STRING"]
        self.assertEqual(string_value(toks[0]), r"a\zb")

    def test_interpolated_string(self):
        toks = tokenize('"hi #{name}, #{1 + 2}!"')
        string_tok = toks[0]
        self.assertEqual(string_tok.kind, "STRING")
        parts = string_tok.value
        # Parts alternate literal text and InterpSource expressions.
        self.assertEqual(parts[0], "hi ")
        self.assertIsInstance(parts[1], InterpSource)
        self.assertEqual(parts[1].source, "name")
        self.assertEqual(parts[2], ", ")
        self.assertEqual(parts[3].source, "1 + 2")
        self.assertEqual(parts[4], "!")

    def test_nested_interpolation_strings(self):
        toks = tokenize('"a #{"b #{1 + 1}"} c"')
        self.assertEqual(toks[0].kind, "STRING")
        self.assertEqual(toks[0].value[0], "a ")
        inner = toks[0].value[1]
        self.assertIsInstance(inner, InterpSource)
        self.assertEqual(inner.source, '"b #{1 + 1}"')
        self.assertEqual(toks[0].value[2], " c")

    def test_interpolation_can_contain_braces(self):
        toks = tokenize('"val=#{ {a: 1}[:a] }"')
        self.assertEqual(toks[0].value[0], "val=")
        self.assertIsInstance(toks[0].value[1], InterpSource)
        self.assertIn("a: 1", toks[0].value[1].source)

    def test_unterminated_string(self):
        with self.assertRaises(IncompleteInputError):
            tokenize('"abc')
        with self.assertRaises(IncompleteInputError):
            tokenize("'abc")
        with self.assertRaises(GGSyntaxError):
            tokenize('"abc #{"nested"}')

    def test_symbols(self):
        toks = kinds(':foo :bar? :baz! :"hello world"')
        self.assertEqual(toks, [
            ("SYMBOL", "foo"), ("SYMBOL", "bar?"), ("SYMBOL", "baz!"),
            ("SYMBOL", "hello world"),
        ])

    def test_symbol_after_operators_and_at_line_start(self):
        self.assertEqual(kinds("x = :foo"), [
            ("IDENT", "x"), ("OP", "="), ("SYMBOL", "foo"),
        ])
        self.assertEqual(kinds("a ? :b : :c"), [
            ("IDENT", "a"), ("OP", "?"), ("SYMBOL", "b"),
            ("OP", ":"), ("SYMBOL", "c"),
        ])
        self.assertEqual(kinds(":a\n:b"), [
            ("SYMBOL", "a"), ("SYMBOL", "b"),
        ])

    def test_colon_equals_is_not_symbol(self):
        toks = kinds("x := 5")
        self.assertEqual(toks, [
            ("IDENT", "x"), ("OP", ":="), ("INT", 5),
        ])

    def test_identifiers_and_method_suffixes(self):
        toks = kinds("foo bar? baz! _x @ivar CONST")
        self.assertEqual(toks, [
            ("IDENT", "foo"), ("IDENT", "bar?"), ("IDENT", "baz!"),
            ("IDENT", "_x"), ("IVAR", "ivar"), ("IDENT", "CONST"),
        ])

    def test_keywords_are_not_identifiers(self):
        toks = kinds("if true then nil end")
        self.assertEqual(toks, [
            ("KEYWORD", "if"), ("KEYWORD", "true"), ("KEYWORD", "then"),
            ("KEYWORD", "nil"), ("KEYWORD", "end"),
        ])
        self.assertEqual(kinds("maybe"), [("KEYWORD", "maybe")])

    def test_operators_longest_match(self):
        src = ("--> ~~> -:> := => -> ** ... .. == != <= >= && || "
               "+= -= *= /= %= **= &&= ||= :: & ! ? :")
        values = [t.value for t in tokenize(src) if t.kind == "OP"]
        self.assertEqual(values, src.split())

    def test_comments(self):
        toks = kinds("x = 1 # comment\n# whole line\ny = 2")
        self.assertNotIn("#", [v for _, v in toks])
        self.assertEqual(toks, [
            ("IDENT", "x"), ("OP", "="), ("INT", 1),
            ("IDENT", "y"), ("OP", "="), ("INT", 2),
        ])

    def test_hash_inside_string_is_not_comment(self):
        toks = [t for t in tokenize('"a # b"') if t.kind == "STRING"]
        self.assertEqual(string_value(toks[0]), "a # b")

    def test_newline_suppressed_inside_brackets(self):
        toks = kinds("[\n 1,\n 2\n]")
        self.assertEqual(toks, [
            ("OP", "["), ("INT", 1), ("OP", ","), ("INT", 2), ("OP", "]"),
        ])

    def test_newline_suppressed_after_operator(self):
        toks = kinds("x = 1 +\n 2")
        self.assertEqual(toks, [
            ("IDENT", "x"), ("OP", "="), ("INT", 1), ("OP", "+"), ("INT", 2),
        ])

    def test_newline_suppressed_before_leading_dot_and_pipe(self):
        toks = kinds("a\n .b()\nc\n --> d")
        self.assertEqual(toks, [
            ("IDENT", "a"), ("OP", "."), ("IDENT", "b"),
            ("OP", "("), ("OP", ")"),
            ("IDENT", "c"), ("OP", "-->"), ("IDENT", "d"),
        ])

    def test_line_continuation_backslash(self):
        toks = kinds("1 \\\n + 2")
        self.assertEqual(toks, [
            ("INT", 1), ("OP", "+"), ("INT", 2),
        ])

    def test_semicolons_are_tokens(self):
        toks = kinds("x = 1; y = 2")
        self.assertEqual(toks[3], ("OP", ";"))

    def test_tokens_carry_positions(self):
        toks = tokenize("x = 1\ny = 2")
        y = [t for t in toks if t.kind == "IDENT"][1]
        self.assertEqual((y.line, y.col), (2, 1))

    def test_empty_source(self):
        toks = tokenize("")
        self.assertEqual(toks[-1].kind, "EOF")

    def test_zero_at_end_of_input(self):
        # Regression: empty lookahead must not be treated as a radix prefix.
        toks = kinds("x = 0")
        self.assertEqual(toks[-1], ("INT", 0))
        toks = kinds("x == 0")
        self.assertEqual(toks[-1], ("INT", 0))

    def test_hex_and_binary_underlines(self):
        self.assertEqual(kinds("0xFF_FF 0b1010_0101 0o7_7"), [
            ("INT", 0xFFFF), ("INT", 0b10100101), ("INT", 0o77),
        ])


if __name__ == "__main__":
    unittest.main()
