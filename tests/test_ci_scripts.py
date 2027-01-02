"""Unit tests for CI hygiene, roadmap contract, and PR overlap helper scripts."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"


def _load_script(name: str) -> ModuleType:
    path = SCRIPTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_markdown_link_checker_normalizes_parent_paths_and_flags_broken(tmp_path: Path) -> None:
    mod = _load_script("check_markdown_links")
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text("# Root\n", encoding="utf-8")
    (tmp_path / "docs" / "GUIDE.md").write_text(
        "\n".join(
            [
                "[ok](../README.md#root)",
                "[ext](https://example.com)",
                "```md",
                "[ignored](does-not-exist.md)",
                "```",
                "[broken](missing.md)",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    broken = mod.find_broken_links(tmp_path, ["docs/GUIDE.md"])
    assert broken == [("docs/GUIDE.md", 6, "missing.md", "docs/missing.md")]


def test_roadmap_contract_checker_detects_missing_and_present_tokens(tmp_path: Path) -> None:
    mod = _load_script("check_roadmap_contracts")
    roadmap = tmp_path / "ROADMAP.md"
    roadmap.write_text(
        "1. **Contract first:** freeze schemas (`case_id`, `coverage_scope`, `ads_archive`).\n",
        encoding="utf-8",
    )
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "models.py").write_text("class Case:\n    case_id: str\n", encoding="utf-8")

    missing = mod.find_missing_contract_tokens([roadmap], models_dir, None)
    assert missing == [(str(roadmap), 1, "coverage_scope")]


def test_pr_overlap_checker_distinguishes_overlap_from_duplicate_patch() -> None:
    mod = _load_script("check_pr_overlap")
    diff_a = (
        "diff --git a/src/config.py b/src/config.py\n"
        "index 1111111..2222222 100644\n"
        "--- a/src/config.py\n"
        "+++ b/src/config.py\n"
        "+x = 1\n"
        "diff --git a/docs/LOG.md b/docs/LOG.md\n"
        "index 3333333..4444444 100644\n"
        "--- a/docs/LOG.md\n"
        "+++ b/docs/LOG.md\n"
        "+entry A\n"
    )
    diff_b = (
        "diff --git a/src/config.py b/src/config.py\n"
        "index aaaaaaa..bbbbbbb 100644\n"
        "--- a/src/config.py\n"
        "+++ b/src/config.py\n"
        "+x = 1\n"
        "diff --git a/docs/LOG.md b/docs/LOG.md\n"
        "index ccccccc..ddddddd 100644\n"
        "--- a/docs/LOG.md\n"
        "+++ b/docs/LOG.md\n"
        "+entry B\n"
    )
    hashes_a = mod.split_diff_by_file(diff_a)
    hashes_b = mod.split_diff_by_file(diff_b)
    assert hashes_a["src/config.py"] == hashes_b["src/config.py"]
    assert hashes_a["docs/LOG.md"] != hashes_b["docs/LOG.md"]

    overlaps, duplicates = mod.find_overlaps_and_duplicates(
        current_pr=27,
        current_files={"src/config.py", "docs/LOG.md"},
        current_hashes=hashes_a,
        other_prs=[{"number": 9, "files": ["src/config.py", "docs/LOG.md"], "hashes": hashes_b}],
    )
    assert overlaps == [(9, "docs/LOG.md"), (9, "src/config.py")]
    assert len(duplicates) == 1
    assert duplicates[0][:2] == (9, "src/config.py")
