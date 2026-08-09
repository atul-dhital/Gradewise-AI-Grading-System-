"""
extract_all.py
Batch-extracts handwritten marks from all graded PDFs in data/graded_pdfs/.
Skips PDFs that already have a corresponding JSON in data/extracted/.
"""

import os
from pathlib import Path
from extract_one import extract

PDF_DIR = "data/graded_pdfs"
OUT_DIR = "data/extracted"


def run():
    pdf_dir = Path(PDF_DIR)
    out_dir = Path(OUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    already_done = {p.stem for p in out_dir.glob("*.json")}

    success = 0
    failure = 0
    skipped = 0

    pdfs = sorted(pdf_dir.glob("*.pdf"))
    print(f"Found {len(pdfs)} PDF(s) in {PDF_DIR}\n")

    for pdf in pdfs:
        if pdf.stem in already_done:
            print(f"[SKIP]    {pdf.name}")
            skipped += 1
            continue

        print(f"[EXTRACT] {pdf.name}")
        result = extract(str(pdf))

        if result is None:
            print(f"  → Failed\n")
            failure += 1
        else:
            out_path = out_dir / f"{pdf.stem}.json"
            out_path.write_text(result.model_dump_json(indent=4), encoding="utf-8")
            print(f"  → Saved to {out_path}\n")
            success += 1

    print(f"\n{'─'*40}")
    print(f"Done.  Success: {success}  |  Failed: {failure}  |  Skipped: {skipped}")


if __name__ == "__main__":
    run()
