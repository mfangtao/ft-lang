"""Guard public README / site index against known-stale release claims.

Run: python ft_tests/test_readme_fresh.py  (also via acceptance2 when wired)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.version import __version__  # noqa: E402


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_readme_version_badge_matches_version_py() -> None:
    for name in ("README.md", "README.en.md"):
        text = _read(name)
        assert f"version-{__version__}" in text, f"{name}: badge != {__version__}"


def test_readme_no_stale_release_tag() -> None:
    # pyz download must track latest release tag pattern vX.Y.Z == current version
    for name in ("README.md", "README.en.md", "site/index.html"):
        text = _read(name)
        tags = re.findall(r"releases/download/(v[\d.]+)/ft\.pyz", text)
        assert tags, f"{name}: missing ft.pyz download link"
        for t in tags:
            assert t == f"v{__version__}", f"{name}: stale pyz tag {t} != v{__version__}"


def test_readme_no_stale_1_4_6_gate_claims() -> None:
    # Historical "1.4.6 capability" headings / old gate counts on the front door
    for name in ("README.md", "README.en.md", "site/index.html"):
        text = _read(name)
        assert "acceptance2 **46/46**" not in text, f"{name}: stale acceptance2 46/46"
        assert "137/137" not in text, f"{name}: stale 137/137 builtin claim"
        assert not re.search(r"^## 1\.4\.6 ", text, re.M), f"{name}: stale 1.4.6 heading"
        assert "What's new in 1.4.6" not in text, f"{name}: stale 1.4.6 site heading"


def test_readme_links_contributing_and_security() -> None:
    for name in ("README.md", "README.en.md"):
        text = _read(name)
        assert "CONTRIBUTING.md" in text, f"{name}: missing CONTRIBUTING link"
        assert "SECURITY.md" in text, f"{name}: missing SECURITY link"
    assert (ROOT / "CONTRIBUTING.md").is_file()
    assert (ROOT / "SECURITY.md").is_file()


def test_readme_links_cli_examples_and_cookbook() -> None:
    for name in ("README.md", "README.en.md"):
        text = _read(name)
        assert "ft_examples/cli/" in text, f"{name}: missing CLI five-shape link"
        assert "ft_docs/cookbook/" in text, f"{name}: missing cookbook link"


def test_legacy_docs_spec_points_to_ft_spec() -> None:
    # docs/SPEC.md is the abandoned Mint draft; it must not look like live FT spec
    text = _read("docs/SPEC.md")
    assert "ft_docs/SPEC.md" in text, "docs/SPEC.md must point at live FT spec"
    assert "非现行" in text or "废弃" in text or "历史" in text, (
        "docs/SPEC.md must mark itself historical/non-current"
    )
    assert (ROOT / "ft_docs" / "SPEC.md").is_file()


def test_readme_links_ai_onboarding() -> None:
    for name in ("README.md", "README.en.md"):
        text = _read(name)
        assert "docs/AI_ONBOARDING.md" in text, f"{name}: missing AI_ONBOARDING link"
    card = _read("docs/AI_ONBOARDING.md")
    for needle in (
        "AGENT_CARD",
        "ft docs --card",
        "check",
        "gen_pipeline",
        "first",
        "中文",
    ):
        assert needle in card, f"AI_ONBOARDING missing {needle!r}"
    assert (ROOT / "ft_docs" / "AGENT_CARD.md").is_file()


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print("OK", fn.__name__)
        except AssertionError as e:
            failed += 1
            print("FAIL", fn.__name__, e)
    print(f"{len(fns) - failed} passed, {failed} failed, {len(fns)} total")
    raise SystemExit(1 if failed else 0)
