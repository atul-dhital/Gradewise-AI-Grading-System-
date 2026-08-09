"""
extract_one.py
Extracts handwritten marks from a single graded PDF using Gemini.
Sends the PDF + extraction prompt to the model and returns a typed GradedSheet.
"""

import os
from google import genai
from google.genai import types
from dotenv import load_dotenv
from schema import GradedSheet

load_dotenv()


def extract(pdf_path: str) -> GradedSheet | None:
    """
    Upload a graded PDF to Gemini and extract marks into a GradedSheet.

    Args:
        pdf_path: Path to the graded PDF file.

    Returns:
        A GradedSheet object on success, or None on failure.
    """
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    uploaded = client.files.upload(file=pdf_path)

    with open("prompts/extracts.txt", "r", encoding="utf-8") as f:
        prompt = f.read()

    for attempt in range(2):
        print(f"  Attempt {attempt + 1} of 2")
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[uploaded, prompt],
                config=types.GenerateContentConfig(temperature=0.0),
            )
            raw = response.text.strip()
            # Strip markdown fences if Gemini wraps the JSON
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            return GradedSheet.model_validate_json(raw)

        except Exception as e:
            print(f"  Error on attempt {attempt + 1}: {e}")

    return None


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "data/graded_pdfs/A1_Gaurav_Bhattarai_00024065_Cloud Architecture_Report_EC3247.pdf"
    result = extract(path)
    if result:
        print(result.model_dump_json(indent=2))
    else:
        print("Extraction failed.")
