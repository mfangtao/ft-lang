"""`ft changelog` — release history from files and git.

File side: parse a Keep-a-Changelog style `CHANGELOG.md` (headings
`## <version> — <date> (<title>)`, `- ` bullets, continuation lines) into
releases, list them, show one release, or verify the top entry against
`ft/version.py` (`--check`, a release pre-flight gate).

Git side (`--from-git [RANGE]`): read `git log` (conventional commits
`type(scope): desc`; non-conventional subjects fall back to `Other`),
group by kind in a fixed order and render a Markdown release-notes draft
ready to paste into CHANGELOG.md. Deterministic for a given range/date.

CLI: `ft changelog [FILE] [--version X] [--json] [--limit N] [--check]`
     `ft changelog --from-git [RANGE] [--release X] [--date D] [--dir DIR]`
"""
from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
from typing import Dict, List, Optional, Tuple

from .errors import FTError
from .version import __version__

__all__ = [
    "CHANGELOG_VERSION", "parse_changelog", "find_release", "check_changelog",
    "next_version", "parse_commit", "collect_commits", "group_commits",
    "render_notes", "releases_to_json", "render_list",
]

CHANGELOG_VERSION = 1

_HEAD_RE = re.compile(
    r"^##\s+\[?v?(\d+\.\d+\.\d+[0-9A-Za-z.\-+]*(?:\+[0-9A-Za-z.\-]+)?)\]?"
    r"[ \t]*(?:[—–\-]+[ \t]*)?(.*)$")
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_TITLE_RE = re.compile(r"\(([^()]*)\)\s*$")
_UNRELEASED_RE = re.compile(r"^##\s+\[?Unreleased\]?", re.IGNORECASE)

# Conventional-commit type -> release-note group, in output order.
_TYPE_GROUP = {
    "feat": "Features",
    "fix": "Fixes",
    "perf": "Performance",
    "refactor": "Refactor",
    "docs": "Docs",
    "doc": "Docs",
    "test": "Tests",
    "tests": "Tests",
    "build": "Build & CI",
    "ci": "Build & CI",
    "chore": "Maintenance",
    "revert": "Maintenance",
    "auto": "Maintenance",
    "style": "Maintenance",
}
_GROUP_ORDER = ["Features", "Fixes", "Performance", "Refactor", "Docs",
                "Tests", "Build & CI", "Maintenance", "Other"]

_CONV_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*)(?:\(([^)]*)\))?!?:\s*(.+)$")


def _clean(s: str) -> str:
    return s.strip().rstrip("\r")


def parse_changelog(text: str) -> List[Dict]:
    """Parse CHANGELOG markdown into releases (file order preserved).

    Each release: `{version, date, title, bullets, notes}`. `notes` is the
    verbatim section text (heading through last non-blank line).
    Headings with `—`/`–`/`-` separators, optional `v` prefix, optional
    `[version]` link brackets, optional date and `(title)`. An
    `## Unreleased` heading yields version `Unreleased`.
    """
    lines = text.splitlines()
    releases: List[Dict] = []
    cur: Optional[Dict] = None
    cur_lines: List[str] = []
    prose: List[str] = []

    def flush() -> None:
        nonlocal cur, cur_lines, prose
        if cur is None:
            return
        while cur_lines and not cur_lines[-1].strip():
            cur_lines.pop()
        cur["notes"] = "\n".join(cur_lines).strip("\n")
        if not cur["bullets"] and prose:
            # Legacy prose-only entry (e.g. the initial 1.0.0 note): treat
            # the paragraph as one bullet so it still lists and counts.
            cur["bullets"] = [" ".join(prose)]
        releases.append(cur)
        cur, cur_lines, prose = None, [], []

    for raw in lines:
        line = raw.rstrip("\r")
        if line.startswith("## "):
            m = _HEAD_RE.match(line)
            if m:
                flush()
                version, rest = m.group(1), _clean(m.group(2))
                dm = _DATE_RE.search(rest)
                date = dm.group(1) if dm else ""
                tm = _TITLE_RE.search(rest)
                title = _clean(tm.group(1)) if tm else ""
                cur = {"version": version, "date": date, "title": title,
                       "bullets": []}
                cur_lines = [line]
                continue
            if _UNRELEASED_RE.match(line):
                flush()
                cur = {"version": "Unreleased", "date": "", "title": "",
                       "bullets": []}
                cur_lines = [line]
                continue
            # Some other `## ` heading (e.g. link footer): ends the release.
            flush()
            cur_lines = []
            continue
        if cur is None:
            continue
        cur_lines.append(line)
        stripped = line.lstrip()
        if stripped.startswith("- ") or stripped.startswith("* "):
            cur["bullets"].append(_clean(stripped[2:]))
        elif stripped and cur["bullets"] and (line[:1] in (" ", "\t")):
            cur["bullets"][-1] = cur["bullets"][-1] + " " + _clean(stripped)
        elif stripped and not cur["bullets"] and not stripped.startswith("#"):
            prose.append(_clean(stripped))
    flush()
    return releases


def find_release(releases: List[Dict], version: str) -> Optional[Dict]:
    want = version.lstrip("vV")
    for r in releases:
        if r["version"] == version or r["version"].lstrip("vV") == want \
                or r["version"] == f"v{want}":
            return r
    return None


def check_changelog(releases: List[Dict], current: str = __version__) -> List[str]:
    """Release pre-flight issues; empty list means the file is consistent.

    Rules: at least one release; no duplicate versions; every release has
    at least one bullet; the top entry is the current version and carries
    a date (older entries may predate the date convention).
    """
    issues: List[str] = []
    if not releases:
        return ["no release headings found (expected `## <version> — <date>`)"]
    seen = set()
    for i, r in enumerate(releases):
        v = r["version"]
        if v in seen:
            issues.append(f"duplicate release heading: {v}")
        seen.add(v)
        if i == 0 and v != "Unreleased" and not r["date"]:
            issues.append(f"{v}: top entry missing date (YYYY-MM-DD)")
        if not r["bullets"]:
            issues.append(f"{v}: no bullet entries")
    top = releases[0]["version"]
    if top != current:
        issues.append(
            f"top entry is {top} but ft/version.py is {current} "
            f"(update CHANGELOG.md before tagging)")
    return issues


def next_version(current: str, part: str = "patch") -> str:
    nums = current.split("+")[0].split("-")[0].split(".")
    if len(nums) != 3 or not all(n.isdigit() for n in nums):
        raise FTError(f"changelog: bad version {current!r} (want X.Y.Z)")
    major, minor, patch = (int(n) for n in nums)
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise FTError(f"changelog: unknown bump part {part!r} (major|minor|patch)")


def parse_commit(subject: str) -> Tuple[str, str, str]:
    """`fix(ci): msg` -> ("fix", "ci", "msg"); plain subject -> ("", "", subj)."""
    s = _clean(subject)
    m = _CONV_RE.match(s)
    if not m:
        return "", "", s
    typ = m.group(1).lower()
    if typ not in _TYPE_GROUP:
        return "", "", s
    return typ, _clean(m.group(2) or ""), _clean(m.group(3))


def _git(root: str, args: List[str]) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", root] + args,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace")
    except OSError as e:
        raise FTError(f"changelog: cannot run git: {e}")
    if proc.returncode != 0:
        msg = _clean((proc.stderr or "").splitlines()[0]) if proc.stderr \
            else f"exit {proc.returncode}"
        raise FTError(f"changelog: git {' '.join(args[:2])} failed: {msg}")
    return proc.stdout


def collect_commits(root: str = ".", rev_range: Optional[str] = None) -> List[Dict]:
    """Commits reachable in `rev_range` (`A..B`, default: last tag..HEAD,
    else HEAD), newest first, merge commits skipped."""
    if not os.path.isdir(root):
        raise FTError(f"changelog: not a directory: {root}")
    _git(root, ["rev-parse", "--git-dir"])
    rng = rev_range
    if rng is None:
        try:
            tag = _git(root, ["describe", "--tags", "--abbrev=0"]).strip()
        except FTError:  # no reachable tag (or shallow clone without tags)
            tag = ""
        rng = f"{tag}..HEAD" if tag else "HEAD"
    out = _git(root, ["log", "--no-merges", "--date=short",
                      "--format=%h%x1f%ad%x1f%s", rng, "--"])
    commits: List[Dict] = []
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\x1f")
        if len(parts) < 3:
            continue
        h, date, subject = parts[0], parts[1], "\x1f".join(parts[2:])
        typ, scope, desc = parse_commit(subject)
        commits.append({"hash": h.strip(), "date": date.strip(),
                        "subject": subject, "type": typ, "scope": scope,
                        "desc": desc})
    return commits


def group_commits(commits: List[Dict]) -> Dict[str, List[Dict]]:
    """Group parsed commits by release-note section (fixed key order)."""
    groups: Dict[str, List[Dict]] = {}
    for c in commits:
        g = _TYPE_GROUP.get(c.get("type", ""), "Other")
        groups.setdefault(g, []).append(c)
    return {g: groups[g] for g in _GROUP_ORDER if g in groups}


def render_notes(version: str, date: str, commits: List[Dict],
                 title: str = "") -> str:
    """Markdown release-notes draft: heading + one `### group` per kind."""
    head = f"## {version} — {date}"
    if title:
        head += f" ({title})"
    out = [head]
    for g, items in group_commits(commits).items():
        out.append("")
        out.append(f"### {g}")
        out.append("")
        for c in items:
            text = c["desc"]
            if c.get("scope"):
                text = f"**{c['scope']}**: {text}"
            out.append(f"- {text} ({c['hash']})")
    if len(out) == 1:
        out.append("")
        out.append("- (no commits in range)")
        out.append("")
        return "\n".join(out).rstrip("\n") + "\n"
    return "\n".join(out) + "\n"


def releases_to_json(releases: List[Dict]) -> str:
    return json.dumps({"version": CHANGELOG_VERSION, "releases": releases},
                      indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def render_list(releases: List[Dict], limit: int = 20) -> str:
    if not releases:
        return "no releases found"
    out = [f"{len(releases)} release(s)"]
    for r in releases[:max(limit, 0)]:
        date = r["date"] or "----------"
        title = f"  {r['title']}" if r["title"] else ""
        out.append(f"  {r['version']:<10} {date}  {len(r['bullets'])} "
                   f"bullet(s){title}")
    if len(releases) > limit:
        out.append(f"  ... and {len(releases) - limit} more releases")
    return "\n".join(out)


def build_draft(root: str = ".", rev_range: Optional[str] = None,
                release: Optional[str] = None, date: Optional[str] = None,
                title: str = "", bump: str = "patch") -> Dict:
    """Draft release notes from git history for `root`."""
    commits = collect_commits(root, rev_range)
    version = release or next_version(__version__, bump)
    day = date or datetime.date.today().isoformat()
    if not _DATE_RE.fullmatch(day):
        raise FTError(f"changelog: bad date {day!r} (want YYYY-MM-DD)")
    return {
        "version": version,
        "date": day,
        "title": title,
        "range": rev_range or "",
        "commits": commits,
        "groups": {g: [c["hash"] for c in cs]
                   for g, cs in group_commits(commits).items()},
        "markdown": render_notes(version, day, commits, title),
    }
