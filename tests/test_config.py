import pytest

from edif.config import _parse_domain_list


def test_domain_list_normalizes_case_www_and_trailing_dot() -> None:
    assert _parse_domain_list(" WWW.Example.org., sub.example.org ") == frozenset(
        {"example.org", "sub.example.org"}
    )


@pytest.mark.parametrize(
    "value",
    [
        "https://example.org",
        "example.org/path",
        "*.example.org",
        "example.org:443",
        "localhost",
        "bad_domain.example.org",
        "-bad.example.org",
        "bad-.example.org",
    ],
)
def test_domain_list_rejects_non_hostnames(value: str) -> None:
    with pytest.raises(ValueError, match="Invalid trusted source domain"):
        _parse_domain_list(value)


def test_domain_list_ignores_empty_entries() -> None:
    assert _parse_domain_list(" , , ") == frozenset()
