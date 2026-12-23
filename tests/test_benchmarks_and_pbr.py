"""Tests for architectural PBR texture sets (normal/height/MERS) and benchmark calibration."""

from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from build_pack import build_combined_pack
from calibrate_benchmarks import REQUIRED_CSV_COLUMNS, analyze_and_calibrate
from common import SOURCE_DIR, read_json


class TestArchitecturalPBRAndCalibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack_dir = Path(cls._tmp.name) / "pack"
        build_combined_pack(cls.pack_dir)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_architectural_pbr_categories_present_and_mutually_exclusive(self) -> None:
        pbr_src = read_json(SOURCE_DIR / "common" / "pbr_defaults.json")
        categories = {m["category"] for m in pbr_src["material_texture_sets"]}
        for required_cat in ("metal_ore", "metal_block", "ice", "copper", "stained_glass"):
            self.assertIn(required_cat, categories)

        # Verify deepslate ore subdirectory, ice, copper, and stained glass texture sets exist
        expected_sets = [
            "iron_ore.texture_set.json",
            "deepslate/deepslate_iron_ore.texture_set.json",
            "deepslate/deepslate_diamond_ore.texture_set.json",
            "ice.texture_set.json",
            "ice_packed.texture_set.json",
            "blue_ice.texture_set.json",
            "copper_block.texture_set.json",
            "exposed_copper.texture_set.json",
            "weathered_copper.texture_set.json",
            "oxidized_copper.texture_set.json",
            "cut_copper.texture_set.json",
            "oxidized_cut_copper.texture_set.json",
            "glass.texture_set.json",
            "glass_light_blue.texture_set.json",
            "glass_purple.texture_set.json",
            "tinted_glass.texture_set.json",
        ]
        blocks_root = self.pack_dir / "textures" / "blocks"
        for rel in expected_sets:
            ts_path = blocks_root / rel
            self.assertTrue(ts_path.is_file(), f"Missing PBR texture set: {rel}")
            tset = read_json(ts_path)["minecraft:texture_set"]
            self.assertFalse(
                "normal" in tset and "heightmap" in tset,
                f"normal and heightmap must be mutually exclusive in {rel}",
            )
            self.assertTrue(
                "normal" in tset or "heightmap" in tset,
                f"Expected normal or heightmap relief in {rel}",
            )

    def test_copper_oxidation_progresses_metalness_and_roughness(self) -> None:
        pbr_src = read_json(SOURCE_DIR / "common" / "pbr_defaults.json")
        by_name = {m["name"]: m for m in pbr_src["material_texture_sets"]}
        stages = ["copper_block", "exposed_copper", "weathered_copper", "oxidized_copper"]
        metalness = [by_name[s]["metalness"] for s in stages]
        roughness = [by_name[s]["roughness"] for s in stages]
        self.assertEqual(metalness, sorted(metalness, reverse=True))
        self.assertEqual(roughness, sorted(roughness))

    def test_potato_subpack_disables_pbr_relief_maps(self) -> None:
        potato_ts = read_json(
            self.pack_dir / "subpacks" / "potato" / "textures" / "blocks" / "iron_ore.texture_set.json"
        )["minecraft:texture_set"]
        balanced_ts = read_json(
            self.pack_dir / "subpacks" / "balanced" / "textures" / "blocks" / "iron_ore.texture_set.json"
        )["minecraft:texture_set"]
        self.assertNotIn("heightmap", potato_ts)
        self.assertNotIn("normal", potato_ts)
        self.assertIn("heightmap", balanced_ts)

    def test_template_logs_stay_provisional_without_fabricating_metrics(self) -> None:
        res = analyze_and_calibrate()
        self.assertEqual(res["schema_errors"], [])
        self.assertEqual(res["verified_completed_runs"], 0)
        self.assertGreaterEqual(res["template_rows_ignored"], 4)
        self.assertEqual(res["overall_status"], "provisional_awaiting_physical_captures")
        for fam in ("Adreno", "Mali", "Immortalis", "Xclipse"):
            self.assertEqual(res["gpu_families"][fam]["evidence_status"], "provisional_no_physical_logs")

    def test_calibration_detects_throttling_and_ranking_reversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            logs_dir = Path(tmp)
            csv_path = logs_dir / "unit_fixture.csv"
            cols = sorted(REQUIRED_CSV_COLUMNS)
            rows = [
                # Adreno: balanced passes cleanly in both forward & reversed; high throttles -> suggests balanced + fog reduction
                {
                    "device_model": "Fixture_A", "gpu_family": "Adreno", "gpu_model": "Adreno 730",
                    "soc": "SD8G2", "android_version": "14", "minecraft_version": "1.21.120",
                    "pack_version": "1.1.0", "profile_id": "balanced", "dimension": "overworld",
                    "run_order_group": "forward", "iteration": "1", "ambient_temp_c": "24.0",
                    "temp_start_c": "31.0", "temp_end_c": "36.0", "battery_drain_pct": "3.0",
                    "brightness_pct": "50", "power_mode": "normal", "avg_fps": "55.0",
                    "frame_time_p50_ms": "18.1", "frame_time_p95_ms": "24.0", "frame_time_p99_ms": "28.0",
                    "gpu_time_ms": "14.2", "thermal_throttled": "false",
                    "run_status": "completed", "measurement_status": "verified_physical_run",
                },
                {
                    "device_model": "Fixture_A", "gpu_family": "Adreno", "gpu_model": "Adreno 730",
                    "soc": "SD8G2", "android_version": "14", "minecraft_version": "1.21.120",
                    "pack_version": "1.1.0", "profile_id": "high", "dimension": "overworld",
                    "run_order_group": "forward", "iteration": "1", "ambient_temp_c": "24.0",
                    "temp_start_c": "31.0", "temp_end_c": "44.0", "battery_drain_pct": "6.0",
                    "brightness_pct": "50", "power_mode": "normal", "avg_fps": "34.0",
                    "frame_time_p50_ms": "29.0", "frame_time_p95_ms": "38.5", "frame_time_p99_ms": "45.0",
                    "gpu_time_ms": "26.0", "thermal_throttled": "true",
                    "run_status": "completed", "measurement_status": "verified_physical_run",
                },
                {
                    "device_model": "Fixture_A", "gpu_family": "Adreno", "gpu_model": "Adreno 730",
                    "soc": "SD8G2", "android_version": "14", "minecraft_version": "1.21.120",
                    "pack_version": "1.1.0", "profile_id": "balanced", "dimension": "overworld",
                    "run_order_group": "reversed", "iteration": "2", "ambient_temp_c": "24.0",
                    "temp_start_c": "31.0", "temp_end_c": "36.5", "battery_drain_pct": "3.1",
                    "brightness_pct": "50", "power_mode": "normal", "avg_fps": "54.2",
                    "frame_time_p50_ms": "18.4", "frame_time_p95_ms": "24.8", "frame_time_p99_ms": "29.0",
                    "gpu_time_ms": "14.5", "thermal_throttled": "false",
                    "run_status": "completed", "measurement_status": "verified_physical_run",
                },
                {
                    "device_model": "Fixture_A", "gpu_family": "Adreno", "gpu_model": "Adreno 730",
                    "soc": "SD8G2", "android_version": "14", "minecraft_version": "1.21.120",
                    "pack_version": "1.1.0", "profile_id": "high", "dimension": "overworld",
                    "run_order_group": "reversed", "iteration": "2", "ambient_temp_c": "24.0",
                    "temp_start_c": "31.0", "temp_end_c": "43.8", "battery_drain_pct": "5.9",
                    "brightness_pct": "50", "power_mode": "normal", "avg_fps": "35.0",
                    "frame_time_p50_ms": "28.5", "frame_time_p95_ms": "37.9", "frame_time_p99_ms": "44.0",
                    "gpu_time_ms": "25.4", "thermal_throttled": "true",
                    "run_status": "completed", "measurement_status": "verified_physical_run",
                },
                # Mali: intentional ranking reversal between forward and reversed orders
                {
                    "device_model": "Fixture_M", "gpu_family": "Mali", "gpu_model": "Mali-G615",
                    "soc": "D8300", "android_version": "14", "minecraft_version": "1.21.120",
                    "pack_version": "1.1.0", "profile_id": "low", "dimension": "nether",
                    "run_order_group": "forward", "iteration": "1", "ambient_temp_c": "24.0",
                    "temp_start_c": "32.0", "temp_end_c": "36.0", "battery_drain_pct": "2.5",
                    "brightness_pct": "50", "power_mode": "normal", "avg_fps": "48.0",
                    "frame_time_p50_ms": "20.0", "frame_time_p95_ms": "25.0", "frame_time_p99_ms": "29.0",
                    "gpu_time_ms": "16.0", "thermal_throttled": "false",
                    "run_status": "completed", "measurement_status": "verified_physical_run",
                },
                {
                    "device_model": "Fixture_M", "gpu_family": "Mali", "gpu_model": "Mali-G615",
                    "soc": "D8300", "android_version": "14", "minecraft_version": "1.21.120",
                    "pack_version": "1.1.0", "profile_id": "balanced", "dimension": "nether",
                    "run_order_group": "forward", "iteration": "1", "ambient_temp_c": "24.0",
                    "temp_start_c": "32.0", "temp_end_c": "37.0", "battery_drain_pct": "3.0",
                    "brightness_pct": "50", "power_mode": "normal", "avg_fps": "42.0",
                    "frame_time_p50_ms": "23.0", "frame_time_p95_ms": "30.0", "frame_time_p99_ms": "34.0",
                    "gpu_time_ms": "19.0", "thermal_throttled": "false",
                    "run_status": "completed", "measurement_status": "verified_physical_run",
                },
                {
                    "device_model": "Fixture_M", "gpu_family": "Mali", "gpu_model": "Mali-G615",
                    "soc": "D8300", "android_version": "14", "minecraft_version": "1.21.120",
                    "pack_version": "1.1.0", "profile_id": "low", "dimension": "nether",
                    "run_order_group": "reversed", "iteration": "2", "ambient_temp_c": "24.0",
                    "temp_start_c": "32.0", "temp_end_c": "36.5", "battery_drain_pct": "2.6",
                    "brightness_pct": "50", "power_mode": "normal", "avg_fps": "39.0",
                    "frame_time_p50_ms": "25.0", "frame_time_p95_ms": "31.5", "frame_time_p99_ms": "36.0",
                    "gpu_time_ms": "20.5", "thermal_throttled": "false",
                    "run_status": "completed", "measurement_status": "verified_physical_run",
                },
                {
                    "device_model": "Fixture_M", "gpu_family": "Mali", "gpu_model": "Mali-G615",
                    "soc": "D8300", "android_version": "14", "minecraft_version": "1.21.120",
                    "pack_version": "1.1.0", "profile_id": "balanced", "dimension": "nether",
                    "run_order_group": "reversed", "iteration": "2", "ambient_temp_c": "24.0",
                    "temp_start_c": "32.0", "temp_end_c": "36.8", "battery_drain_pct": "2.9",
                    "brightness_pct": "50", "power_mode": "normal", "avg_fps": "44.0",
                    "frame_time_p50_ms": "22.0", "frame_time_p95_ms": "27.0", "frame_time_p99_ms": "31.0",
                    "gpu_time_ms": "18.0", "thermal_throttled": "false",
                    "run_status": "completed", "measurement_status": "verified_physical_run",
                },
            ]
            with csv_path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=cols)
                writer.writeheader()
                writer.writerows(rows)

            res = analyze_and_calibrate(logs_dir=logs_dir)
            adreno = res["gpu_families"]["Adreno"]
            self.assertEqual(adreno["evidence_status"], "verified_controlled_calibration")
            self.assertFalse(adreno["ranking_reversal_detected"])
            self.assertEqual(adreno["recommended_default_profile"], "balanced")
            self.assertEqual(adreno["recommended_max_memory_tier"], 3)
            self.assertLess(adreno["recommended_fog_density_multiplier"], 1.0)

            mali = res["gpu_families"]["Mali"]
            self.assertTrue(mali["ranking_reversal_detected"])
            self.assertEqual(mali["evidence_status"], "provisional_ranking_reversal_detected")


if __name__ == "__main__":
    unittest.main()
