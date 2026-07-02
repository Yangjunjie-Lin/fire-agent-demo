# Deprecated compatibility wrapper.
# Preferred entrypoint:
# python scripts/pipeline/01_extract_text.py

from _compat import run_script


if __name__ == "__main__":
    run_script("pipeline/01_extract_text.py")
