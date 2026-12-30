"""Tests for CHANGELOG.md and tools/check_release.py."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tools import check_release  # noqa: E402


SAMPLE_CHANGELOG = """# Changelog

## [Unreleased]

## [1.2.0] - 2026-12-29

### Added
- New feature A.

### Fixed
- Bug fix B.

## [1.1.0] - 2026-12-01

### Added
- Earlier feature.

[Unreleased]: https://example.com/compare/v1.2.0...HEAD
[1.2.0]: https://example.com/compare/v1.1.0...v1.2.0
[1.1.0]: https://example.com/releases/tag/v1.1.0
"""


class ReleaseCheckTests(unittest.TestCase):
    def test_matching_tag_writes_version_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            version_file = tmp_path / "kompas_version.py"
            changelog = tmp_path / "CHANGELOG.md"
            output = tmp_path / "notes.md"
            version_file.write_text('__version__ = "1.2.0"\n', encoding="utf-8")
            changelog.write_text(SAMPLE_CHANGELOG, encoding="utf-8")

            rc = check_release.main(
                ["v1.2.0", "-o", str(output), "--version-file", str(version_file), "--changelog", str(changelog)]
            )

            self.assertEqual(rc, 0)
            self.assertEqual(output.read_text(encoding="utf-8"), "### Added\n- New feature A.\n\n### Fixed\n- Bug fix B.\n")
            self.assertEqual(
                check_release.extract_changelog_section(SAMPLE_CHANGELOG, "1.1.0"),
                "### Added\n- Earlier feature.",
            )

    def test_mismatched_tag_fails_with_clear_message(self):
        with self.assertRaises(SystemExit) as raised:
            check_release.check_release("v0.1.2")

        self.assertIn("v0.1.2", str(raised.exception))
        self.assertIn("does not match __version__", str(raised.exception))

    def test_missing_changelog_section_fails_with_clear_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            version_file = tmp_path / "kompas_version.py"
            changelog = tmp_path / "CHANGELOG.md"
            version_file.write_text('__version__ = "9.9.9"\n', encoding="utf-8")
            changelog.write_text(SAMPLE_CHANGELOG, encoding="utf-8")

            with self.assertRaises(SystemExit) as raised:
                check_release.check_release("v9.9.9", version_file=version_file, changelog=changelog)

            self.assertIn("no '## [9.9.9]' section", str(raised.exception))

    def test_repo_changelog_has_unreleased_and_valid_sections(self):
        text = check_release.DEFAULT_CHANGELOG.read_text(encoding="utf-8")
        self.assertIn("\n## [Unreleased]\n", text)
        notes = check_release.extract_changelog_section(text, "0.1.1")
        self.assertIn("CSV telemetry logging", notes)
        self.assertNotIn("[0.1.1]:", notes)


if __name__ == "__main__":
    unittest.main()
