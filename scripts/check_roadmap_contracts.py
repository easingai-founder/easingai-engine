"""Advisory check that roadmap contract tokens appear in TrustLens models/OpenAPI."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

_BACKTICK_SNAKE_RE = re.compile(r"`([a-z][a-z0-9]*(?:_[a-z0-9]+)+)`")
_CONTRACT_LINE_RE = re.compile(
    r"(?:contract first|freeze schemas|tl-001|openapi|schema|artifact)", re.IGNORECASE
)
_IGNORED_TOKENS = frozenset(
    {
        "ads_archive",
        "ad_snapshot_url",
        "ad_library",
        "trust_lens",
        "fast_api",
    }
)


def find_missing_contract_tokens(
    roadmaps: list[Path],
    models_dir: Path,
    openapi_path: Path | None,
) -> list[tuple[str, int, str]]:
    """Return ``(roadmap_path, line_no, token)`` for tokens absent from models/OpenAPI."""
    corpus_parts: list[str] = []
    if models_dir.is_dir():
        for py_file in sorted(models_dir.rglob("*.py")):
            corpus_parts.append(py_file.read_text(encoding="utf-8"))
    if openapi_path and openapi_path.is_file():
        corpus_parts.append(openapi_path.read_text(encoding="utf-8"))
    corpus = "\n".join(corpus_parts)

    missing: list[tuple[str, int, str]] = []
    seen: set[tuple[str, str]] = set()
    for roadmap in roadmaps:
        if not roadmap.is_file():
            continue
        for line_no, line in enumerate(roadmap.read_text(encoding="utf-8").splitlines(), start=1):
            if not _CONTRACT_LINE_RE.search(line):
                continue
            for match in _BACKTICK_SNAKE_RE.finditer(line):
                token = match.group(1)
                if token in _IGNORED_TOKENS or token.startswith(("edif_", "tl_")):
                    continue
                key = (str(roadmap), token)
                if key in seen:
                    continue
                seen.add(key)
                if not re.search(rf"\b{re.escape(token)}\b", corpus):
                    missing.append((str(roadmap), line_no, token))
    return missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check roadmap contract tokens against schemas.")
    parser.add_argument(
        "--roadmap",
        action="append",
        type=Path,
        default=[],
        help="Roadmap file to scan (defaults to docs/TRUSTLENS_ROADMAP.md).",
    )
    parser.add_argument("--models-dir", type=Path, default=Path("src/trustlens"))
    parser.add_argument("--openapi", type=Path, default=Path("docs/openapi/trustlens-openapi.json"))
    parser.add_argument("--strict", action="store_true", help="Exit 1 on missing tokens.")
    args = parser.parse_args(argv)

    roadmaps = args.roadmap or [Path("docs/TRUSTLENS_ROADMAP.md")]
    missing = find_missing_contract_tokens(roadmaps, args.models_dir, args.openapi)
    if missing:
        level = "error" if args.strict else "warning"
        for roadmap, line_no, token in missing:
            print(
                f"::{level} file={roadmap},line={line_no}::Roadmap contract token '{token}' "
                "not yet present in TrustLens models or OpenAPI contract."
            )
        if args.strict:
            return 1
        print(f"Roadmap contract check completed with {len(missing)} advisory warning(s).")
        return 0
    print("Roadmap contract check passed with zero missing tokens.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
