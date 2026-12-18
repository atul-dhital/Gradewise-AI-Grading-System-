# CopyCheck

AI-assisted assignment grading pipeline for EC3247 (Cloud Architecture).
Learns the human marker's grading pattern from past graded PDFs, then uses
that pattern to automatically grade new student submissions.

---

## How it works

```
Your graded PDFs  →  extract marks  →  compute marker profile  →  AI grades new PDFs  →  finalized PDF
```

1. **Extract** — reads your handwritten marks from already-graded PDFs into structured JSON
2. **Analyze** — computes your grading pattern (mean %, std dev per criterion) and writes it into the grading prompt
3. **Grade** — AI grades new submissions by replicating your style using few-shot examples + your marker profile
4. **Finalize** — fills the AI marks into the cover page and marking scheme of each PDF, stamps a tick on every content page

---

## Folder structure

```
CopyCheck/
├── data/
│   ├── graded_pdfs/       ← your reference copies with handwritten marks
│   ├── extracted/         ← JSON files extracted from graded_pdfs
│   ├── ungraded_pdfs/     ← NEW student submissions to grade  ← PUT FILES HERE
│   ├── ai_graded/         ← AI-generated grade JSONs
│   └── finalized_pdfs/    ← final output PDFs with marks filled in
├── prompts/
│   ├── extracts.txt       ← prompt for extracting marks from PDFs
│   └── grade.txt          ← grading rubric + marker profile (auto-updated)
├── src/
│   ├── schema.py          ← Pydantic data model
│   ├── extract_one.py     ← extract marks from a single PDF
│   ├── extract_all.py     ← batch extract all graded PDFs
│   ├── analyze.py         ← compute marker profile + update grade.txt
│   ├── grade_one.py       ← AI grade a single PDF
│   ├── grade_all.py       ← AI grade all PDFs in ungraded_pdfs/
│   └── finalize_pdf.py    ← fill marks into PDF + stamp tick
├── tick.png               ← red tick image stamped on content pages
├── .env                   ← GEMINI_API_KEY goes here
└── requirements.txt
```

---

## Setup

**1. Create and activate the virtual environment**

```cmd
python -m venv .venv
.venv\Scripts\activate
```

**2. Install dependencies**

```cmd
pip install -r requirements.txt
```

**3. Set your API key and provider**

Add the following to the `.env` file:

```
# Choose provider: 'gemini' or 'ollama'
LLM_PROVIDER=gemini

# Gemini (required if using Gemini)
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.5-flash

# Ollama (required if using Ollama — must have Ollama running locally)
OLLAMA_MODEL=qwen2.5-coder:7b
OLLAMA_URL=http://localhost:11434
```

To switch between Gemini and your local Ollama model, just change `LLM_PROVIDER` — no code changes needed.

---

## Running the pipeline

All commands must be run from the project root (`d:\Projects\CopyCheck`), not from inside `src/`.

### Step 1 — Extract marks from your graded reference PDFs

Place your already-graded PDFs (with handwritten marks) in `data/graded_pdfs/`, then run:

```cmd
python src\extract_all.py
```

Extracts per-criterion marks into `data/extracted/`. Skips PDFs already processed.

---

### Step 2 — Update the marker profile

```cmd
python src\analyze.py
```

Reads all extracted JSONs, computes your grading pattern (harshness/leniency per criterion,
score distribution, rounding habits), and automatically updates the `MARKER PROFILE` section
in `prompts/grade.txt`. Re-run this whenever you add more graded PDFs.

---

### Step 3 — Grade new submissions

Place the ungraded student PDFs in `data/ungraded_pdfs/`, then run:

```cmd
python src\grade_all.py
```

The AI grades each PDF by:
- Using your marker profile from `grade.txt`
- Selecting 3 diverse few-shot examples (low / mid / high scorer) from `data/extracted/`
- Replicating your marking style, not its own judgment

Results saved to `data/ai_graded/` as JSON. Skips PDFs already graded.

---

### Step 4 — Produce finalized PDFs

```cmd
python src\finalize_pdf.py
```

For each PDF in `data/ungraded_pdfs/` that has a matching JSON in `data/ai_graded/`:
- Fills lecturer's comment, total marks, and signature (Anupam) on the cover page in red
- Fills per-criterion marks into the marking scheme table on the last page in red
- Stamps a red tick (centred) on every content page, skipping cover and marking scheme

Output saved to `data/finalized_pdfs/`.

---

## Grading a single file

```cmd
python src\grade_one.py "data\ungraded_pdfs\StudentName.pdf"
python src\finalize_pdf.py "data\ungraded_pdfs\StudentName.pdf"
```

---

## Notes

- The few-shot examples are selected dynamically — the AI always sees a low, mid, and high scorer from your extracted data. The more PDFs you extract, the better the selection.
- The marker profile in `grade.txt` is only as good as the extracted data. Run `extract_all.py` fully before `analyze.py` for the most accurate stats.
- PDFs must have a marking scheme table on the last page and a standard cover page for `finalize_pdf.py` to work correctly.

**Last Updated:** 2026-12-18
