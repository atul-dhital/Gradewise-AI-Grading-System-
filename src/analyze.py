"""
analyze.py
Computes the human marker's grading pattern from all extracted JSONs
and automatically updates the MARKER PROFILE section in prompts/grade.txt.

Run this after extract_all.py whenever you add more graded PDFs.
"""

import sys
from pathlib import Path
import pandas as pd
from schema import GradedSheet

EXTRACTED_DIR    = "data/extracted"
GRADE_PROMPT     = "prompts/grade.txt"

# Markers used in grade.txt to delimit the auto-updated section
PROFILE_START = "═══════════════════════════════════════════════════════════════\nMARKER PROFILE (from grading trend analysis)\n═══════════════════════════════════════════════════════════════"
PROFILE_END   = "═══════════════════════════════════════════════════════════════\nYOUR TASK"


# ── Load extracted JSONs ─────────────────────────────────────────

def load_all_sheets(folder: str = EXTRACTED_DIR) -> list[GradedSheet]:
    """Load every JSON in the folder into typed GradedSheet objects."""
    sheets = []
    for path in Path(folder).glob("*.json"):
        try:
            sheet = GradedSheet.model_validate_json(path.read_text(encoding="utf-8"))
            sheets.append(sheet)
        except Exception as e:
            print(f"  ⚠️  Skipping {path.name}: {e}")
    return sheets


def sheets_to_dataframe(sheets: list[GradedSheet]) -> pd.DataFrame:
    """One row per (student, criterion) — the long format used for stats."""
    rows = []
    for s in sheets:
        for c in s.criteria:
            if c.awarded_marks is None or c.awarded_marks == -1:
                continue  # skip blank / illegible marks
            rows.append({
                "student_id": s.student_id,
                "criterion":  c.name,
                "max_marks":  c.max_marks,
                "awarded":    c.awarded_marks,
                "pct":        c.awarded_marks / c.max_marks,
            })
    return pd.DataFrame(rows)


# ── Compute stats ────────────────────────────────────────────────

def compute_marker_profile(df: pd.DataFrame) -> str:
    """
    Compute and return the full MARKER PROFILE block as a string.
    This is the text that gets injected into grade.txt.
    """
    lines = []

    # 1. Harshness / leniency per criterion
    stats = df.groupby("criterion")["pct"].agg(["mean", "std"]).sort_values("mean")

    lines.append("=== HARSHNESS / LENIENCY BY CRITERION ===")
    lines.append(f"{'Criterion':<32} {'Mean%':>6} {'StdDev':>7}")
    lines.append("-" * 50)
    for criterion, row in stats.iterrows():
        mean_pct = row["mean"] * 100
        std_pct  = row["std"]  * 100 if not pd.isna(row["std"]) else 0.0
        lines.append(f"{criterion:<32} {mean_pct:>5.1f}% {std_pct:>6.1f}%")

    strictest     = stats["mean"].idxmin()
    most_generous = stats["mean"].idxmax()
    lines.append(f"\nStrictest on:      {strictest} ({stats.loc[strictest, 'mean']*100:.1f}%)")
    lines.append(f"Most generous on:  {most_generous} ({stats.loc[most_generous, 'mean']*100:.1f}%)")

    # 2. Total score distribution
    totals = df.groupby("student_id")["awarded"].sum()
    lines.append("\n=== TOTAL SCORE DISTRIBUTION ===")
    lines.append(f"Students graded: {len(totals)}")
    lines.append(f"Mean total:      {totals.mean():.1f} / 50")
    lines.append(f"Lowest:          {totals.min():.1f}")
    lines.append(f"Highest:         {totals.max():.1f}")
    lines.append(f"Std dev:         {totals.std():.1f}")

    # 3. Rounding habits
    whole_pct = (df["awarded"] == df["awarded"].round(0)).mean() * 100
    lines.append("\n=== ROUNDING HABITS ===")
    lines.append(f"Whole-number marks: {whole_pct:.0f}% of all marks")

    lines.append("\nUse this profile to calibrate your marks. If the marker averages 45% on")
    lines.append("Formatting, a submission with two formatting violations should NOT receive")
    lines.append("8/10. Match the marker's harshness and leniency per criterion.")

    return "\n".join(lines)


# ── Update grade.txt ─────────────────────────────────────────────

def update_grade_prompt(profile_text: str) -> None:
    """
    Replace the MARKER PROFILE section in prompts/grade.txt with
    freshly computed stats. Everything else in the file is preserved.
    """
    prompt_path = Path(GRADE_PROMPT)
    if not prompt_path.exists():
        raise FileNotFoundError(f"Grading prompt not found: {GRADE_PROMPT}")

    content = prompt_path.read_text(encoding="utf-8")

    # Locate the start and end markers
    start_idx = content.find(PROFILE_START)
    end_idx   = content.find(PROFILE_END)

    if start_idx == -1 or end_idx == -1:
        raise ValueError(
            "Could not find MARKER PROFILE section markers in grade.txt. "
            "Make sure the file has the expected section headers."
        )

    # Build the new section: keep the header, replace the body
    new_section = (
        PROFILE_START
        + "\n \n"
        + profile_text
        + "\n \n"
    )

    content = content[:start_idx] + new_section + content[end_idx:]
    prompt_path.write_text(content, encoding="utf-8")
    print(f"✅ Updated MARKER PROFILE in {GRADE_PROMPT}")


# ── Entry point ──────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"Loading extracted JSONs from {EXTRACTED_DIR}...")
    sheets = load_all_sheets()

    if not sheets:
        print("No extracted JSONs found. Run extract_all.py first.")
        sys.exit(1)

    df = sheets_to_dataframe(sheets)

    if df.empty:
        print("No criterion marks found in extracted JSONs (all null). Run extract_all.py first.")
        sys.exit(1)

    print(f"Loaded {len(sheets)} sheets, {len(df)} criterion rows\n")

    profile = compute_marker_profile(df)

    # Print to terminal so you can see it
    print(profile)
    print()

    # Write it into grade.txt automatically
    update_grade_prompt(profile)
