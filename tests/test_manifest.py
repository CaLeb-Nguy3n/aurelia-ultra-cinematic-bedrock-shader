"""Tests for Bedrock manifest generation and UUID integrity."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from common import ALLOWED_PROFILE_IDS, is_valid_uuid, load_pack_meta, load_quality_profiles
from generate_manifest import build_manifest_dict
from validate_pack import ValidationCollector, validate_manifest_file


class TestManifestGeneration(unittest.TestCase):
    def setUp(self) -> None:
        self.meta = load_pack_meta()
        self.default_id, self.profiles = load_quality_profiles()

    def test_combined_manifest_schema_and_subpacks(self) -> None:
        manifest = build_manifest_dict(self.meta, self.profiles, standalone_profile=None)
        self.assertEqual(manifest["format_version"], 2)
        self.assertIn("pbr", manifest["capabilities"])
        self.assertEqual(manifest["header"]["min_engine_version"], [1, 21, 120])
        self.assertNotEqual(manifest["header"]["uuid"], manifest["modules"][0]["uuid"])
        self.assertTrue(is_valid_uuid(manifest["header"]["uuid"]))
        self.assertTrue(is_valid_uuid(manifest["modules"][0]["uuid"]))

        folders = [sp["folder_name"] for sp in manifest["subpacks"]]
        self.assertEqual(set(folders), set(ALLOWED_PROFILE_IDS))
        tiers = [sp["memory_tier"] for sp in manifest["subpacks"]]
        self.assertEqual(tiers, sorted(tiers))
        self.assertEqual(len(tiers), len(set(tiers)))

    def test_all_standalone_profiles_have_globally_unique_uuids(self) -> None:
        seen: set[str] = set()
        combined = build_manifest_dict(self.meta, self.profiles, standalone_profile=None)
        for u in (combined["header"]["uuid"], combined["modules"][0]["uuid"]):
            self.assertNotIn(u, seen)
            seen.add(u)

        for pid in ALLOWED_PROFILE_IDS:
            m = build_manifest_dict(self.meta, self.profiles, standalone_profile=pid)
            self.assertNotIn("subpacks", m)
            for u in (m["header"]["uuid"], m["modules"][0]["uuid"]):
                self.assertTrue(is_valid_uuid(u))
                self.assertNotIn(u, seen, f"Duplicate UUID for profile {pid}: {u}")
                seen.add(u)

    def test_rejects_unsupported_profile_name(self) -> None:
        with self.assertRaises(ValueError):
            build_manifest_dict(self.meta, self.profiles, standalone_profile="../escape")

    def test_validator_rejects_duplicate_uuids_and_unsupported_fields(self) -> None:
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            bad_manifest = Path(tmp) / "manifest.json"
            bad_manifest.write_text(
                json.dumps(
                    {
                        "format_version": 2,
                        "header": {
                            "name": "Bad",
                            "description": "Bad",
                            "uuid": "4f8b92e1-3c6a-4d75-b20e-9a41c7e83d12",
                            "version": [1, 0, 0],
                            "min_engine_version": [1, 21, 120],
                        },
                        "modules": [
                            {
                                "description": "dup",
                                "type": "resources",
                                "uuid": "4f8b92e1-3c6a-4d75-b20e-9a41c7e83d12",
                                "version": [1, 0, 0],
                            }
                        ],
                        "capabilities": ["pbr"],
                        "fake_field": True,
                    }
                ),
                encoding="utf-8",
            )
            collector = ValidationCollector()
            validate_manifest_file(bad_manifest, collector)
            joined = "\n".join(collector.errors)
            self.assertIn("Duplicate UUID", joined)
            self.assertIn("Unsupported top-level manifest fields", joined)


if __name__ == "__main__":
    unittest.main()
