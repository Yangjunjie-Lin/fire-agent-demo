# Deprecated compatibility wrapper.
# Preferred entrypoint:
# python scripts/pipeline/03_build_database.py

from _compat import run_script


if __name__ == "__main__":
    run_script("pipeline/03_build_database.py")
