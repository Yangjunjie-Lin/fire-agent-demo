# Deprecated compatibility wrapper.
# Preferred entrypoint:
# python scripts/pipeline/04_build_candidate_kg.py

from _compat import run_script


if __name__ == "__main__":
    run_script("pipeline/04_build_candidate_kg.py")
