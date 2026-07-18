"""Run safety, release, or all deterministic assurance benchmarks."""

from _common import parse_suite, run_suite_scripts


def main() -> int:
    args = parse_suite(__doc__ or "Run assurance benchmarks.")
    return run_suite_scripts(
        suite=args.suite,
        scripts={"safety": "run_benchmark.py", "release": "run_benchmark.py"},
    )


if __name__ == "__main__":
    raise SystemExit(main())
