"""Generate safety, release, or all assurance development reports."""

from _common import parse_suite, run_suite_scripts


def main() -> int:
    args = parse_suite(__doc__ or "Generate assurance reports.")
    return run_suite_scripts(
        suite=args.suite,
        scripts={
            "safety": "generate_stage_report.py",
            "release": "generate_stage_report.py",
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
