"""Run safety, release, or all assurance metamorphic properties."""

from _common import parse_suite, run_suite_scripts


def main() -> int:
    args = parse_suite(__doc__ or "Run assurance metamorphic properties.")
    return run_suite_scripts(
        suite=args.suite,
        scripts={
            "safety": "run_metamorphic_tests.py",
            "release": "run_metamorphic_tests.py",
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
