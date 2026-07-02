# Deprecated compatibility wrapper.
# Preferred entrypoint:
# python scripts/pipeline/05_export_clean_text.py

from _compat import run_script


if __name__ == "__main__":
    run_script("pipeline/05_export_clean_text.py")
