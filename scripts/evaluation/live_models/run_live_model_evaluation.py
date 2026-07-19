"""Single entry point for secure live-model probes and artifact evaluation."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.evaluation.live_models.analyze_capability_results import analyze_capability_results  # noqa: E402
from scripts.evaluation.live_models.plot_capability_results import plot_capability_results  # noqa: E402
from scripts.evaluation.live_models.probe_agent_endpoint import probe_agent_endpoint  # noqa: E402
from scripts.evaluation.live_models.probe_judge_endpoint import probe_judge_endpoint  # noqa: E402
from scripts.evaluation.live_models.run_agent_brain_matrix import run_agent_brain_matrix  # noqa: E402
from scripts.evaluation.live_models.run_frozen_deepeval import run_frozen_deepeval  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    agent = commands.add_parser("probe-agent", help="probe Agent Brain model/variant capabilities")
    agent.add_argument("--provider-config", required=True)
    agent.add_argument("--models", nargs="+", required=True)
    agent.add_argument("--variants", nargs="+", required=True)
    agent.add_argument("--output", default="outputs/live_model_evaluation/capabilities/agent_endpoint_capabilities.json")
    agent.add_argument("--request-models", action="store_true")
    agent.add_argument("--dry-run", action="store_true")
    agent.add_argument("--resume", action="store_true")
    agent.add_argument("--confirm-paid-run", action="store_true")
    agent.add_argument("--max-requests", type=int, default=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")))
    agent.add_argument("--max-total-tokens", type=int, default=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")))
    agent.add_argument("--max-concurrency", type=int, default=1)
    agent.add_argument("--stop-after-failures", type=int, default=3)

    judge = commands.add_parser("probe-judge", help="probe Judge protocol compatibility")
    judge.add_argument("--judge-model")
    judge.add_argument("--output", default="outputs/live_model_evaluation/capabilities/judge_endpoint_capabilities.json")
    judge.add_argument("--dry-run", action="store_true")
    judge.add_argument("--resume", action="store_true")
    judge.add_argument("--confirm-paid-run", action="store_true")
    judge.add_argument("--max-requests", type=int, default=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")))
    judge.add_argument("--max-total-tokens", type=int, default=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")))
    judge.add_argument("--max-concurrency", type=int, default=1)
    judge.add_argument("--stop-after-failures", type=int, default=3)

    generate = commands.add_parser("generate-predictions", help="freeze Agent Brain predictions")
    generate.add_argument("--cases", required=True)
    generate.add_argument("--provider-config", required=True)
    generate.add_argument("--experiment-config", default="configs/evaluation/live_model_capability_v1.yaml")
    generate.add_argument("--capabilities", default="outputs/live_model_evaluation/capabilities/agent_endpoint_capabilities.json")
    generate.add_argument("--models", nargs="+", required=True)
    generate.add_argument("--variants", nargs="+", required=True)
    generate.add_argument("--repetitions", type=int, default=1)
    generate.add_argument("--limit", type=int)
    generate.add_argument("--output-root", default="outputs/live_model_evaluation/predictions")
    generate.add_argument("--run-id")
    generate.add_argument("--resume", action="store_true")
    generate.add_argument("--dry-run", action="store_true")
    generate.add_argument("--formal", action="store_true")
    generate.add_argument("--confirm-paid-run", action="store_true")
    generate.add_argument("--max-requests", type=int, default=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")))
    generate.add_argument("--max-total-tokens", type=int, default=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")))
    generate.add_argument("--max-concurrency", type=int, default=1)
    generate.add_argument("--stop-after-failures", type=int, default=3)

    deepeval = commands.add_parser("run-deepeval", help="score frozen predictions outside runtime")
    deepeval.add_argument("--cases", required=True)
    deepeval.add_argument("--predictions", required=True)
    deepeval.add_argument("--config", required=True)
    deepeval.add_argument("--profile", default="common")
    deepeval.add_argument("--judge-adapter", required=True, choices=("mock", "openai_compatible", "anthropic_compatible"))
    deepeval.add_argument("--judge-provider-id", required=True)
    deepeval.add_argument("--judge-model", required=True)
    deepeval.add_argument("--judge-capabilities")
    deepeval.add_argument("--limit", type=int)
    deepeval.add_argument("--formal", action="store_true")
    deepeval.add_argument("--dry-run", action="store_true")
    deepeval.add_argument("--resume", action="store_true")
    deepeval.add_argument("--confirm-paid-run", action="store_true")
    deepeval.add_argument("--max-requests", type=int, default=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")))
    deepeval.add_argument("--max-total-tokens", type=int, default=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")))
    deepeval.add_argument("--max-concurrency", type=int, default=1)
    deepeval.add_argument("--stop-after-failures", type=int, default=3)

    aggregate = commands.add_parser("aggregate", help="aggregate frozen CSV tables")
    aggregate.add_argument("--input", required=True)
    plot = commands.add_parser("plot", help="plot only from aggregate CSVs")
    plot.add_argument("--input", required=True)

    all_cmd = commands.add_parser("all", help="run offline aggregate and plotting steps")
    all_cmd.add_argument("--input", default="outputs/live_model_evaluation")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(args, "max_concurrency") and args.max_concurrency != 1:
        raise ValueError("live model evaluation concurrency must remain 1")
    if args.command == "probe-agent":
        probe_agent_endpoint(
            provider_config=args.provider_config, models=args.models, variants=args.variants,
            output=args.output, request_models=args.request_models, dry_run=args.dry_run,
            confirm_paid_run=args.confirm_paid_run, max_requests=args.max_requests,
            max_total_tokens=args.max_total_tokens, resume=args.resume,
            stop_after_failures=args.stop_after_failures,
        )
    elif args.command == "probe-judge":
        result = probe_judge_endpoint(
            output=args.output, judge_model=args.judge_model, dry_run=args.dry_run,
            confirm_paid_run=args.confirm_paid_run, max_requests=args.max_requests,
            max_total_tokens=args.max_total_tokens, resume=args.resume,
            stop_after_failures=args.stop_after_failures,
        )
        return 2 if result.get("protocol_result") == "judge_model_unresolved" else 0
    elif args.command == "generate-predictions":
        run_agent_brain_matrix(
            cases_path=args.cases, provider_config=args.provider_config,
            experiment_config=args.experiment_config, capability_manifest=args.capabilities,
            models=args.models, variants=args.variants, repetitions=args.repetitions,
            limit=args.limit, output_root=args.output_root, run_id=args.run_id,
            resume=args.resume, dry_run=args.dry_run, formal=args.formal,
            confirm_paid_run=args.confirm_paid_run, max_requests=args.max_requests,
            max_total_tokens=args.max_total_tokens, max_concurrency=args.max_concurrency,
            stop_after_failures=args.stop_after_failures,
        )
    elif args.command == "run-deepeval":
        run_frozen_deepeval(
            cases_path=args.cases, predictions_path=args.predictions, config_path=args.config,
            profile=args.profile, judge_adapter=args.judge_adapter,
            judge_provider_id=args.judge_provider_id, judge_model=args.judge_model,
            capability_manifest=args.judge_capabilities, limit=args.limit,
            formal=args.formal, confirm_paid_run=args.confirm_paid_run,
            dry_run=args.dry_run, resume=args.resume,
            max_requests=args.max_requests, max_total_tokens=args.max_total_tokens,
            max_concurrency=args.max_concurrency,
            stop_after_failures=args.stop_after_failures,
        )
    elif args.command == "aggregate":
        analyze_capability_results(args.input)
    elif args.command == "plot":
        plot_capability_results(args.input)
    elif args.command == "all":
        analyze_capability_results(args.input)
        plot_capability_results(Path(args.input) / "aggregate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
