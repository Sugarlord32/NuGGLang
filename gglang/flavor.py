"""Playful error flavor for GGLang.

The language is meant to be fun, so uncaught errors can end with a rotating
passive-aggressive note. Error *messages* stay stable and clear unless the
source literally divides or takes a remainder by `0`; computed zero divisors
such as `x = 0; 1 / x` keep the plain, useful message.
"""

from __future__ import annotations

import os
import random
from typing import List

ERROR_NOTES: List[str] = [
    "wow, expert programmer here.",
    "wow, did you vibecode this GGLang code too? LOL",
    "skill issue? no judgment. okay, some judgment.",
    "have you tried reading the error? no? bold.",
    "this is fine. everything is fine.",
    "the parallel universe where this worked is not this one.",
    "even the other timelines rejected this one.",
    "congratulations, you found a bug. unfortunately it was yours.",
    "have you considered writing code that works?",
    "the interpreter is not mad. just disappointed.",
    "this is why the other languages have linters.",
    "bold strategy. the runtime disagrees.",
    "a true GGLang moment.",
    "you miss 100% of the shots you don't take. also this one.",
    "your code is giving... vibes.",
    "wow. incredible. truly.",
    "that was certainly a line of code.",
    "try turning it off and on again. that won't work here, but still.",
]

# Used only for a literal zero divisor, e.g. `1 / 0`, `x /= 0`, or `1 % 0`.
ZERO_DIVISION_MESSAGE = "really, man. divided by 0."
ZERO_MODULO_MESSAGE = "really, man. modulo 0."


def flavor_enabled_from_env() -> bool:
    """Return whether flavor is enabled via the GGLANG_FLAVOR environment."""
    raw = os.environ.get("GGLANG_FLAVOR")
    if raw is None:
        return True
    return raw.strip().lower() not in ("0", "false", "off", "no", "disable",
                                       "disabled")


def pick_error_note() -> str:
    """Pick a random note to append to a displayed uncaught error."""
    return random.choice(ERROR_NOTES)


def append_error_note(text: str) -> str:
    """Append a playful note after an already-formatted error message."""
    return f"{text}\n  note: {pick_error_note()}"
