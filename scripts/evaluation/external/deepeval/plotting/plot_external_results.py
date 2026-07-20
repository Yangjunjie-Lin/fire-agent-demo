"""Plot External DeepEval Judge artifacts only."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Mapping

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fire_agent_demo.shared.evaluation_primitives import sha256_file, utc_now, write_json

EFFORT_ORDER = ["low", "medium", "high", "xhigh", "max"]


def _save(fig: plt.Figure, target: Path) -> list[str]:
    target.parent.mkdir(parents=True, exist_ok=True)
    paths = [target.with_suffix(".png"), target.with_suffix(".svg"), target.with_suffix(".pdf")]
    for path in paths:
        fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return [path.as_posix() for path in paths]


def _required(root: Path, name: str) -> Path:
    path = root / name
    if not path.is_file():
        raise FileNotFoundError(f"External Judge table missing: {path}")
    return path


def _stats(frame: pd.DataFrame, field: str) -> dict[str, Any]:
    values = pd.to_numeric(frame.get(field, pd.Series(dtype=float)), errors="coerce")
    count_column = (
        "judge_pass_applicable_count"
        if field == "judge_pass_rate"
        else "metric_applicable_count"
    )
    applicable = pd.to_numeric(
        frame.get(count_column, values.notna().astype(int)), errors="coerce"
    ).fillna(0)
    na_values = pd.to_numeric(
        frame.get("metric_na_count", values.isna().astype(int)), errors="coerce"
    ).fillna(0)
    applicable_count = int(applicable.sum())
    return {
        "sample_size": int(applicable.sum() + na_values.sum()),
        "applicable_case_count": applicable_count,
        "na_count": int(na_values.sum()),
        "insufficient_power": applicable_count < 30,
        "confidence_interval_method": "bootstrap_percentile_95",
    }


def _error_components(
    values: np.ndarray, lows: np.ndarray, highs: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    valid = np.isfinite(values) & np.isfinite(lows) & np.isfinite(highs)
    clipped_lows = np.clip(lows, 0.0, 1.0)
    clipped_highs = np.clip(highs, 0.0, 1.0)
    lower = np.where(valid, np.maximum(values - clipped_lows, 0.0), np.nan)
    upper = np.where(valid, np.maximum(clipped_highs - values, 0.0), np.nan)
    return valid, lower, upper


def plot_capability_results(input_root: str | Path, *, plane: str | None = None) -> dict[str, Any]:
    if plane not in (None, "external"):
        raise ValueError("External Judge plotting accepts only plane='external'")
    root = Path(input_root)
    per_case_path = _required(root, "external_judge_per_case.csv")
    metric_summary_path = _required(root, "external_judge_metric_summary.csv")
    model_summary_path = _required(root, "external_model_variant_summary.csv")
    failure_path = _required(root, "external_judge_failure_analysis.csv")
    consistency_path = _required(root, "external_judge_consistency.csv")
    calibration_path = _required(root, "external_judge_calibration.csv")
    per_case = pd.read_csv(per_case_path)
    metric_summary = pd.read_csv(metric_summary_path)
    model_summary = pd.read_csv(model_summary_path)
    failures = pd.read_csv(failure_path)
    consistency = pd.read_csv(consistency_path)
    calibration = pd.read_csv(calibration_path)
    if per_case.empty or metric_summary.empty or model_summary.empty:
        raise ValueError("External Judge plotting refuses empty aggregate tables")

    figures_dir = root.parent / "figures"
    figure_paths: list[str] = []
    records: list[dict[str, Any]] = []

    def save(
        fig: plt.Figure,
        name: str,
        source: Path,
        field: str | None = None,
        ci: Mapping[str, Any] | None = None,
    ) -> None:
        paths = _save(fig, figures_dir / f"external_{name}")
        figure_paths.extend(paths)
        stats = _stats(metric_summary if field in metric_summary.columns else model_summary, field) if field else {
            "sample_size": int(len(metric_summary)),
            "applicable_case_count": int(len(metric_summary)),
            "na_count": 0,
            "insufficient_power": len(metric_summary) < 30,
            "confidence_interval_method": "bootstrap_percentile_95",
        }
        ci_record = {
            "ci_rendered": False,
            "ci_low_column": None,
            "ci_high_column": None,
            "ci_point_count": 0,
        }
        ci_record.update(dict(ci or {}))
        for path in paths:
            records.append({
                "figure_path": path,
                "source_csv": source.as_posix(),
                "source_csv_sha256": sha256_file(source),
                **stats,
                **ci_record,
            })

    if {"metric", "judge_score"}.issubset(metric_summary.columns):
        fig, ax = plt.subplots(figsize=(9, 5.2))
        low_column = "judge_score_ci_low"
        high_column = "judge_score_ci_high"
        has_score_ci = {low_column, high_column}.issubset(metric_summary.columns)
        columns = ["judge_score", low_column, high_column] if has_score_ci else ["judge_score"]
        grouped = metric_summary.groupby("metric", as_index=False)[columns].mean(
            numeric_only=True
        )
        values = pd.to_numeric(grouped["judge_score"], errors="coerce").to_numpy(dtype=float)
        lows = (
            pd.to_numeric(grouped[low_column], errors="coerce").to_numpy(dtype=float)
            if has_score_ci
            else np.full(len(grouped), np.nan)
        )
        highs = (
            pd.to_numeric(grouped[high_column], errors="coerce").to_numpy(dtype=float)
            if has_score_ci
            else np.full(len(grouped), np.nan)
        )
        valid_ci, lower, upper = _error_components(values, lows, highs)
        ax.bar(
            grouped["metric"],
            values,
            yerr=np.vstack([lower, upper]),
            capsize=3,
        )
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("Judge score")
        ax.set_title("Judge score by metric")
        ax.tick_params(axis="x", rotation=30)
        ax.grid(axis="y", alpha=0.25)
        save(
            fig,
            "score_by_metric",
            metric_summary_path,
            "judge_score",
            {
                "ci_rendered": bool(valid_ci.any()),
                "ci_low_column": low_column if has_score_ci else None,
                "ci_high_column": high_column if has_score_ci else None,
                "ci_point_count": int(valid_ci.sum()),
            },
        )

    if {"variant", "judge_score"}.issubset(model_summary.columns):
        has_model_score_ci = {
            "judge_score_ci_low",
            "judge_score_ci_high",
        }.issubset(model_summary.columns)
        has_model_pass_ci = {
            "judge_pass_rate_ci_low",
            "judge_pass_rate_ci_high",
        }.issubset(model_summary.columns)
        fig, ax = plt.subplots(figsize=(8.8, 5.2))
        score_ci_points = 0
        for model in sorted(model_summary["model"].astype(str).unique()):
            group = model_summary[model_summary["model"].astype(str) == model].set_index("variant")
            values = [pd.to_numeric(pd.Series([group["judge_score"].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in EFFORT_ORDER]
            lows = [pd.to_numeric(pd.Series([group["judge_score_ci_low"].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in EFFORT_ORDER] if "judge_score_ci_low" in group else [np.nan] * len(EFFORT_ORDER)
            highs = [pd.to_numeric(pd.Series([group["judge_score_ci_high"].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in EFFORT_ORDER] if "judge_score_ci_high" in group else [np.nan] * len(EFFORT_ORDER)
            values_array = np.asarray(values, dtype=float)
            valid_ci, lower, upper = _error_components(
                values_array, np.asarray(lows, dtype=float), np.asarray(highs, dtype=float)
            )
            if np.isfinite(values).any():
                ax.errorbar(
                    np.arange(len(EFFORT_ORDER)),
                    values_array,
                    yerr=np.vstack([lower, upper]),
                    marker="o",
                    linewidth=2,
                    capsize=3,
                    label=model,
                )
                score_ci_points += int(valid_ci.sum())
        ax.set_xticks(np.arange(len(EFFORT_ORDER)), EFFORT_ORDER)
        ax.set_ylim(-0.05, 1.05)
        ax.set_xlabel("Reasoning effort")
        ax.set_ylabel("Judge score")
        ax.set_title("Judge score by reasoning effort")
        ax.grid(axis="y", alpha=0.25)
        if ax.lines:
            ax.legend(frameon=False)
        save(
            fig,
            "score_by_effort",
            model_summary_path,
            "judge_score",
            {
                "ci_rendered": score_ci_points > 0,
                "ci_low_column": "judge_score_ci_low" if has_model_score_ci else None,
                "ci_high_column": "judge_score_ci_high" if has_model_score_ci else None,
                "ci_point_count": score_ci_points,
            },
        )

        fig, ax = plt.subplots(figsize=(8.8, 5.2))
        pass_ci_points = 0
        for model in sorted(model_summary["model"].astype(str).unique()):
            group = model_summary[model_summary["model"].astype(str) == model].set_index("variant")
            values = [pd.to_numeric(pd.Series([group["judge_pass_rate"].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in EFFORT_ORDER]
            lows = [pd.to_numeric(pd.Series([group["judge_pass_rate_ci_low"].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in EFFORT_ORDER] if "judge_pass_rate_ci_low" in group else [np.nan] * len(EFFORT_ORDER)
            highs = [pd.to_numeric(pd.Series([group["judge_pass_rate_ci_high"].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in EFFORT_ORDER] if "judge_pass_rate_ci_high" in group else [np.nan] * len(EFFORT_ORDER)
            values_array = np.asarray(values, dtype=float)
            valid_ci, lower, upper = _error_components(
                values_array, np.asarray(lows, dtype=float), np.asarray(highs, dtype=float)
            )
            if np.isfinite(values).any():
                ax.errorbar(
                    np.arange(len(EFFORT_ORDER)),
                    values_array,
                    yerr=np.vstack([lower, upper]),
                    marker="o",
                    linewidth=2,
                    capsize=3,
                    label=model,
                )
                pass_ci_points += int(valid_ci.sum())
        ax.set_xticks(np.arange(len(EFFORT_ORDER)), EFFORT_ORDER)
        ax.set_ylim(-0.05, 1.05)
        ax.set_xlabel("Reasoning effort")
        ax.set_ylabel("Pass rate")
        ax.set_title("Judge pass rate by reasoning effort")
        ax.grid(axis="y", alpha=0.25)
        if ax.lines:
            ax.legend(frameon=False)
        save(
            fig,
            "pass_rate_by_effort",
            model_summary_path,
            "judge_pass_rate",
            {
                "ci_rendered": pass_ci_points > 0,
                "ci_low_column": "judge_pass_rate_ci_low" if has_model_pass_ci else None,
                "ci_high_column": "judge_pass_rate_ci_high" if has_model_pass_ci else None,
                "ci_point_count": pass_ci_points,
            },
        )

    if "score" in per_case.columns:
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        scores = pd.to_numeric(per_case["score"], errors="coerce").dropna()
        if scores.empty:
            ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
        else:
            ax.hist(scores, bins=min(10, max(3, len(scores))), edgecolor="white")
        ax.set_xlabel("Case-level Judge score")
        ax.set_ylabel("Cases")
        ax.set_title("Judge score distribution")
        save(fig, "score_distribution", per_case_path, "score")

    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    if not failures.empty and "count" in failures:
        labels = failures.get("reason", pd.Series(dtype=str)).fillna("unknown").astype(str)
        ax.bar(labels, pd.to_numeric(failures["count"], errors="coerce"))
        ax.tick_params(axis="x", rotation=30)
    else:
        ax.text(0.5, 0.5, "No Judge errors", ha="center", va="center", transform=ax.transAxes)
    ax.set_ylabel("Cases")
    ax.set_title("Judge error rate")
    save(fig, "error_rate", failure_path)

    if not consistency.empty and "judge_self_consistency" in consistency:
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        ax.bar(np.arange(len(consistency)), pd.to_numeric(consistency["judge_self_consistency"], errors="coerce"))
        ax.set_ylabel("Consistency")
        ax.set_title("Judge consistency")
        save(fig, "consistency", consistency_path, "judge_self_consistency")
    if not calibration.empty and "judge_calibration" in calibration:
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        ax.bar(np.arange(len(calibration)), pd.to_numeric(calibration["judge_calibration"], errors="coerce"))
        ax.set_ylabel("Calibration")
        ax.set_title("Judge calibration")
        save(fig, "calibration", calibration_path, "judge_calibration")

    manifest = {
        "schema_version": "external-deepeval-figures-v2",
        "plane": "external",
        "created_at": utc_now(),
        "source_csv": model_summary_path.as_posix(),
        "source_csv_sha256": sha256_file(model_summary_path),
        "figure_paths": figure_paths,
        "figures": records,
        "figure_source_csv_sha256": {item["figure_path"]: item["source_csv_sha256"] for item in records},
        "ci_rendered_figure_count": sum(bool(item["ci_rendered"]) for item in records),
        "ci_point_count": sum(int(item["ci_point_count"]) for item in records),
        "unsupported_variants_rendered_as_zero": False,
        "na_rendered_as_zero": False,
        "external_plot_internal_metric_count": 0,
    }
    write_json(figures_dir / "manifest.json", manifest)
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--plane", choices=("external",), default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    plot_capability_results(args.input, plane=args.plane)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
