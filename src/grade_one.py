"""
grade_one.py
Grades a single ungraded PDF using few-shot learning with Gemini.
The AI replicates the human marker's grading style by seeing:
  1. The marking rubric
  2. The marker's statistical profile (harshness/leniency per criterion)
  3. 3 dynamically selected example PDFs paired with the marker's actual grades
     (one high scorer, one low scorer, one mid scorer — for maximum variety)
"""

import json
import os
import re
from pathlib import Path
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

# ── Configuration ────────────────────────────────────────────────

EXTRACTED_DIR  = "data/extracted"
GRADED_PDF_DIR = "data/graded_pdfs"
GRADING_PROMPT_FILE = "prompts/grade.txt"
OUTPUT_DIR = "data/ai_graded"
FEW_SHOT_COUNT = 3   # how many examples to send to the AI

CRITERIA = [
    "Executive Summary",
    "Problem Statement",
    "Benefits",
    "Proposed Cloud Solution",
    "Roles and Responsibilities",
    "Pricing Estimate",
    "References and Case Studies",
    "Formatting",
]


# ── Dynamic few-shot selection ───────────────────────────────────

def select_few_shot_examples(exclude_stem: str = "") -> list[dict]:
    """
    Dynamically pick FEW_SHOT_COUNT examples from data/extracted/ that
    show the most variety: one high scorer, one low scorer, one mid scorer.

    For each JSON we need a matching PDF in data/graded_pdfs/.
    The exclude_stem arg skips the PDF being graded (avoid self-reference).

    Returns a list of dicts: [{"pdf": ..., "json": ...}, ...]
    """
    extracted_dir = Path(EXTRACTED_DIR)
    graded_pdf_dir = Path(GRADED_PDF_DIR)

    # Build list of (total_score, json_path, pdf_path) for valid pairs
    candidates = []
    for json_path in extracted_dir.glob("*.json"):
        if json_path.stem == exclude_stem:
            continue

        # Find matching PDF
        pdf_path = graded_pdf_dir / f"{json_path.stem}.pdf"
        if not pdf_path.exists():
            continue  # no PDF counterpart — skip

        # Compute total awarded marks from JSON — skip if no marks recorded
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            awarded = [
                c["awarded_marks"]
                for c in data.get("criteria", [])
                if c.get("awarded_marks") is not None and c.get("awarded_marks") != -1
            ]
            if not awarded:
                continue  # all marks are null — not useful as an example
            total = sum(awarded)
            candidates.append((total, json_path, pdf_path))
        except Exception:
            continue  # malformed JSON — skip

    if not candidates:
        raise RuntimeError(
            f"No valid few-shot candidates found in {EXTRACTED_DIR}. "
            "Run extract_all.py first."
        )

    # Sort by total score ascending
    candidates.sort(key=lambda x: x[0])

    # Pick spread: lowest, highest, and the one closest to the median
    if len(candidates) <= FEW_SHOT_COUNT:
        selected = candidates
    else:
        low   = candidates[0]
        high  = candidates[-1]
        mid   = candidates[len(candidates) // 2]
        selected = [low, mid, high]

    examples = [
        {"pdf": str(pdf), "json": str(js)}
        for _, js, pdf in selected
    ]

    print(f"  📊 Few-shot examples selected (low → mid → high):")
    for _, js, _ in selected:
        score = next(t for t, j, _ in candidates if j == js)
        print(f"     {js.stem}  [{score:.0f}/50]")

    return examples


# ── Build few-shot request contents ─────────────────────────────

def build_few_shot_contents(client: genai.Client, exclude_stem: str = "") -> list:
    """
    Upload example PDFs and pair each with its graded JSON.
    Format sent to Gemini: [pdf1, "This was graded as:", json1, pdf2, ...]
    Examples are chosen dynamically to cover low/mid/high scores.
    """
    examples = select_few_shot_examples(exclude_stem=exclude_stem)
    contents = []
    for example in examples:
        pdf_path = example["pdf"]
        json_path = example["json"]

        uploaded = client.files.upload(file=pdf_path)
        contents.append(uploaded)
        contents.append("This copy was graded as:")
        with open(json_path, "r", encoding="utf-8") as f:
            contents.append(json.dumps(json.load(f), indent=2))

    return contents


# ── Load grading prompt ──────────────────────────────────────────

def load_grading_prompt() -> str:
    """Load the grading prompt (rubric + marker profile) from file."""
    prompt_path = Path(GRADING_PROMPT_FILE)
    if not prompt_path.exists():
        raise FileNotFoundError(f"Grading prompt not found: {GRADING_PROMPT_FILE}")
    return prompt_path.read_text(encoding="utf-8")


# ── Validate graded output ───────────────────────────────────────

def validate_graded_output(data: dict) -> None:
    """
    Ensure all 8 criteria are present with valid marks (X/Y) and a justification.
    Raises ValueError on any missing or malformed field.
    """
    if "criteria" not in data:
        raise ValueError("Missing 'criteria' field in graded output")

    criteria = data["criteria"]
    if not isinstance(criteria, dict):
        raise ValueError(f"'criteria' must be a dict, got {type(criteria)}")

    for name in CRITERIA:
        if name not in criteria:
            raise ValueError(f"Missing criterion: '{name}'")

        entry = criteria[name]
        if not isinstance(entry, dict):
            raise ValueError(f"Criterion '{name}' must be a dict")
        if "marks" not in entry or "/" not in str(entry["marks"]):
            raise ValueError(f"Criterion '{name}' missing valid 'marks' (expected 'X/Y')")
        if "justification" not in entry or len(str(entry["justification"]).strip()) < 10:
            raise ValueError(f"Criterion '{name}' missing or too-short 'justification'")


# ── Save output ──────────────────────────────────────────────────

def save_graded_output(graded_json: dict, pdf_path: str) -> str:
    """Save the graded JSON to data/ai_graded/<stem>.json."""
    out_dir = Path(OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{Path(pdf_path).stem}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(graded_json, f, indent=2, ensure_ascii=False)
    return str(out_path)


# ── Grade one PDF ────────────────────────────────────────────────

def grade_one(pdf_path: str) -> dict:
    """
    Grade a single PDF using few-shot learning.

    Args:
        pdf_path: Path to the PDF to grade.

    Returns:
        dict with marks and justifications for all 8 criteria.

    Raises:
        FileNotFoundError: If the PDF doesn't exist.
        ValueError: If the AI response can't be parsed or validated after 2 attempts.
    """
    if not Path(pdf_path).exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    print(f"📄 Grading: {pdf_path}")
    print("📚 Building few-shot examples...")
    contents = build_few_shot_contents(client, exclude_stem=Path(pdf_path).stem)

    print("📤 Uploading new PDF...")
    contents.append(client.files.upload(file=pdf_path))

    print("📋 Loading grading prompt...")
    contents.append(load_grading_prompt())

    print("🤖 Calling Gemini...")
    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=contents,
                config=types.GenerateContentConfig(temperature=0.7),
            )
            raw = response.text.strip()
            if raw.startswith("```"):
                raw = re.sub(r"^```(?:json)?\n?", "", raw)
                raw = re.sub(r"\n?```$", "", raw)

            graded = json.loads(raw)
            print("✅ Validating...")
            validate_graded_output(graded)
            return graded

        except (json.JSONDecodeError, ValueError) as e:
            print(f"  ❌ Attempt {attempt + 1} failed: {e}")
            if attempt == 1:
                raise ValueError(f"Grading failed after 2 attempts: {e}") from e

    return {}  # unreachable, satisfies type checkers


# ── Entry point ──────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python grade_one.py <path/to/pdf>")
        sys.exit(1)

    pdf = sys.argv[1]
    try:
        result = grade_one(pdf)
        out = save_graded_output(result, pdf)
        print(f"\n✨ Done! Saved to: {out}")
    except Exception as e:
        import traceback
        traceback.print_exc()
        sys.exit(1)
