"""
finalize_pdf.py
Takes an ungraded student PDF and its ai_graded JSON, then produces a
finalized PDF with:
  - Lecturer's comments, total marks, and signature filled on the cover page
  - Per-criterion marks filled in the marking scheme table on the last page
  - All existing content (student work, red-pen annotations if any) preserved

Usage:
    python src/finalize_pdf.py                          # process all pending
    python src/finalize_pdf.py <path/to/student.pdf>   # process one file
"""

import json
import sys
from pathlib import Path
import fitz  # PyMuPDF

UNGRADED_DIR  = "data/ungraded_pdfs"
AI_GRADED_DIR = "data/ai_graded"
OUTPUT_DIR    = "data/finalized_pdfs"

LECTURER_NAME = "Anupam"   # signature text written on cover page

TICK_PNG = "tick.png"        # red tick image stamped on content pages

# Font settings for filled-in text
FILL_FONT      = fitz.Font("helv")
FILL_FONT_SIZE = 11
FILL_COLOR     = (1, 0, 0)   # red ink for filled fields

# Tick stamp size (points) — centred on each page
TICK_WIDTH  = 200   # 40 × 5
TICK_HEIGHT = 200

# Pages with fewer words than this are considered blank and won't get a tick
BLANK_PAGE_WORD_THRESHOLD = 10

# Mapping from JSON criterion name → row y-midpoint on the marking scheme page.
# These are derived from the bbox coordinates of each criterion row.
# x position for the STUDENT MARK column is ~480 (centre of that column).
CRITERION_Y = {
    "Executive Summary":          161.1,
    "Problem Statement":          177.1,
    "Benefits":                   192.9,
    "Proposed Cloud Solution":    222.8,   # spans sub-rows; write at midpoint
    "Roles and Responsibilities": 269.5,
    "Pricing Estimate":           307.5,   # spans sub-rows; write at midpoint
    "References and Case Studies":342.0,
    "Formatting":                 407.5,   # spans sub-rows; write at midpoint
}
STUDENT_MARK_X = 468.0   # x centre of the STUDENT MARK column
TOTAL_Y        = 474.9   # y position of the TOTAL row
TOTAL_X        = 468.0


def parse_awarded(marks_str: str) -> str:
    """Extract the awarded number from 'X/Y' → 'X'."""
    return marks_str.split("/")[0].strip()


def parse_total(total_str: str) -> str:
    """Extract awarded total from '43/50' → '43'."""
    return total_str.split("/")[0].strip()


def fill_cover_page(page: fitz.Page, data: dict) -> None:
    """
    Write lecturer comment, total marks, and signature into the
    blank fields on the cover page.
    """
    comment     = data.get("lecturer_comment", "")
    total_marks = data.get("total_marks", "")
    awarded     = parse_total(total_marks) + " / 50" if "/" in str(total_marks) else str(total_marks)

    # Lecturer's comments — field starts after the label at x≈189, y≈529
    page.insert_text(
        fitz.Point(190, 540),
        comment,
        fontsize=FILL_FONT_SIZE,
        color=FILL_COLOR,
    )

    # Total Marks — field starts after label at x≈150, y≈575
    page.insert_text(
        fitz.Point(152, 586),
        awarded,
        fontsize=FILL_FONT_SIZE,
        color=FILL_COLOR,
    )

    # Lecturer's Signature — field at x≈418, y≈575
    page.insert_text(
        fitz.Point(420, 586),
        LECTURER_NAME,
        fontsize=FILL_FONT_SIZE,
        color=FILL_COLOR,
    )


def fill_marking_scheme(page: fitz.Page, data: dict) -> None:
    """
    Write the awarded mark for each criterion into the STUDENT MARK
    column of the marking scheme table on the last page.
    """
    criteria = data.get("criteria", {})

    for criterion_name, y_pos in CRITERION_Y.items():
        entry = criteria.get(criterion_name)
        if not entry:
            continue

        marks_str = entry.get("marks", "") if isinstance(entry, dict) else str(entry)
        awarded   = parse_awarded(marks_str)

        page.insert_text(
            fitz.Point(STUDENT_MARK_X, y_pos),
            awarded,
            fontsize=FILL_FONT_SIZE,
            color=FILL_COLOR,
        )

    # Fill TOTAL row
    total_str = data.get("total_marks", "")
    if total_str:
        page.insert_text(
            fitz.Point(TOTAL_X, TOTAL_Y),
            parse_total(total_str),
            fontsize=FILL_FONT_SIZE,
            color=FILL_COLOR,
        )


def stamp_ticks(doc: fitz.Document) -> None:
    """
    Stamp tick.png onto every content page — skipping:
      - Page 1  (cover page)
      - Last page (marking scheme)
      - Any page with fewer than BLANK_PAGE_WORD_THRESHOLD words (blank)
    Tick is placed in the bottom-right corner of each qualifying page.
    """
    tick_path = Path(TICK_PNG)
    if not tick_path.exists():
        print(f"  ⚠️  tick.png not found at {TICK_PNG}, skipping tick stamp")
        return

    total_pages   = len(doc)
    cover_idx     = 0
    scheme_idx    = total_pages - 1

    for i, page in enumerate(doc):
        # Skip cover and marking scheme
        if i == cover_idx or i == scheme_idx:
            continue

        # Skip blank pages
        word_count = len(page.get_text().split())
        if word_count < BLANK_PAGE_WORD_THRESHOLD:
            continue

        # Place tick centred on the page
        w, h = page.rect.width, page.rect.height
        x1 = (w - TICK_WIDTH)  / 2
        y1 = (h - TICK_HEIGHT) / 2
        rect = fitz.Rect(x1, y1, x1 + TICK_WIDTH, y1 + TICK_HEIGHT)

        page.insert_image(rect, filename=str(tick_path))


def finalize_one(pdf_path: str, json_path: str, out_path: str) -> None:
    """
    Produce a finalized PDF from an ungraded PDF + ai_graded JSON.
    """
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    doc = fitz.open(pdf_path)

    # Cover page is always page 0
    fill_cover_page(doc[0], data)

    # Marking scheme is always the last page
    fill_marking_scheme(doc[-1], data)

    # Stamp tick on all content pages
    stamp_ticks(doc)

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path, garbage=4, deflate=True)
    doc.close()
    print(f"  💾 Saved: {out_path}")


def run(target_pdf: str = None) -> None:
    ungraded_dir  = Path(UNGRADED_DIR)
    ai_graded_dir = Path(AI_GRADED_DIR)
    out_dir       = Path(OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    if target_pdf:
        pdfs = [Path(target_pdf)]
    else:
        pdfs = sorted(ungraded_dir.glob("*.pdf"))

    already_done = {p.stem for p in out_dir.glob("*.pdf")}
    to_process   = [p for p in pdfs if p.stem not in already_done]

    print(f"PDFs to finalize: {len(to_process)}")
    print(f"{'─'*45}\n")

    success = failure = skipped = 0

    for pdf in to_process:
        json_file = ai_graded_dir / f"{pdf.stem}.json"

        if not json_file.exists():
            print(f"[SKIP] {pdf.name}  (no ai_graded JSON found — run grade_all.py first)")
            skipped += 1
            continue

        print(f"[FINALIZE] {pdf.name}")
        try:
            out_path = str(out_dir / pdf.name)
            finalize_one(str(pdf), str(json_file), out_path)
            success += 1
        except Exception as e:
            print(f"  ❌ Failed: {e}")
            failure += 1

    print(f"\n{'─'*45}")
    print(f"Done.  Success: {success}  |  Failed: {failure}  |  Skipped: {skipped}")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else None
    run(target)
