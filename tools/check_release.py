#!/usr/bin/env python3
"""Verify a release tag matches __version__ and extract its CHANGELOG.md notes.

Usage:
    python tools/check_release.py v1.0.0 -o release_notes.md
"""

import argparse
from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VERSION_FILE = REPO_ROOT / "src" / "kompas_version.py"
DEFAULT_CHANGELOG = REPO_ROOT / "CHANGELOG.md"


def read_version(version_file: Path) -> str:
    text = version_file.read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']\s*$', text, re.M)
    if not match:
        raise SystemExit(f"error: could not find __version__ in {version_file}")
    return match.group(1)


def extract_changelog_section(changelog_text: str, version: str) -> str:
    target_re = re.compile(rf"^##\s+\[{re.escape(version)}\](?:\([^)]*\))?(?:\s+[-–—]\s+.*)?\s*$")
    section_re = re.compile(r"^##\s+")
    ref_link_re = re.compile(r"^\[[^\]]+\]:\s+\S+\s*$")

    lines = changelog_text.splitlines()
    start = None
    for idx, line in enumerate(lines):
        if target_re.match(line):
            start = idx + 1
            break
    if start is None:
        raise SystemExit(f"error: CHANGELOG.md has no '## [{version}]' section")

    body_lines = []
    for line in lines[start:]:
        if section_re.match(line):
            break
        body_lines.append(line)

    while body_lines and (not body_lines[-1].strip() or ref_link_re.match(body_lines[-1])):
        body_lines.pop()
    while body_lines and not body_lines[0].strip():
        body_lines.pop(0)

    notes = "\n".join(body_lines)
    if not notes:
        raise SystemExit(f"error: CHANGELOG.md section '## [{version}]' is empty")
    return notes


def check_release(tag: str, version_file: Path = DEFAULT_VERSION_FILE, changelog: Path = DEFAULT_CHANGELOG) -> str:
    if tag.startswith("refs/tags/"):
        tag = tag[len("refs/tags/"):]
    version = read_version(version_file)
    if not tag.startswith("v"):
        raise SystemExit(f"error: tag '{tag}' must start with 'v' (expected 'v{version}')")
    tag_version = tag[1:]
    if tag_version != version:
        raise SystemExit(
            f"error: tag '{tag}' (version '{tag_version}') does not match __version__ '{version}' in {version_file}"
        )
    return extract_changelog_section(changelog.read_text(encoding="utf-8"), version)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verify release tag and extract CHANGELOG section.")
    parser.add_argument("tag", help="git release tag, e.g. v1.0.0")
    parser.add_argument("-o", "--output", help="write extracted release notes to this file")
    parser.add_argument("--version-file", type=Path, default=DEFAULT_VERSION_FILE)
    parser.add_argument("--changelog", type=Path, default=DEFAULT_CHANGELOG)
    args = parser.parse_args(argv)

    notes = check_release(args.tag, version_file=args.version_file, changelog=args.changelog)
    if args.output:
        Path(args.output).write_text(notes + "\n", encoding="utf-8")
    else:
        print(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
