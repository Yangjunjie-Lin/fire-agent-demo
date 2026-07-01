# Deprecated compatibility wrapper.
# Preferred entrypoint:
# python scripts/pipeline/run_data_pipeline.py

from _compat import run_script


if __name__ == "__main__":
    run_script("pipeline/run_data_pipeline.py")
