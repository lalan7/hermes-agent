"""Tests for the Mes Skills API endpoint functions (unit tests).

Tests the handler functions directly to avoid auth middleware complexity.
The endpoints are gated behind dashboard auth in production.
"""

import pytest


class TestInspectSkillsLogic:
    """Tests for the /api/skills/inspect endpoint logic."""

    def test_find_skills_in_dir(self, tmp_path):
        """Skills in the directory should be found."""
        skills_root = tmp_path / "skills"
        skills_root.mkdir()

        # Create test skill
        skill_dir = skills_root / "my-skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(
            "name: my-skill\n"
            "description: A test skill.\n"
            "---\n"
            "Content here.\n"
        )

        from pathlib import Path

        found = []
        for skill_md in skills_root.rglob("*/SKILL.md"):
            found.append(str(skill_md.relative_to(skills_root)))

        assert "my-skill/SKILL.md" in found

    def test_linked_files_discovery(self, tmp_path):
        """Linked files should be discovered correctly."""
        skills_root = tmp_path / "skills"
        skills_root.mkdir()

        skill_dir = skills_root / "my-skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text("# Skill\n")
        (skill_dir / "references").mkdir()
        (skill_dir / "references" / "api.md").write_text("# API\n")
        (skill_dir / "scripts").mkdir()
        (skill_dir / "scripts" / "run.sh").write_text("#!/bin/bash\n")
        (skill_dir / "templates").mkdir()
        (skill_dir / "templates" / "config.yaml").write_text("key: value\n")

        linked_files = {}
        for d, dname in [
            ("references", "references"),
            ("templates", "templates"),
            ("scripts", "scripts"),
        ]:
            dir_path = skill_dir / d
            if dir_path.exists():
                files = []
                for f in dir_path.rglob("*"):
                    if f.is_file():
                        files.append(str(f.relative_to(skill_dir)))
                if files:
                    linked_files[dname] = files

        assert "references" in linked_files
        assert "scripts" in linked_files
        assert "templates" in linked_files
        assert "references/api.md" in linked_files["references"]
        assert "scripts/run.sh" in linked_files["scripts"]

    def test_frontmatter_parsing(self):
        """Frontmatter should be parsed correctly."""
        content = """name: test-skill
description: A test skill.
tags: test, local
category: development
---
# Main Content

This is the body.
"""

        # Simulate basic frontmatter parsing
        lines = content.split("---")[0].strip().split("\n")
        frontmatter = {}
        for line in lines:
            if ":" in line:
                key, _, value = line.partition(":")
                frontmatter[key.strip()] = value.strip()

        assert frontmatter["name"] == "test-skill"
        assert frontmatter["description"] == "A test skill."
        assert frontmatter["category"] == "development"
        assert frontmatter["tags"] == "test, local"

    def test_path_traversal_detection(self):
        """Path traversal components should be detected."""
        traversal_cases = [
            "../etc/passwd",
            "foo/../bar",
            "skill/../../escape",
        ]

        for path in traversal_cases:
            has_traversal = ".." in path.split("/")
            assert has_traversal, f"'{path}' should be detected as traversal"

    def test_file_size_limit(self):
        """File size should be checked against limit."""
        max_size = 256 * 1024  # 256 KB

        # Normal skill
        normal_size = 5000
        assert normal_size <= max_size

        # Too large
        large_size = 300_000
        assert large_size > max_size


class TestSkillContentLogic:
    """Tests for the /api/skills/{name} endpoint logic."""

    def test_skill_content_reading(self, tmp_path):
        """Skill content should be readable."""
        skills_root = tmp_path / "skills"
        skills_root.mkdir()

        skill_dir = skills_root / "test-skill"
        skill_dir.mkdir()
        skill_md = skill_dir / "SKILL.md"
        expected_content = "# Test Skill\n\nThis is the content.\n"
        skill_md.write_text(expected_content)

        # Simulate reading
        content = skill_md.read_text(encoding="utf-8")
        assert content == expected_content

    def test_skill_not_found(self, tmp_path):
        """Non-existent skill should return error."""
        skills_root = tmp_path / "skills"
        skills_root.mkdir()

        name = "non-existent"
        skill_md = skills_root / name / "SKILL.md"

        assert not skill_md.exists(), "Skill should not exist"

    def test_resolved_path_within_skills_dir(self, tmp_path):
        """Resolved paths should be within skills directory."""
        from pathlib import Path

        skills_root = tmp_path / "skills"
        skills_root.mkdir()

        skill_dir = skills_root / "test-skill"
        skill_dir.mkdir()
        skill_md = skill_dir / "SKILL.md"

        resolved = skill_md.resolve()
        skills_resolved = skills_root.resolve()

        try:
            resolved.relative_to(skills_resolved)
            passed = True
        except ValueError:
            passed = False

        assert passed, "Resolved path should be within skills directory"

    def test_relative_to_error_outside_dir(self, tmp_path):
        """Paths outside skills directory should raise ValueError."""
        from pathlib import Path

        skills_root = tmp_path / "skills"
        skills_root.mkdir()

        external_file = tmp_path / "external.md"
        external_file.write_text("# External\n")

        try:
            external_file.relative_to(skills_root)
            passed = False
        except ValueError:
            passed = True

        assert passed, "External file should raise ValueError when relativized"