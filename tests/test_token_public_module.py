"""Token and TokenType live in kida.tokens and stay importable from kida._types."""

from __future__ import annotations

import dataclasses
import os
import pickle
import subprocess
import sys
from pathlib import Path

import pytest

import kida
from kida import Token as RootToken
from kida import TokenType as RootTokenType
from kida._types import KEYWORDS, PRECEDENCE
from kida._types import Token as CompatToken
from kida._types import TokenType as CompatTokenType
from kida.lexer import tokenize
from kida.tokens import Token, TokenType

ROOT = Path(__file__).resolve().parents[1]


def test_public_module_matches_root_and_private_reexport() -> None:
    assert Token is RootToken is CompatToken is kida.tokens.Token
    assert TokenType is RootTokenType is CompatTokenType is kida.tokens.TokenType
    assert Token.__module__ == "kida.tokens"
    assert TokenType.__module__ == "kida.tokens"
    assert Token.__annotations__["type"] is TokenType


def test_token_shape_repr_and_display_name() -> None:
    token = Token(TokenType.NAME, "user", lineno=1, col_offset=5)
    assert token.type is TokenType.NAME
    assert token.value == "user"
    assert (token.lineno, token.col_offset) == (1, 5)
    assert repr(token) == "Token(NAME, 'user', 1:5)"
    assert TokenType.SUB.display_name == "'-' (minus)"
    assert TokenType.NAME.display_name == "identifier"
    assert TokenType.AND.display_name == "and"
    with pytest.raises(dataclasses.FrozenInstanceError):
        token.value = "other"


def test_lexer_emits_the_public_token_class() -> None:
    tokens = tokenize("{{ name }}")
    assert tokens
    assert all(type(token) is Token for token in tokens)
    assert tokens[1].type is TokenType.NAME


def test_private_tables_still_use_the_public_enum() -> None:
    assert "if" in KEYWORDS
    assert PRECEDENCE[TokenType.ADD] == 8
    assert PRECEDENCE[CompatTokenType.NULLISH_COALESCE] == 0


def test_pickles_from_the_public_and_private_module_paths_round_trip() -> None:
    token = Token(TokenType.NAME, "user", lineno=2, col_offset=4)
    payload = pickle.dumps(token)
    assert pickle.loads(payload) == token

    # Protocol 4 stores the module as a length-prefixed string. The two names
    # are the same length, so swapping them keeps that prefix valid.
    assert len(b"kida.tokens") == len(b"kida._types")
    legacy = payload.replace(b"kida.tokens", b"kida._types")
    restored = pickle.loads(legacy)
    assert restored == token
    assert type(restored) is Token
    assert type(restored.type) is TokenType


def test_importing_kida_does_not_load_the_private_types_module() -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, kida\n"
            "from kida import Token, TokenType\n"
            "assert Token.__module__ == 'kida.tokens'\n"
            "assert TokenType.__module__ == 'kida.tokens'\n"
            "assert 'kida.tokens' in sys.modules\n"
            "assert 'kida._types' not in sys.modules\n",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr
