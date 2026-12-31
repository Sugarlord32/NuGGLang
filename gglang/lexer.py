"""Hand-written lexer for GGLang."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional, Union

from .errors import GGSyntaxError, IncompleteInputError


KEYWORDS = {
    "def", "end", "class", "if", "elsif", "else", "unless", "while",
    "until", "for", "in", "do", "return", "break", "next", "begin",
    "rescue", "ensure", "raise", "case", "when", "then", "const",
    "and", "or", "not", "true", "false", "maybe", "nil", "self", "super", "loop",
}

# Tokens after which a newline is a continuation, not a statement end.
_CONTINUATION_OPS = {
    "+", "-", "*", "/", "%", "**", "==", "!=", "<", ">", "<=", ">=",
    "&&", "||", "=", "+=", "-=", "*=", "/=", "%=", "**=", "&&=", "||=",
    ":=", "=>", "->", "-->", "->>", "~~>", "-:>", "--<", ".", ",", "?", ":",
    "(", "[", "{", "..", "...", "&", "|", "!",
}
_CONTINUATION_KEYWORDS = {
    "and", "or", "not", "if", "unless", "while", "until", "for", "in",
    "elsif", "when",
}

# Longest-match-first.
_MULTI_OPS = [
    "-->", "->>", "~~>", "-:>", "--<", ">--", "...", "<=>",
    "**=", "||=", "&&=",
    "==", "!=", "<=", ">=", "=>", "->", "..", "**", "&&", "||",
    "+=", "-=", "*=", "/=", "%=", ":=", "::",
]


@dataclass
class InterpSource:
    source: str
    line: int
    col: int


@dataclass
class Token:
    kind: str
    value: Any
    line: int
    col: int

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Token({self.kind}, {self.value!r}, {self.line}:{self.col})"


class Lexer:
    def __init__(self, source: str):
        self.source = source.replace("\r\n", "\n").replace("\r", "\n")
        self.n = len(self.source)
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens: List[Token] = []
        self.bracket_depth = 0
        self.last_sig: Optional[Token] = None

    # -- low level helpers -------------------------------------------------

    def peek(self, offset: int = 0) -> str:
        i = self.pos + offset
        return self.source[i] if i < self.n else ""

    def advance(self, count: int = 1) -> str:
        out = []
        for _ in range(count):
            if self.pos >= self.n:
                break
            ch = self.source[self.pos]
            out.append(ch)
            self.pos += 1
            if ch == "\n":
                self.line += 1
                self.col = 1
            else:
                self.col += 1
        return "".join(out)

    def error(self, message: str, line: Optional[int] = None,
              col: Optional[int] = None, incomplete: bool = False):
        cls = IncompleteInputError if incomplete else GGSyntaxError
        raise cls(message, line if line is not None else self.line,
                  col if col is not None else self.col, self.source)

    def _newline_suppressed(self) -> bool:
        if self.bracket_depth > 0:
            return True
        tok = self.last_sig
        if tok is None:
            return False
        if tok.kind == "OP" and tok.value in _CONTINUATION_OPS:
            return True
        if tok.kind == "KEYWORD" and tok.value in _CONTINUATION_KEYWORDS:
            return True
        return False

    def _next_line_has_leading_continuation(self) -> bool:
        """True when the next line starts with `.` or a pipe operator."""
        i = self.pos
        while i < self.n and self.source[i] in " \t":
            i += 1
        if i >= self.n:
            return False
        if self.source[i] == ".":
            return True
        for op in ("-->", "->>", "~~>", "-:>", "--<", ">--"):
            if self.source.startswith(op, i):
                return True
        return False

    def emit(self, kind: str, value: Any, line: int, col: int) -> None:
        tok = Token(kind, value, line, col)
        self.tokens.append(tok)
        self.last_sig = tok
        if kind == "OP":
            if value in ("(", "[", "{"):
                self.bracket_depth += 1
            elif value in (")", "]", "}"):
                self.bracket_depth = max(0, self.bracket_depth - 1)

    # -- scanners ----------------------------------------------------------

    def _scan_identifier(self) -> str:
        chars = []
        while self.pos < self.n:
            ch = self.peek()
            if ch.isalnum() or ch == "_":
                chars.append(self.advance())
            else:
                break
        return "".join(chars)

    def _scan_number(self) -> Token:
        line, col = self.line, self.col
        start = self.pos
        is_float = False

        if self.peek() == "0" and self.peek(1) and self.peek(1) in "xXbBoO":
            prefix = self.peek(1).lower()
            self.advance(2)
            digits = []
            valid = {
                "x": "0123456789abcdefABCDEF_",
                "b": "01_",
                "o": "01234567_",
            }[prefix]
            while self.peek() and self.peek() in valid:
                digits.append(self.advance())
            clean = "".join(digits).replace("_", "")
            if not clean:
                self.error("invalid numeric literal", line, col)
            base = {"x": 16, "b": 2, "o": 8}[prefix]
            return Token("INT", int(clean, base), line, col)

        while self.peek().isdigit() or self.peek() == "_":
            self.advance()

        # Fractional part: consume only when '.' is followed by a digit.
        if self.peek() == "." and self.peek(1).isdigit():
            is_float = True
            self.advance()
            while self.peek().isdigit() or self.peek() == "_":
                self.advance()

        # Exponent part.
        if self.peek() in ("e", "E"):
            nxt = self.peek(1)
            nxt2 = self.peek(2)
            if nxt.isdigit() or (nxt in "+-" and nxt2.isdigit()):
                is_float = True
                self.advance()
                if self.peek() in "+-":
                    self.advance()
                while self.peek().isdigit() or self.peek() == "_":
                    self.advance()

        raw = self.source[start:self.pos].replace("_", "")
        if raw == "." or raw == "":
            self.error("invalid numeric literal", line, col)
        if is_float:
            return Token("FLOAT", float(raw), line, col)
        return Token("INT", int(raw), line, col)

    def _decode_escape(self, quote: str) -> str:
        """Decode an escape after the backslash has been consumed."""
        if self.pos >= self.n:
            return "\\"
        ch = self.advance()
        if quote == "'":
            # Single-quoted strings only understand \\ and \'.
            if ch in ("\\", "'"):
                return ch
            return "\\" + ch
        simple = {
            "n": "\n", "t": "\t", "r": "\r", "0": "\0", "a": "\a",
            "b": "\b", "f": "\f", "v": "\v", "e": "\x1b", "s": " ",
            "\\": "\\", '"': '"', "'": "'", "#": "#",
        }
        if ch == "\n":
            return ""  # line continuation inside a string
        if ch in simple:
            return simple[ch]
        if ch == "u":
            digits = ""
            if self.peek() == "{":
                self.advance()
                while self.peek() and self.peek() != "}":
                    digits += self.advance()
                if self.peek() == "}":
                    self.advance()
            else:
                for _ in range(4):
                    if self.peek() and self.peek() in "0123456789abcdefABCDEF":
                        digits += self.advance()
            try:
                return chr(int(digits, 16))
            except (ValueError, OverflowError):
                return "\ufffd"
        if ch == "x":
            digits = ""
            for _ in range(2):
                if self.peek() and self.peek() in "0123456789abcdefABCDEF":
                    digits += self.advance()
            if digits:
                try:
                    return chr(int(digits, 16))
                except ValueError:
                    pass
            return "\\x" + digits
        # Unknown escape: Ruby drops the backslash.
        return ch

    def _scan_interpolation(self) -> InterpSource:
        """Scan the inside of #{...}; the '#{' has already been consumed."""
        line, col = self.line, self.col
        start = self.pos
        depth = 1
        while self.pos < self.n:
            ch = self.peek()
            if ch in ("'", '"'):
                quote = self.advance()
                while self.pos < self.n:
                    c = self.advance()
                    if c == "\\":
                        if self.pos < self.n:
                            self.advance()
                    elif c == quote:
                        break
                else:
                    self.error("unterminated string inside interpolation",
                               line, col, incomplete=True)
                continue
            if ch == "#":
                # Comment inside interpolation runs to end of line.
                while self.pos < self.n and self.peek() != "\n":
                    self.advance()
                continue
            if ch == "{":
                depth += 1
                self.advance()
                continue
            if ch == "}":
                depth -= 1
                if depth == 0:
                    raw = self.source[start:self.pos]
                    self.advance()
                    return InterpSource(raw, line, col)
                self.advance()
                continue
            self.advance()
        self.error("unterminated string interpolation", line, col, incomplete=True)
        raise AssertionError("unreachable")

    def _scan_string(self) -> List[Union[str, InterpSource]]:
        quote = self.advance()
        start_line, start_col = self.line, self.col
        parts: List[Union[str, InterpSource]] = []
        buf: List[str] = []

        def flush():
            if buf:
                parts.append("".join(buf))
                buf.clear()

        while self.pos < self.n:
            ch = self.peek()
            if ch == quote:
                self.advance()
                flush()
                if not parts:
                    parts.append("")
                return parts
            if ch == "\\":
                self.advance()
                buf.append(self._decode_escape(quote))
                continue
            if quote == '"' and ch == "#" and self.peek(1) == "{":
                flush()
                self.advance(2)
                parts.append(self._scan_interpolation())
                continue
            buf.append(self.advance())
        self.error("unterminated string literal", start_line, start_col,
                   incomplete=True)
        raise AssertionError("unreachable")

    # -- main loop ---------------------------------------------------------

    def tokenize(self) -> List[Token]:
        while self.pos < self.n:
            ch = self.peek()

            if ch in (" ", "\t"):
                self.advance()
                continue

            if ch == "\\" and self.peek(1) == "\n":
                self.advance(2)
                continue

            if ch == "#":
                while self.pos < self.n and self.peek() != "\n":
                    self.advance()
                continue

            if ch == "\n":
                line, col = self.line, self.col
                self.advance()
                if not self._newline_suppressed() and \
                        not self._next_line_has_leading_continuation():
                    if not self.tokens or self.tokens[-1].kind != "NEWLINE":
                        tok = Token("NEWLINE", "\n", line, col)
                        self.tokens.append(tok)
                    self.last_sig = None
                continue

            line, col = self.line, self.col

            if ch in ("'", '"'):
                segments = self._scan_string()
                self.emit("STRING", segments, line, col)
                continue

            if ch.isdigit():
                tok = self._scan_number()
                self.emit(tok.kind, tok.value, tok.line, tok.col)
                continue

            if ch.isalpha() or ch == "_":
                name = self._scan_identifier()
                if self.peek() in ("?", "!"):
                    name += self.advance()
                if name in KEYWORDS:
                    self.emit("KEYWORD", name, line, col)
                else:
                    self.emit("IDENT", name, line, col)
                continue

            if ch == "@":
                if not (self.peek(1).isalpha() or self.peek(1) == "_"):
                    self.error("expected instance variable name after '@'")
                self.advance()
                name = self._scan_identifier()
                self.emit("IVAR", name, line, col)
                continue

            if ch == ":" and self.peek(1) not in (":", "="):
                prev = self.source[self.pos - 1] if self.pos > 0 else ""
                next_ch = self.peek(1)
                prev_is_name = bool(prev) and (prev.isalnum() or prev in "_?!)]")
                if not prev_is_name and (next_ch.isalpha() or next_ch == "_"):
                    self.advance()
                    name = self._scan_identifier()
                    if self.peek() in ("?", "!"):
                        name += self.advance()
                    self.emit("SYMBOL", name, line, col)
                    continue
                if not prev_is_name and next_ch in ('"', "'"):
                    self.advance()
                    segs = self._scan_string()
                    if any(isinstance(s, InterpSource) for s in segs):
                        self.error("interpolation is not allowed in a symbol literal",
                                   line, col)
                    self.emit("SYMBOL", "".join(s for s in segs if isinstance(s, str)),
                              line, col)
                    continue
                self.advance()
                self.emit("OP", ":", line, col)
                continue

            matched = False
            for op in _MULTI_OPS:
                if self.source.startswith(op, self.pos):
                    self.advance(len(op))
                    self.emit("OP", op, line, col)
                    matched = True
                    break
            if matched:
                continue

            if ch in "+-*/%=<>!?.,;()[]{}&|~":
                self.advance()
                self.emit("OP", ch, line, col)
                continue

            self.error(f"unexpected character {ch!r}")

        self.tokens.append(Token("EOF", None, self.line, self.col))
        return self.tokens


def tokenize(source: str) -> List[Token]:
    return Lexer(source).tokenize()
