# Deprecated compatibility wrapper.
# Preferred entrypoint:
# python scripts/pipeline/00_ocr_scanned_pdfs.py

from _compat import run_script


if __name__ == "__main__":
    run_script("pipeline/00_ocr_scanned_pdfs.py")
