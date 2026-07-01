# Deprecated compatibility wrapper.
# Preferred entrypoint:
# python scripts/pipeline/07_build_processed_data.py

from _compat import run_script


if __name__ == "__main__":
    run_script("pipeline/07_build_processed_data.py")
