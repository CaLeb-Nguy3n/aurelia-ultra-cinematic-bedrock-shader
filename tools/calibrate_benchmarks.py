#!/usr/bin/env python3
"""Ingest physical Android GPU benchmark logs and calibrate memory_tier & fog density budgets.

Follows reproducible Android benchmark comparison discipline:
- Distinguishes verified physical runs from unmeasured templates.
- Accounts for completed, failed, and excluded runs without discarding slow outliers.
- Requires balanced/reversed run-order coverage and checks for ranking reversals.
- Computes unrounded summaries before display rounding and names aggregations explicitly.
- Keeps recommendations explicitly provisional whenever physical evidence is incomplete or reversed.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

from common import (
    ALLOWED_PROFILE_IDS,
    DIST_DIR,
    REPO_ROOT,
    clamp_float,
    load_pack_meta,
    load_quality_profiles,
    read_json,
    write_json_deterministic,
)

BENCHMARKS_DIR = REPO_ROOT / "benchmarks"
REQUIRED_CSV_COLUMNS = {
    "device_model",
    "gpu_family",
    "gpu_model",
    "soc",
    "android_version",
    "minecraft_version",
    "pack_version",
    "profile_id",
    "dimension",
    "run_order_group",
    "iteration",
    "ambient_temp_c",
    "temp_start_c",
    "temp_end_c",
    "battery_drain_pct",
    "brightness_pct",
    "power_mode",
    "avg_fps",
    "frame_time_p50_ms",
    "frame_time_p95_ms",
    "frame_time_p99_ms",
    "gpu_time_ms",
    "thermal_throttled",
    "run_status",
    "measurement_status",
}
KNOWN_GPU_FAMILIES = ("Adreno", "Mali", "Immortalis", "Xclipse")


def _parse_float(value: str) -> float | None:
    text = (value or "").strip()
    if not text:
        return None
    return float(text)


def _parse_bool(value: str) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "y"}


def load_benchmark_rows(logs_dir: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Load all CSV capture logs from logs_dir; return (rows, schema_errors)."""
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    if not logs_dir.is_dir():
        return rows, [f"Logs directory does not exist: {logs_dir}"]

    for csv_path in sorted(logs_dir.glob("*.csv")):
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            header = set(reader.fieldnames or [])
            missing = REQUIRED_CSV_COLUMNS - header
            if missing:
                errors.append(f"{csv_path.name} missing required columns: {sorted(missing)}")
                continue
            for row_idx, raw in enumerate(reader, start=2):
                profile_id = (raw.get("profile_id") or "").strip()
                if profile_id and profile_id not in ALLOWED_PROFILE_IDS:
                    errors.append(f"{csv_path.name}:{row_idx} unknown profile_id '{profile_id}'")
                    continue
                gpu_family = (raw.get("gpu_family") or "").strip()
                if gpu_family and gpu_family not in KNOWN_GPU_FAMILIES:
                    errors.append(f"{csv_path.name}:{row_idx} unknown gpu_family '{gpu_family}'")
                    continue
                raw["_source_file"] = csv_path.name
                rows.append(raw)
    return rows, errors


def analyze_and_calibrate(
    logs_dir: Path = BENCHMARKS_DIR / "device_logs",
    baselines_path: Path = BENCHMARKS_DIR / "gpu_baselines.json",
) -> dict[str, Any]:
    """Analyze verified physical runs and compute memory_tier & fog_density calibration proposals."""
    meta = load_pack_meta()
    default_id, profiles = load_quality_profiles()
    profile_map = {p["id"]: p for p in profiles}
    baselines = read_json(baselines_path)
    budgets = baselines["target_frame_budgets"]

    rows, schema_errors = load_benchmark_rows(logs_dir)
    template_count = sum(1 for r in rows if r["measurement_status"] == "template_awaiting_device_capture")
    verified_rows = [r for r in rows if r["measurement_status"] == "verified_physical_run"]

    completed_rows = [r for r in verified_rows if r["run_status"] == "completed"]
    failed_rows = [r for r in verified_rows if r["run_status"] == "failed"]
    excluded_rows = [r for r in verified_rows if r["run_status"] == "excluded"]

    family_results: dict[str, Any] = {}
    for family in KNOWN_GPU_FAMILIES:
        fam_rows = [r for r in completed_rows if r["gpu_family"] == family]
        if not fam_rows:
            base_entry = next(b for b in baselines["gpu_families"] if b["family"] == family)
            family_results[family] = {
                "evidence_status": "provisional_no_physical_logs",
                "completed_runs": 0,
                "failed_runs": sum(1 for r in failed_rows if r["gpu_family"] == family),
                "excluded_runs": sum(1 for r in excluded_rows if r["gpu_family"] == family),
                "run_order_coverage": [],
                "ranking_reversal_detected": False,
                "recommended_default_profile": base_entry["provisional_default_profile"],
                "recommended_max_memory_tier": base_entry["provisional_memory_tier_range"][1],
                "recommended_fog_density_multiplier": base_entry["provisional_fog_density_multiplier"],
                "decision_note": (
                    "No verified physical device runs recorded yet. Keeping provisional analytical baseline "
                    "until forward and reversed run-order captures are added."
                ),
            }
            continue

        by_profile: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_order_profile: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for r in fam_rows:
            pid = r["profile_id"]
            by_profile[pid].append(r)
            p95 = _parse_float(r["frame_time_p95_ms"])
            if p95 is not None:
                by_order_profile[r["run_order_group"]][pid].append(p95)

        run_orders = sorted({r["run_order_group"] for r in fam_rows})
        has_balanced_order = {"forward", "reversed"}.issubset(set(run_orders))

        # Detect ranking reversals between forward and reversed run orders on common profiles
        reversal_detected = False
        if has_balanced_order:
            common_profiles = sorted(
                set(by_order_profile["forward"].keys()) & set(by_order_profile["reversed"].keys())
            )
            if len(common_profiles) >= 2:
                fwd_rank = sorted(
                    common_profiles,
                    key=lambda p: sum(by_order_profile["forward"][p]) / len(by_order_profile["forward"][p]),
                )
                rev_rank = sorted(
                    common_profiles,
                    key=lambda p: sum(by_order_profile["reversed"][p]) / len(by_order_profile["reversed"][p]),
                )
                if fwd_rank != rev_rank:
                    reversal_detected = True

        # Unrounded per-profile statistics (mean of per-run P95/P99/FPS/thermal delta)
        profile_stats: dict[str, Any] = {}
        passing_profiles: list[tuple[int, str]] = []
        worst_thermal_delta = 0.0
        any_throttled = False

        for pid, p_rows in sorted(by_profile.items(), key=lambda kv: profile_map[kv[0]]["memory_tier"]):
            fps_vals = [v for v in (_parse_float(r["avg_fps"]) for r in p_rows) if v is not None]
            p95_vals = [v for v in (_parse_float(r["frame_time_p95_ms"]) for r in p_rows) if v is not None]
            p99_vals = [v for v in (_parse_float(r["frame_time_p99_ms"]) for r in p_rows) if v is not None]
            gpu_vals = [v for v in (_parse_float(r["gpu_time_ms"]) for r in p_rows) if v is not None]
            temp_deltas = []
            temp_ends = []
            throttled_runs = 0
            for r in p_rows:
                t0 = _parse_float(r["temp_start_c"])
                t1 = _parse_float(r["temp_end_c"])
                if t0 is not None and t1 is not None:
                    temp_deltas.append(t1 - t0)
                if t1 is not None:
                    temp_ends.append(t1)
                if _parse_bool(r["thermal_throttled"]):
                    throttled_runs += 1

            mean_fps = sum(fps_vals) / len(fps_vals) if fps_vals else 0.0
            mean_p95 = sum(p95_vals) / len(p95_vals) if p95_vals else 999.0
            mean_p99 = sum(p99_vals) / len(p99_vals) if p99_vals else 999.0
            mean_gpu = sum(gpu_vals) / len(gpu_vals) if gpu_vals else None
            mean_tdelta = sum(temp_deltas) / len(temp_deltas) if temp_deltas else 0.0
            max_tend = max(temp_ends) if temp_ends else 0.0

            worst_thermal_delta = max(worst_thermal_delta, mean_tdelta)
            if throttled_runs > 0:
                any_throttled = True

            meets_budget = (
                mean_p95 <= budgets["sustained_30fps_p95_ms"]
                and throttled_runs == 0
                and max_tend <= budgets["thermal_ceiling_c"]
            )
            if meets_budget:
                passing_profiles.append((profile_map[pid]["memory_tier"], pid))

            profile_stats[pid] = {
                "runs": len(p_rows),
                "aggregation_method": "arithmetic_mean_of_per_run_observations",
                "mean_avg_fps": round(mean_fps, 2),
                "mean_of_per_run_p95_ms": round(mean_p95, 2),
                "mean_of_per_run_p99_ms": round(mean_p99, 2),
                "mean_gpu_time_ms": round(mean_gpu, 2) if mean_gpu is not None else None,
                "mean_thermal_delta_c": round(mean_tdelta, 2),
                "max_temp_end_c": round(max_tend, 2),
                "throttled_runs": throttled_runs,
                "meets_sustained_budget": meets_budget,
            }

        # Determine calibrated max memory_tier and fog density adjustment
        if passing_profiles:
            best_tier, best_pid = max(passing_profiles, key=lambda x: x[0])
        else:
            best_tier, best_pid = 0, "potato"

        fog_mult = 1.0
        if any_throttled or worst_thermal_delta >= budgets["thermal_delta_warn_c"]:
            fog_mult = clamp_float(fog_mult - 0.15, 0.65, 1.0)
        if not passing_profiles:
            fog_mult = clamp_float(fog_mult - 0.15, 0.60, 1.0)

        if has_balanced_order and not reversal_detected:
            ev_status = "verified_controlled_calibration"
            note = "Balanced forward/reversed run orders agree with zero ranking reversals."
        elif reversal_detected:
            ev_status = "provisional_ranking_reversal_detected"
            note = (
                "Ranking reversal detected between forward and reversed run orders; keep default "
                "provisional and repeat with thermal cool-down + overlapping trace inspection."
            )
        else:
            ev_status = "provisional_incomplete_run_order"
            note = (
                f"Only run order(s) {run_orders} observed; add reversed run-order repetitions "
                "before locking a firm default."
            )

        family_results[family] = {
            "evidence_status": ev_status,
            "completed_runs": len(fam_rows),
            "failed_runs": sum(1 for r in failed_rows if r["gpu_family"] == family),
            "excluded_runs": sum(1 for r in excluded_rows if r["gpu_family"] == family),
            "run_order_coverage": run_orders,
            "ranking_reversal_detected": reversal_detected,
            "recommended_default_profile": best_pid,
            "recommended_max_memory_tier": best_tier,
            "recommended_fog_density_multiplier": fog_mult,
            "profile_summaries": profile_stats,
            "decision_note": note,
        }

    overall_verified = len(completed_rows) > 0 and all(
        v["evidence_status"] == "verified_controlled_calibration" for v in family_results.values()
    )

    return {
        "project_name": meta["project_name"],
        "version": meta["version_string"],
        "default_profile": default_id,
        "overall_status": "verified_all_gpu_families" if overall_verified else "provisional_awaiting_physical_captures",
        "schema_errors": schema_errors,
        "template_rows_ignored": template_count,
        "verified_completed_runs": len(completed_rows),
        "verified_failed_runs": len(failed_rows),
        "verified_excluded_runs": len(excluded_rows),
        "target_budgets": budgets,
        "gpu_families": family_results,
    }


def write_calibration_reports(
    logs_dir: Path = BENCHMARKS_DIR / "device_logs",
    output_dir: Path = DIST_DIR / "reports",
) -> tuple[Path, Path, dict[str, Any]]:
    """Run calibration and emit JSON + Markdown reports."""
    output_dir.mkdir(parents=True, exist_ok=True)
    result = analyze_and_calibrate(logs_dir=logs_dir)
    json_path = output_dir / "calibration_report.json"
    write_json_deterministic(json_path, result)

    lines = [
        f"# Android GPU Calibration Report — {result['project_name']} v{result['version']}",
        "",
        f"- **Overall Status:** `{result['overall_status']}`",
        f"- **Verified Completed Physical Runs:** `{result['verified_completed_runs']}` "
        f"(Failed: `{result['verified_failed_runs']}`, Excluded: `{result['verified_excluded_runs']}`, "
        f"Unmeasured Template Rows Ignored: `{result['template_rows_ignored']}`)",
        "",
        "| GPU Family | Status | Completed Runs | Run Orders | Reversal | Suggested Profile | Max `memory_tier` | Fog Density Mult |",
        "| --- | --- | ---: | --- | --- | --- | ---: | ---: |",
    ]
    for fam, info in result["gpu_families"].items():
        orders = ", ".join(info["run_order_coverage"]) or "none"
        lines.append(
            f"| {fam} | `{info['evidence_status']}` | {info['completed_runs']} | {orders} | "
            f"{'Yes' if info['ranking_reversal_detected'] else 'No'} | `{info['recommended_default_profile']}` | "
            f"{info['recommended_max_memory_tier']} | {info['recommended_fog_density_multiplier']} |"
        )
    lines.append("")
    lines.append("## Decision Notes")
    lines.append("")
    for fam, info in result["gpu_families"].items():
        lines.append(f"- **{fam}:** {info['decision_note']}")

    md_path = output_dir / "calibration_report.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path, result


def main() -> int:
    parser = argparse.ArgumentParser(description="Calibrate Android memory_tier and fog density from device logs")
    parser.add_argument("--logs-dir", type=Path, default=BENCHMARKS_DIR / "device_logs")
    parser.add_argument("--output-dir", type=Path, default=DIST_DIR / "reports")
    args = parser.parse_args()
    j_path, m_path, res = write_calibration_reports(logs_dir=args.logs_dir, output_dir=args.output_dir)
    print(f"Generated calibration reports: {j_path}, {m_path} (status={res['overall_status']})")
    if res["schema_errors"]:
        for err in res["schema_errors"]:
            print(f"SCHEMA ERROR: {err}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
