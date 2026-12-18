#!/usr/bin/env python3
"""Bump the ft-scoop bucket and homebrew-ft tap to an ft-lang release.

Usage:
    python scripts/bump_taps.py v1.4.1
    python scripts/bump_taps.py 1.4.1 --hash <sha256>
    python scripts/bump_taps.py v1.4.1 --no-commit
    python scripts/bump_taps.py v1.4.1 --scoop-dir ../ft-scoop --brew-dir ../homebrew-ft

Reads the release metadata (version + sha256 of ft-portable.zip) from
`gh api repos/mfangtao/ft-lang/releases/tags/v$VER` (falls back to the plain
GitHub REST API, then to downloading the asset and hashing it), then rewrites:

    <scoop-dir>/bucket/ft-lang.json      version / url / hash / notes
    <brew-dir>/Formula/ft-lang.rb        url / version / sha256

and commits each tap repo if its files changed. The script never pushes;
`git push` is left to you (or to .github/workflows/bump-taps.yml, which needs
the TAP_TOKEN secret to push cross-repo).

Release asset scope: the taps track ONLY `ft-portable.zip` (name + sha256).
Extra release assets (ft.pyz, ftvm-fib-demo.exe, native VM sources in the zip)
need no change here — `ASSET` below selects the zip by name and ignores the rest.

Idempotent: running it for the version the taps already track changes nothing
and creates no commit.

Tap checkouts default to <this-repo>/../ft-scoop and <this-repo>/../homebrew-ft
and can be overridden with --scoop-dir / --brew-dir or the FT_SCOOP_DIR /
FT_HOMEBREW_DIR environment variables.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO = "mfangtao/ft-lang"
ASSET = "ft-portable.zip"
SCOOOP_MANIFEST = Path("bucket") / "ft-lang.json"
BREW_FORMULA = Path("Formula") / "ft-lang.rb"


def log(msg: str) -> None:
    print(msg, flush=True)


def normalize_version(raw: str) -> str:
    v = raw.strip()
    if v.startswith(("v", "V")):
        v = v[1:]
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        raise SystemExit(f"error: not a version: {raw!r} (expected e.g. v1.4.1)")
    return v


def run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def release_json(repo: str, version: str) -> dict:
    """Fetch release metadata for tag v<version>, preferring the gh CLI."""
    tag = f"v{version}"
    gh = shutil.which("gh")
    if gh:
        proc = subprocess.run(
            [gh, "api", f"repos/{repo}/releases/tags/{tag}"],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            return json.loads(proc.stdout)
        log(f"  gh api failed ({proc.stderr.strip() or proc.returncode}); trying REST")
    url = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def sha256_of_release_asset(rel: dict, version: str) -> str:
    """sha256 of the ft-portable.zip asset: API digest first, else download."""
    asset = next((a for a in rel.get("assets", []) if a.get("name") == ASSET), None)
    if asset is None:
        names = [a.get("name") for a in rel.get("assets", [])]
        raise SystemExit(f"error: {ASSET} not in release v{version} (assets: {names})")
    digest = asset.get("digest") or ""
    if digest.startswith("sha256:") and len(digest) == 71:
        return digest.split(":", 1)[1].lower()
    log(f"  no API digest for {ASSET}; downloading to hash it")
    req = urllib.request.Request(asset["url"], headers={"Accept": "application/octet-stream"})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=300) as resp:
        while chunk := resp.read(1 << 16):
            h.update(chunk)
    return h.hexdigest()


def fetch_version_info(repo: str, version: str, given_hash: str | None) -> tuple[str, str]:
    if given_hash:
        h = given_hash.strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", h):
            raise SystemExit(f"error: --hash must be 64 hex chars, got {given_hash!r}")
        return version, h
    log(f"Fetching {repo} release v{version} ...")
    rel = release_json(repo, version)
    tag = rel.get("tag_name", f"v{version}")
    if tag.lstrip("v") != version:
        log(f"  note: release tag is {tag!r}, continuing with {version}")
    h = sha256_of_release_asset(rel, version)
    return version, h


# --- text rewrites (formatting-preserving, so re-runs are byte-idempotent) ---

def sub_once(pattern: str, repl: str, text: str, label: str) -> str:
    new, n = re.subn(pattern, repl, text, count=1)
    if n != 1:
        raise SystemExit(f"error: could not update {label} (pattern: {pattern})")
    return new


def update_scoop_text(text: str, version: str, sha: str) -> str:
    text = sub_once(
        r'("version"\s*:\s*")[^"]*(")',
        rf"\g<1>{version}\g<2>",
        text,
        "scoop version",
    )
    text = sub_once(
        r'("url"\s*:\s*"https://github\.com/mfangtao/ft-lang/releases/download/v)[^/]*(/ft-portable\.zip")',
        rf"\g<1>{version}\g<2>",
        text,
        "scoop url",
    )
    text = sub_once(
        r'("hash"\s*:\s*")[0-9a-fA-F]{64}(")',
        rf"\g<1>{sha}\g<2>",
        text,
        "scoop hash",
    )
    # notes[0] embeds the version: "FT language 1.4.0 — requires ..."
    text = re.sub(r"(FT language )\d+\.\d+\.\d+", rf"\g<1>{version}", text, count=1)
    return text


def update_brew_text(text: str, version: str, sha: str) -> str:
    text = sub_once(
        r'(url "https://github\.com/mfangtao/ft-lang/releases/download/v)[^/]*(/ft-portable\.zip")',
        rf"\g<1>{version}\g<2>",
        text,
        "brew url",
    )
    text = sub_once(
        r'(version ")[^"]*(")',
        rf"\g<1>{version}\g<2>",
        text,
        "brew version",
    )
    text = sub_once(
        r'(sha256 ")[0-9a-fA-F]{64}(")',
        rf"\g<1>{sha}\g<2>",
        text,
        "brew sha256",
    )
    return text


def apply_update(path: Path, version: str, sha: str, kind: str) -> bool:
    """Rewrite *path* in place. Returns True if the file changed."""
    if not path.is_file():
        raise SystemExit(f"error: missing {kind} file: {path}")
    with open(path, "r", encoding="utf-8", newline="") as f:
        old = f.read()
    new = update_scoop_text(old, version, sha) if kind == "scoop" else update_brew_text(old, version, sha)
    if new == old:
        log(f"  {path}: already up to date")
        return False
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    log(f"  {path}: updated -> {version} / {sha[:12]}...")
    return True


def commit_tap(repo: Path, message: str, do_commit: bool) -> bool:
    dirty = run_git(repo, "status", "--porcelain").stdout.strip()
    if not dirty:
        log(f"  {repo.name}: clean, no commit")
        return False
    if not do_commit:
        log(f"  {repo.name}: dirty, skipping commit (--no-commit)")
        return False
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-m", message)
    log(f"  {repo.name}: committed {message!r}")
    return True


def resolve_dir(cli: str | None, env: str, sibling: str) -> Path:
    if cli:
        return Path(cli).expanduser().resolve()
    if os.environ.get(env):
        return Path(os.environ[env]).expanduser().resolve()
    # <this-repo>/scripts/bump_taps.py -> <this-repo>/../<sibling>
    return (Path(__file__).resolve().parents[2] / sibling).resolve()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", help="release version, e.g. v1.4.1 or 1.4.1")
    ap.add_argument("--hash", dest="given_hash", help="skip the API and use this sha256 for ft-portable.zip")
    ap.add_argument("--scoop-dir", help="path to the ft-scoop checkout (default: ../ft-scoop)")
    ap.add_argument("--brew-dir", help="path to the homebrew-ft checkout (default: ../homebrew-ft)")
    ap.add_argument("--no-commit", action="store_true", help="update files but do not git commit")
    ap.add_argument("--repo", default=REPO, help=f"GitHub repo for release lookup (default: {REPO})")
    args = ap.parse_args(argv)

    version, sha = fetch_version_info(args.repo, normalize_version(args.version), args.given_hash)
    log(f"Target: ft-lang {version}  sha256={sha}")

    scoop_dir = resolve_dir(args.scoop_dir, "FT_SCOOP_DIR", "ft-scoop")
    brew_dir = resolve_dir(args.brew_dir, "FT_HOMEBREW_DIR", "homebrew-ft")
    log(f"Scoop checkout:  {scoop_dir}")
    log(f"Brew checkout:   {brew_dir}")

    changed = False
    log("Updating ft-scoop ...")
    if apply_update(scoop_dir / SCOOOP_MANIFEST, version, sha, "scoop"):
        changed = True
        commit_tap(scoop_dir, f"ft-lang {version} scoop manifest", not args.no_commit)
    log("Updating homebrew-ft ...")
    if apply_update(brew_dir / BREW_FORMULA, version, sha, "brew"):
        changed = True
        commit_tap(brew_dir, f"ft-lang {version} homebrew formula", not args.no_commit)

    if changed:
        log("Done. Review with `git -C <tap> log -1` and push when ready:")
        log(f"  git -C {scoop_dir} push")
        log(f"  git -C {brew_dir} push")
    else:
        log(f"Done. Taps already track ft-lang {version}; nothing to commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
