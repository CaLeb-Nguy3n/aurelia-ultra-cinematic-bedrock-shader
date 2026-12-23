"""Tests for Bedrock resource pack directory layout, dimension profiles, and cross-references."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from build_pack import build_combined_pack
from common import ALLOWED_PROFILE_IDS, read_json
from validate_pack import ValidationCollector, validate_pack_directory


class TestPackLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pack_dir = Path(cls._tmp.name) / "pack"
        build_combined_pack(cls.pack_dir)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_pack_passes_strict_validation(self) -> None:
        collector = ValidationCollector()
        seen_uuids: set[str] = set()
        validate_pack_directory(self.pack_dir, collector, seen_uuids=seen_uuids, expect_subpacks=True)
        self.assertEqual(collector.errors, [])
        self.assertEqual(len(seen_uuids), 2)

    def test_all_three_dimensions_present_and_distinct(self) -> None:
        for dim in ("overworld", "nether", "end"):
            self.assertTrue((self.pack_dir / "lighting" / f"{dim}_lighting.json").is_file())
            self.assertTrue((self.pack_dir / "atmospherics" / f"{dim}_atmosphere.json").is_file())
            self.assertTrue((self.pack_dir / "color_grading" / f"{dim}_color_grading.json").is_file())

        # Verify all 5 Nether biomes and The End exist
        expected_biomes = [
            "plains",
            "desert",
            "snowy_plains",
            "jungle",
            "swampland",
            "ocean",
            "jagged_peaks",
            "nether_wastes",
            "crimson_forest",
            "warped_forest",
            "basalt_deltas",
            "soulsand_valley",
            "the_end",
        ]
        for stem in expected_biomes:
            self.assertTrue((self.pack_dir / "biomes" / f"{stem}.client_biome.json").is_file())
            self.assertTrue((self.pack_dir / "fogs" / f"{stem}_fog.json").is_file())

    def test_nether_disables_unnecessary_water_calculations(self) -> None:
        nether_water = read_json(self.pack_dir / "water" / "nether_minimal.json")
        ws = nether_water["minecraft:water_settings"]
        self.assertFalse(ws["waves"]["enabled"])
        self.assertFalse(ws["caustics"]["enabled"])

    def test_soul_fire_is_visually_distinct_from_lava(self) -> None:
        lights = read_json(self.pack_dir / "local_lighting" / "local_lighting.json")[
            "minecraft:local_light_settings"
        ]
        lava_rgb = lights["minecraft:lava"]["light_color"]
        soul_rgb = lights["minecraft:soul_fire"]["light_color"]
        self.assertGreater(lava_rgb[0], lava_rgb[2])  # Lava is warm orange-red
        self.assertGreater(soul_rgb[2], soul_rgb[0])  # Soul fire is cool blue-cyan

    def test_all_subpacks_exist_and_scale_quality(self) -> None:
        for pid in ALLOWED_PROFILE_IDS:
            sp = self.pack_dir / "subpacks" / pid
            self.assertTrue(sp.is_dir(), f"Missing subpack {pid}")
            self.assertTrue((sp / "shadows" / "global.json").is_file())

        potato_water = read_json(
            self.pack_dir / "subpacks" / "potato" / "water" / "overworld_ocean.json"
        )["minecraft:water_settings"]
        cinematic_water = read_json(
            self.pack_dir / "subpacks" / "cinematic" / "water" / "overworld_ocean.json"
        )["minecraft:water_settings"]
        self.assertFalse(potato_water["waves"]["enabled"])
        self.assertFalse(potato_water["caustics"]["enabled"])
        self.assertTrue(cinematic_water["waves"]["enabled"])
        self.assertTrue(cinematic_water["caustics"]["enabled"])
        self.assertGreater(cinematic_water["waves"]["octaves"], potato_water["waves"]["octaves"])

    def test_no_raw_glsl_leaked_into_pack(self) -> None:
        leaked = list(self.pack_dir.rglob("*.glsl")) + list(self.pack_dir.rglob("*.material.bin"))
        self.assertEqual(leaked, [])


if __name__ == "__main__":
    unittest.main()
