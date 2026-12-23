"""End-to-end tests for deterministic packaging, archive integrity, security, and reports."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from build_pack import build_standalone_profile, generate_preview_assets
from common import ALLOWED_PROFILE_IDS, safe_resolve_under, sha256_file
from package_mcpack import create_pack_archive, package_artifacts
from performance_report import generate_reports
from validate_pack import ValidationCollector, validate_archives


class TestBuildAndPackaging(unittest.TestCase):
    def test_safe_resolve_blocks_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "sandbox"
            base.mkdir()
            with self.assertRaises(ValueError):
                safe_resolve_under(base, base / ".." / "escape.txt")

    def test_deterministic_archive_checksums_and_contents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dist1 = tmp_path / "dist1"
            dist2 = tmp_path / "dist2"

            m1 = package_artifacts(["potato", "balanced"], dist_dir=dist1, build_id="testsha1")
            m2 = package_artifacts(["potato", "balanced"], dist_dir=dist2, build_id="testsha1")

            self.assertEqual(len(m1["artifacts"]), len(m2["artifacts"]))
            # Verify identical SHA-256 across repeated deterministic builds
            hashes1 = {a["filename"]: a["sha256"] for a in m1["artifacts"]}
            hashes2 = {a["filename"]: a["sha256"] for a in m2["artifacts"]}
            self.assertEqual(hashes1, hashes2)

            # Validate archives & checksums
            collector = ValidationCollector()
            validate_archives(dist1, collector)
            self.assertEqual(collector.errors, [])

            # Verify .mcpack has manifest.json at archive root and pack_icon.png
            all_mcpack = next(dist1.glob("*-all-profiles.mcpack"))
            with zipfile.ZipFile(all_mcpack, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("manifest.json", names)
                self.assertIn("pack_icon.png", names)
                self.assertIn("subpacks/balanced/shadows/global.json", names)

    def test_symlink_rejected_during_packaging(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "pack_src"
            src.mkdir()
            outside = tmp_path / "secret.txt"
            outside.write_text("sensitive", encoding="utf-8")
            (src / "link.txt").symlink_to(outside)
            with self.assertRaises(ValueError):
                create_pack_archive(src, tmp_path / "out.mcpack")

    def test_preview_and_report_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            previews = generate_preview_assets(tmp_path / "previews")
            self.assertEqual(len(previews), 3)
            for p in previews:
                self.assertTrue(p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

            reports = generate_reports(tmp_path / "reports")
            self.assertEqual(len(reports), 4)
            for r in reports:
                self.assertTrue(r.is_file())
                self.assertGreater(r.stat().st_size, 100)

    def test_all_standalone_profiles_stage_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "profiles"
            for pid in ALLOWED_PROFILE_IDS:
                out = build_standalone_profile(pid, staging)
                self.assertTrue((out / "manifest.json").is_file())
                self.assertTrue(sha256_file(out / "manifest.json"))


if __name__ == "__main__":
    unittest.main()
