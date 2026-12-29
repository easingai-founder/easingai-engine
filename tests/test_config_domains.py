"""Fixture-based tests for strict trust-domain configuration parsing."""
import pytest

from edif.config import _parse_domain_list


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", frozenset()),
        (" Example.COM, www.Example.org.,example.com ", frozenset({"example.com", "example.org"})),
        ("a.example.com,example.com", frozenset({"a.example.com", "example.com"})),
    ],
)
def test_parse_domain_list_normalizes_valid_hosts(raw: str, expected: frozenset[str]) -> None:
    assert _parse_domain_list(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "https://example.com",
        "example.com/path",
        "*.example.com",
        "example.com:443",
        "localhost",
        "bad..example.com",
        "-bad.example.com",
        "bad-.example.com",
        "example.com, 127.0.0.1",
    ],
)
def test_parse_domain_list_rejects_non_host_or_malformed_entries(raw: str) -> None:
    with pytest.raises(ValueError, match="Invalid trusted source domain"):
        _parse_domain_list(raw)
