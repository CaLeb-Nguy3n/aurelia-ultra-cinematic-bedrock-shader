"""Tests for quality profile scaling, settings honesty, and source validation."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from common import ALLOWED_PROFILE_IDS, SOURCE_DIR, load_quality_profiles, read_json
from validate_pack import ValidationCollector, validate_source_and_settings


class TestSettingsAndProfiles(unittest.TestCase):
    def test_source_and_settings_validation_passes(self) -> None:
        collector = ValidationCollector()
        validate_source_and_settings(collector)
        self.assertEqual(collector.errors, [])

    def test_balanced_is_default_and_cost_increases_monotonically(self) -> None:
        default_id, profiles = load_quality_profiles()
        self.assertEqual(default_id, "balanced")
        ids = [p["id"] for p in profiles]
        self.assertEqual(tuple(ids), ALLOWED_PROFILE_IDS)

        costs = [p["analytical_cost_index"] for p in profiles]
        self.assertEqual(costs, sorted(costs))
        self.assertEqual(len(costs), len(set(costs)))

    def test_every_exposed_setting_declares_honest_support_tier(self) -> None:
        schema = read_json(SOURCE_DIR / "settings" / "settings_schema.json")
        allowed_tiers = {
            "official_vibrant_visuals",
            "vanilla_fallback_and_vibrant",
            "video_settings_paired",
            "unsupported_unmodified_client",
        }
        seen_keys: set[str] = set()
        for entry in schema["settings"]:
            self.assertNotIn(entry["key"], seen_keys)
            seen_keys.add(entry["key"])
            self.assertIn(entry["support_tier"], allowed_tiers)
            self.assertTrue(entry["modifies"])

        # Motion blur and DoF must explicitly declare unsupported_unmodified_client
        by_key = {e["key"]: e for e in schema["settings"]}
        self.assertEqual(by_key["depth_of_field"]["support_tier"], "unsupported_unmodified_client")
        self.assertEqual(by_key["motion_blur"]["support_tier"], "unsupported_unmodified_client")
        self.assertFalse(by_key["motion_blur"]["default"])

    def test_thermal_safe_profile_reduces_mobile_gpu_load(self) -> None:
        _, profiles = load_quality_profiles()
        by_id = {p["id"]: p for p in profiles}
        ts = by_id["thermal_safe"]
        bal = by_id["balanced"]
        self.assertTrue(ts["thermal_safe_mode"])
        self.assertTrue(ts["battery_saving_mode"])
        self.assertFalse(ts["water_caustics_enabled"])
        self.assertLess(ts["water_wave_octaves"], bal["water_wave_octaves"])
        self.assertLess(ts["analytical_cost_index"], bal["analytical_cost_index"])


if __name__ == "__main__":
    unittest.main()
