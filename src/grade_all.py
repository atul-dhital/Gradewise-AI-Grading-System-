"""
grade_all.py
Bulk-grades all PDFs in data/ungraded_pdfs/ that haven't been AI-graded yet.
Skips any PDF already present in data/ai_graded/.

Folder layout:
    data/graded_pdfs/    ← your reference copies (with handwritten marks)
    data/ungraded_pdfs/  ← new submissions to be AI-graded  ← PUT FILES HERE
    data/ai_graded/      ← output: AI-generated grades

Usage:
    python src/grade_all.py
"""

from pathlib import Path
from grade_one import grade_one, save_graded_output

PDF_DIR = "data/ungraded_pdfs"
OUT_DIR = "data/ai_graded"


def run():
    pdf_dir = Path(PDF_DIR)
    out_dir = Path(OUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    already_graded = {p.stem for p in out_dir.glob("*.json")}
    pdfs = sorted(pdf_dir.glob("*.pdf"))

    to_grade = [p for p in pdfs if p.stem not in already_graded]

    print(f"Total PDFs found:  {len(pdfs)}")
    print(f"Already graded:    {len(already_graded)}")
    print(f"To grade now:      {len(to_grade)}")
    print(f"{'─'*45}\n")

    success = 0
    failure = 0

    for i, pdf in enumerate(to_grade, 1):
        print(f"[{i}/{len(to_grade)}] {pdf.name}")
        try:
            result = grade_one(str(pdf))
            out_path = save_graded_output(result, str(pdf))
            print(f"  💾 Saved: {out_path}\n")
            success += 1
        except Exception as e:
            print(f"  ❌ Failed: {e}\n")
            failure += 1

    print(f"{'─'*45}")
    print(f"Done.  Success: {success}  |  Failed: {failure}")


if __name__ == "__main__":
    run()
