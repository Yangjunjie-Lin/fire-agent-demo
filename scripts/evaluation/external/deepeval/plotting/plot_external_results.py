"""Plot research-facing External Judge artifacts without conflating missing states."""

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
    paths = [target.with_suffix(suffix) for suffix in (".png", ".svg", ".pdf")]
    for path in paths:
        fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return [path.as_posix() for path in paths]


def _required(root: Path, name: str) -> Path:
    path = root / name
    if not path.is_file():
        raise FileNotFoundError(f"External Judge table missing: {path}")
    return path


def _optional(root: Path, name: str) -> Path | None:
    path = root / name
    return path if path.is_file() else None


def _stats(frame: pd.DataFrame, field: str) -> dict[str, Any]:
    values = pd.to_numeric(frame.get(field, pd.Series(dtype=float)), errors="coerce")
    count_column = "judge_pass_applicable_count" if field == "judge_pass_rate" else "metric_applicable_count"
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
        "cluster_unit": "case",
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


def _effort_order(values: pd.Series) -> list[str]:
    observed = list(dict.fromkeys(values.dropna().astype(str)))
    return [item for item in EFFORT_ORDER if item in observed] + sorted(
        set(observed) - set(EFFORT_ORDER)
    )


def _read_case_level(per_case: pd.DataFrame, path: Path | None) -> pd.DataFrame:
    if path is not None:
        return pd.read_csv(path)
    completed = per_case[pd.to_numeric(per_case.get("score"), errors="coerce").notna()]
    if completed.empty:
        return pd.DataFrame(columns=["case_id", "case_macro_judge_score"])
    return (
        completed.groupby(["model", "variant", "case_id"], dropna=False)["score"]
        .mean()
        .reset_index(name="case_macro_judge_score")
    )


def plot_capability_results(
    input_root: str | Path, *, plane: str | None = None
) -> dict[str, Any]:
    if plane not in (None, "external"):
        raise ValueError("External Judge plotting accepts only plane='external'")
    root = Path(input_root)
    per_case_path = _required(root, "external_judge_per_case.csv")
    metric_summary_path = _required(root, "external_judge_metric_summary.csv")
    model_summary_path = _required(root, "external_model_variant_summary.csv")
    failure_path = _required(root, "external_judge_failure_analysis.csv")
    consistency_path = _required(root, "external_judge_consistency.csv")
    calibration_path = _required(root, "external_judge_calibration.csv")
    case_level_path = _optional(root, "external_judge_case_level.csv")
    cross_judge_path = _optional(root, "external_cross_judge_agreement.csv")

    per_case = pd.read_csv(per_case_path)
    metric_summary = pd.read_csv(metric_summary_path)
    model_summary = pd.read_csv(model_summary_path)
    failures = pd.read_csv(failure_path)
    consistency = pd.read_csv(consistency_path)
    calibration = pd.read_csv(calibration_path)
    case_level = _read_case_level(per_case, case_level_path)
    cross_judge = (
        pd.read_csv(cross_judge_path)
        if cross_judge_path is not None
        else pd.DataFrame()
    )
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
        source_frame = metric_summary if field in metric_summary.columns else model_summary
        stats = _stats(source_frame, field) if field else {
            "sample_size": int(len(source_frame)),
            "applicable_case_count": int(len(source_frame)),
            "na_count": 0,
            "insufficient_power": len(source_frame) < 30,
            "confidence_interval_method": "bootstrap_percentile_95",
            "cluster_unit": "case",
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

    # Metric chart: real zero values remain bars; missing states are annotations.
    if {"metric", "judge_score"}.issubset(metric_summary.columns):
        for column in (
            "judge_score_ci_low", "judge_score_ci_high", "metric_na_count",
            "metric_error_count", "metric_applicable_count",
        ):
            if column not in metric_summary:
                metric_summary[column] = 0 if column.endswith("_count") else np.nan
        grouped = metric_summary.groupby("metric", as_index=False).agg({
            "judge_score": "mean",
            "judge_score_ci_low": "mean",
            "judge_score_ci_high": "mean",
            "metric_na_count": "sum",
            "metric_error_count": "sum",
            "metric_applicable_count": "sum",
        })
        grouped["display_metric"] = grouped["metric"].astype(str).str.replace("_", " ").str.title()
        values = pd.to_numeric(grouped["judge_score"], errors="coerce").to_numpy(float)
        lows = pd.to_numeric(grouped["judge_score_ci_low"], errors="coerce").to_numpy(float)
        highs = pd.to_numeric(grouped["judge_score_ci_high"], errors="coerce").to_numpy(float)
        valid_ci, lower, upper = _error_components(values, lows, highs)
        fig, ax = plt.subplots(figsize=(9.4, max(4.8, len(grouped) * 0.52)))
        y = np.arange(len(grouped))
        valid_score = np.isfinite(values)
        ax.barh(y[valid_score], values[valid_score], xerr=np.vstack([lower[valid_score], upper[valid_score]]), capsize=3)
        for index, row in grouped.iterrows():
            if pd.isna(row["judge_score"]):
                label = "ERROR" if int(row["metric_error_count"]) else "N/A"
                ax.text(0.01, index, label, va="center")
            elif int(row["metric_error_count"]):
                ax.text(min(float(row["judge_score"]) + 0.02, 0.92), index, f"errors={int(row['metric_error_count'])}", va="center")
        ax.set_yticks(y, grouped["display_metric"])
        ax.set_xlim(0, 1.05)
        ax.set_xlabel("Judge score")
        ax.set_title("External metric-level Judge scores (95% CI)")
        ax.grid(axis="x", alpha=0.25)
        save(fig, "score_by_metric", metric_summary_path, "judge_score", {
            "ci_rendered": bool(valid_ci.any()),
            "ci_low_column": "judge_score_ci_low",
            "ci_high_column": "judge_score_ci_high",
            "ci_point_count": int(valid_ci.sum()),
        })

    observed_efforts = _effort_order(model_summary["variant"])
    trend_generated = len(observed_efforts) >= 2
    if trend_generated:
        for field, ylabel, name in (
            ("case_macro_judge_score" if "case_macro_judge_score" in model_summary else "judge_score", "Case-level macro score", "score_by_effort"),
            ("case_macro_judge_pass_rate" if "case_macro_judge_pass_rate" in model_summary else "judge_pass_rate", "Case-level macro pass rate", "pass_rate_by_effort"),
        ):
            fig, ax = plt.subplots(figsize=(8.8, 5.2))
            ci_points = 0
            low_column = f"{field}_ci_low" if f"{field}_ci_low" in model_summary else field.replace("case_macro_", "") + "_ci_low"
            high_column = f"{field}_ci_high" if f"{field}_ci_high" in model_summary else field.replace("case_macro_", "") + "_ci_high"
            for model in sorted(model_summary["model"].astype(str).unique()):
                group = model_summary[model_summary["model"].astype(str).eq(model)].set_index("variant")
                values = np.asarray([pd.to_numeric(pd.Series([group[field].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in observed_efforts], float)
                lows = np.asarray([pd.to_numeric(pd.Series([group[low_column].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in observed_efforts], float) if low_column in group else np.full(len(observed_efforts), np.nan)
                highs = np.asarray([pd.to_numeric(pd.Series([group[high_column].get(effort, np.nan)]), errors="coerce").iloc[0] for effort in observed_efforts], float) if high_column in group else np.full(len(observed_efforts), np.nan)
                valid_ci, lower, upper = _error_components(values, lows, highs)
                valid = np.isfinite(values)
                if valid.any():
                    x = np.arange(len(observed_efforts))[valid]
                    ax.errorbar(x, values[valid], yerr=np.vstack([lower[valid], upper[valid]]), marker="o", capsize=3, label=model)
                    ci_points += int(valid_ci.sum())
            ax.set_xticks(np.arange(len(observed_efforts)), observed_efforts)
            ax.set_ylim(-0.05, 1.05)
            ax.set_xlabel("Observed supported reasoning effort")
            ax.set_ylabel(ylabel)
            ax.set_title(f"External {ylabel.lower()} by observed reasoning effort")
            ax.grid(axis="y", alpha=0.25)
            if ax.lines:
                ax.legend(frameon=False)
            save(fig, name, model_summary_path, field, {
                "ci_rendered": ci_points > 0,
                "ci_low_column": low_column if low_column in model_summary else None,
                "ci_high_column": high_column if high_column in model_summary else None,
                "ci_point_count": ci_points,
            })
    else:
        fig, ax = plt.subplots(figsize=(8.8, 4.8))
        ax.axis("off")
        columns = [item for item in (
            "model", "variant", "case_macro_judge_score", "case_macro_judge_pass_rate",
            "judge_completion_rate", "judge_error_rate", "case_count",
        ) if item in model_summary]
        table = ax.table(cellText=model_summary[columns].round(4).astype(str).values, colLabels=[item.replace("_", " ").title() for item in columns], loc="center")
        table.auto_set_font_size(False)
        table.set_fontsize(8)
        table.scale(1, 1.5)
        ax.set_title("External single-effort configuration summary")
        save(fig, "single_effort_summary", model_summary_path)

    # Distribution labels reflect their actual sampling units.
    metric_scores = pd.to_numeric(per_case["score"], errors="coerce").dropna()
    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    if metric_scores.empty:
        ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
    else:
        ax.hist(metric_scores, bins=min(10, max(3, len(metric_scores))), edgecolor="white")
    ax.set_xlabel("Metric-level Judge score")
    ax.set_ylabel("Completed metric evaluations")
    ax.set_title("External metric-level Judge score distribution")
    save(fig, "metric_score_distribution", per_case_path, "score")

    case_scores = pd.to_numeric(case_level.get("case_macro_judge_score"), errors="coerce").dropna()
    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    if case_scores.empty:
        ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
    else:
        ax.hist(case_scores, bins=min(10, max(3, len(case_scores))), edgecolor="white")
    ax.set_xlabel("Case-level macro Judge score")
    ax.set_ylabel("Cases")
    ax.set_title("External case-level macro Judge score distribution")
    save(fig, "case_macro_score_distribution", case_level_path or per_case_path)

    # Counts and rates are intentionally separate figures.
    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    if not failures.empty and "count" in failures:
        category = "error_type" if "error_type" in failures else "reason"
        grouped_failures = failures.groupby(category, dropna=False)["count"].sum()
        ax.bar(grouped_failures.index.astype(str), pd.to_numeric(grouped_failures, errors="coerce"))
        ax.tick_params(axis="x", rotation=30)
    else:
        ax.text(0.5, 0.5, "No Judge errors", ha="center", va="center", transform=ax.transAxes)
    ax.set_ylabel("Failed metric evaluations")
    ax.set_title("External Judge error count by type")
    save(fig, "judge_error_count_by_type", failure_path)

    for field, ylabel, name, title in (
        ("judge_error_rate", "Error rate", "judge_error_rate_by_model_variant", "External Judge error rate"),
        ("judge_completion_rate", "Completion rate", "judge_completion_rate", "External Judge completion rate"),
    ):
        if field not in model_summary:
            continue
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        labels = model_summary["model"].astype(str) + " / " + model_summary["variant"].astype(str)
        values = pd.to_numeric(model_summary[field], errors="coerce")
        valid = values.notna()
        if valid.any():
            ax.bar(labels[valid], values[valid])
        else:
            ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
        ax.set_ylim(0, 1.05)
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.tick_params(axis="x", rotation=25)
        save(fig, name, model_summary_path, field)

    valid_consistency = pd.to_numeric(
        consistency.get("judge_self_consistency"), errors="coerce"
    ).dropna()
    if not valid_consistency.empty:
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        ax.bar(np.arange(len(valid_consistency)), valid_consistency)
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("Pairwise pass-label agreement")
        ax.set_title("External Judge self-consistency")
        save(fig, "judge_self_consistency", consistency_path, "judge_self_consistency")

    pair_counts = pd.to_numeric(
        calibration.get("calibration_pair_count", pd.Series(dtype=float)), errors="coerce"
    ).fillna(0)
    calibration_generated = bool((pair_counts >= 20).any())
    if calibration_generated and "calibration_mae" in calibration:
        eligible = calibration[pair_counts >= 20]
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        labels = eligible["model"].astype(str) + " / " + eligible["variant"].astype(str)
        ax.bar(labels, pd.to_numeric(eligible["calibration_mae"], errors="coerce"))
        ax.set_ylabel("Mean absolute error")
        ax.set_title("External Judge human calibration diagnostic")
        save(fig, "human_calibration", calibration_path, "calibration_mae")

    cross_judge_generated = False
    agreement_fields = [
        field for field in (
            "cross_judge_pass_agreement", "cross_judge_rank_correlation"
        )
        if field in cross_judge
        and pd.to_numeric(cross_judge[field], errors="coerce").notna().any()
    ]
    if agreement_fields and cross_judge_path is not None:
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        values = [
            float(pd.to_numeric(cross_judge[field], errors="coerce").dropna().mean())
            for field in agreement_fields
        ]
        ax.bar([field.replace("_", " ").title() for field in agreement_fields], values)
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("Agreement")
        ax.set_title("External cross-Judge agreement")
        save(fig, "cross_judge_agreement", cross_judge_path)
        cross_judge_generated = True

    manifest = {
        "schema_version": "external-deepeval-figures-v3",
        "plane": "external",
        "created_at": utc_now(),
        "source_csv": model_summary_path.as_posix(),
        "source_csv_sha256": sha256_file(model_summary_path),
        "figure_paths": figure_paths,
        "figures": records,
        "figure_source_csv_sha256": {item["figure_path"]: item["source_csv_sha256"] for item in records},
        "ci_rendered_figure_count": sum(bool(item["ci_rendered"]) for item in records),
        "ci_point_count": sum(int(item["ci_point_count"]) for item in records),
        "observed_reasoning_efforts": observed_efforts,
        "reasoning_effort_trend_generated": trend_generated,
        "calibration_plot_generated": calibration_generated,
        "cross_judge_plot_generated": cross_judge_generated,
        "calibration_minimum_pair_count": 20,
        "unsupported_variants_rendered_as_zero": False,
        "na_rendered_as_zero": False,
        "judge_errors_rendered_as_na": False,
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
