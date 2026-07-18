"""Run safety, release, or all assurance baseline comparisons."""

from _common import parse_suite, run_suite_scripts


def main() -> int:
    args = parse_suite(__doc__ or "Compare assurance baselines.")
    return run_suite_scripts(
        suite=args.suite,
        scripts={
            "safety": "compare_v1_v2.py",
            "release": "compare_output_assurance_baseline.py",
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
