"""
extract_one.py
Extracts handwritten marks from a single graded PDF.
Uses whichever LLM provider is set in .env (LLM_PROVIDER=gemini|ollama).
"""

from pathlib import Path
from dotenv import load_dotenv
from schema import GradedSheet
from llm_client import get_client

load_dotenv()


def extract(pdf_path: str) -> GradedSheet | None:
    """
    Send a graded PDF to the configured LLM and extract marks into a GradedSheet.

    Args:
        pdf_path: Path to the graded PDF file.

    Returns:
        A GradedSheet object on success, or None on failure.
    """
    client = get_client()

    with open("prompts/extracts.txt", "r", encoding="utf-8") as f:
        prompt = f.read()

    for attempt in range(2):
        print(f"  Attempt {attempt + 1} of 2")
        try:
            raw = client.generate(prompt=prompt, pdf_path=pdf_path)
            return GradedSheet.model_validate_json(raw)

        except Exception as e:
            print(f"  Error on attempt {attempt + 1}: {e}")

    return None


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else \
        "data/graded_pdfs/A1_Gaurav_Bhattarai_00024065_Cloud Architecture_Report_EC3247.pdf"
    result = extract(path)
    if result:
        print(result.model_dump_json(indent=2))
    else:
        print("Extraction failed.")
