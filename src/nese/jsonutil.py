"""Strict JSON decoding helpers.

Python's default JSON decoder accepts NaN and Infinity even though RFC 8259
JSON does not. Scenario inputs use this helper at every file and HTTP boundary.
"""

from __future__ import annotations

import json
from typing import Any


def loads_strict(document: str) -> Any:
    """Decode JSON while rejecting non-standard numeric constants."""

    def reject_constant(token: str) -> None:
        position = document.find(token)
        raise json.JSONDecodeError(
            f"Non-standard JSON constant {token!r} is not permitted",
            document,
            max(position, 0),
        )

    return json.loads(document, parse_constant=reject_constant)
