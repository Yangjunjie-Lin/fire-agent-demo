# Deprecated compatibility wrapper.
# Preferred entrypoint:
# python scripts/pipeline/06_validate_clean_corpus.py

from _compat import run_script


if __name__ == "__main__":
    run_script("pipeline/06_validate_clean_corpus.py")
