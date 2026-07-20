from __future__ import annotations

import argparse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fireagent-resource-admin", description="Offline FireAgent Resource Admin Control Plane v1")
    parser.add_argument("--config", default="configs/resource_admin/default_v1.yaml")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build-index"); build.add_argument("--rebuild", action="store_true"); build.add_argument("--refresh", action="store_true"); build.add_argument("--no-cache", action="store_true"); build.add_argument("--format", choices=("text", "json"), default="text")
    dashboard = sub.add_parser("dashboard"); dashboard.add_argument("--format", choices=("text", "json"), default="text")
    assets = sub.add_parser("assets"); assets.add_argument("--asset-type"); assets.add_argument("--resource-layer"); assets.add_argument("--review-status"); assets.add_argument("--format", choices=("text", "json"), default="text")
    asset = sub.add_parser("asset"); asset.add_argument("--asset-id", required=True); asset.add_argument("--format", choices=("text", "json"), default="text")
    graph = sub.add_parser("graph"); graph.add_argument("--view", default="all", choices=("all", "lineage", "rule-evidence", "bundle", "review", "experiment", "quality")); graph.add_argument("--root-asset-id"); graph.add_argument("--bundle-id"); graph.add_argument("--review-status"); graph.add_argument("--resource-layer"); graph.add_argument("--asset-type"); graph.add_argument("--quality-severity"); graph.add_argument("--depth", type=int); graph.add_argument("--max-nodes", type=int); graph.add_argument("--output"); graph.add_argument("--format", choices=("text", "json"), default="text")
    impact = sub.add_parser("impact"); impact.add_argument("--asset-id", required=True); impact.add_argument("--depth", type=int, default=2); impact.add_argument("--format", choices=("text", "json"), default="text")
    reviews = sub.add_parser("reviews"); reviews.add_argument("--review-queue", default="data/processed/static_update/review_queue.jsonl"); reviews.add_argument("--status"); reviews.add_argument("--format", choices=("text", "json"), default="text")
    decide = sub.add_parser("review-decide"); decide.add_argument("--review-queue", default="data/processed/static_update/review_queue.jsonl"); decide.add_argument("--candidate-id", required=True); decide.add_argument("--decision", required=True, choices=("approved", "rejected", "needs_revision")); decide.add_argument("--reviewer", required=True); decide.add_argument("--notes", default=""); decide.add_argument("--apply", action="store_true"); decide.add_argument("--format", choices=("text", "json"), default="text")
    validate = sub.add_parser("bundle-validate"); validate.add_argument("--resource-config", required=True); validate.add_argument("--format", choices=("text", "json"), default="text")
    diff = sub.add_parser("bundle-diff"); diff.add_argument("--left", required=True); diff.add_argument("--right", required=True); diff.add_argument("--output-directory", default="outputs/resource_admin/bundle_diffs"); diff.add_argument("--format", choices=("text", "json"), default="text")
    candidate = sub.add_parser("candidate-bundle"); candidate.add_argument("--bundle-id", required=True); candidate.add_argument("--approved-only", action=argparse.BooleanOptionalAction, default=True); candidate.add_argument("--require-triples", action=argparse.BooleanOptionalAction, default=True); candidate.add_argument("--output", required=True); candidate.add_argument("--format", choices=("text", "json"), default="text")
    quality = sub.add_parser("quality"); quality.add_argument("--severity"); quality.add_argument("--asset-id"); quality.add_argument("--format", choices=("text", "json"), default="text")
    experiments = sub.add_parser("experiments"); experiments.add_argument("--run-id"); experiments.add_argument("--execution-class", choices=("formal", "development", "unknown")); experiments.add_argument("--formal-only", action="store_true"); experiments.add_argument("--format", choices=("text", "json"), default="text")
    export = sub.add_parser("export-site"); export.add_argument("--output"); export.add_argument("--max-nodes", type=int); export.add_argument("--open", action=argparse.BooleanOptionalAction, default=None); export.add_argument("--format", choices=("text", "json"), default="text")
    fingerprints = sub.add_parser("fingerprints"); fingerprints.add_argument("--format", choices=("text", "json"), default="text")
    sub.add_parser("validate-control-plane").add_argument("--format", choices=("text", "json"), default="text")
    sub.add_parser("interactive")
    return parser
