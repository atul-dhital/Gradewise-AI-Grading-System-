"""
llm_client.py
Unified LLM interface supporting Gemini and Ollama.
Switch providers by setting LLM_PROVIDER in .env:
    LLM_PROVIDER=gemini   (default, uses GEMINI_API_KEY)
    LLM_PROVIDER=ollama   (local, uses OLLAMA_MODEL + OLLAMA_URL)

Usage:
    from llm_client import get_client
    client = get_client()
    response = client.generate(prompt="...", pdf_path="file.pdf")
"""

import os
import re
import json
import base64
from abc import ABC, abstractmethod
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


# ── Abstract base ────────────────────────────────────────────────

class LLMClient(ABC):
    """Common interface for all LLM providers."""

    @abstractmethod
    def generate(self, prompt: str, pdf_path: str | None = None) -> str:
        """
        Send a prompt (+ optional PDF) to the model and return raw text.

        Args:
            prompt:   The text prompt / instruction.
            pdf_path: Optional path to a PDF file to include as context.

        Returns:
            Raw string response from the model.
        """

    @staticmethod
    def strip_fences(text: str) -> str:
        """Remove markdown code fences from a response if present."""
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\n?", "", text)
            text = re.sub(r"\n?```$", "", text)
        return text.strip()


# ── Gemini ───────────────────────────────────────────────────────

class GeminiClient(LLMClient):
    """
    Wraps Google Gemini via the google-genai SDK.
    PDFs are uploaded directly — Gemini reads them natively.
    """

    def __init__(self):
        from google import genai
        from google.genai import types as genai_types

        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise EnvironmentError("GEMINI_API_KEY not set in .env")

        self._genai       = genai
        self._types       = genai_types
        self._client      = genai.Client(api_key=api_key)
        self._model       = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self._temperature = float(os.getenv("GEMINI_TEMPERATURE", "0.0"))

    def generate(self, prompt: str, pdf_path: str | None = None) -> str:
        contents = []

        if pdf_path:
            uploaded = self._client.files.upload(file=pdf_path)
            contents.append(uploaded)

        contents.append(prompt)

        response = self._client.models.generate_content(
            model=self._model,
            contents=contents,
            config=self._types.GenerateContentConfig(
                temperature=self._temperature
            ),
        )
        return self.strip_fences(response.text)

    def generate_with_examples(
        self,
        examples: list[dict],   # [{"pdf": ..., "json": ...}, ...]
        new_pdf_path: str,
        prompt: str,
    ) -> str:
        """
        Few-shot grading call: uploads example PDFs paired with their
        graded JSONs, then the new PDF, then the grading prompt.
        """
        contents = []

        for ex in examples:
            uploaded = self._client.files.upload(file=ex["pdf"])
            contents.append(uploaded)
            contents.append("This copy was graded as:")
            with open(ex["json"], "r", encoding="utf-8") as f:
                contents.append(json.dumps(json.load(f), indent=2))

        contents.append(self._client.files.upload(file=new_pdf_path))
        contents.append(prompt)

        response = self._client.models.generate_content(
            model=self._model,
            contents=contents,
            config=self._types.GenerateContentConfig(
                temperature=float(os.getenv("GEMINI_TEMPERATURE", "0.7"))
            ),
        )
        return self.strip_fences(response.text)


# ── Ollama ───────────────────────────────────────────────────────

class OllamaClient(LLMClient):
    """
    Wraps a local Ollama instance via its HTTP API.
    Since Ollama text models can't read PDFs directly, PDFs are
    converted to text using PyMuPDF before being sent.
    """

    def __init__(self):
        import httpx

        self._http        = httpx
        self._model       = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
        self._base_url    = os.getenv("OLLAMA_URL", "http://localhost:11434")
        self._temperature = float(os.getenv("OLLAMA_TEMPERATURE", "0.0"))

    @staticmethod
    def _pdf_to_text(pdf_path: str) -> str:
        """Extract all text from a PDF using PyMuPDF."""
        try:
            import fitz
            doc  = fitz.open(pdf_path)
            text = "\n\n".join(page.get_text() for page in doc)
            doc.close()
            return text.strip()
        except Exception as e:
            raise RuntimeError(f"Failed to extract text from PDF: {e}") from e

    def generate(self, prompt: str, pdf_path: str | None = None) -> str:
        full_prompt = prompt

        if pdf_path:
            pdf_text   = self._pdf_to_text(pdf_path)
            full_prompt = (
                f"The following is the text content of a student PDF submission:\n\n"
                f"<pdf_content>\n{pdf_text}\n</pdf_content>\n\n"
                f"{prompt}"
            )

        response = self._http.post(
            f"{self._base_url}/api/generate",
            json={
                "model":  self._model,
                "prompt": full_prompt,
                "stream": False,
                "options": {"temperature": self._temperature},
            },
            timeout=300,
        )
        response.raise_for_status()
        return self.strip_fences(response.json()["response"])

    def generate_with_examples(
        self,
        examples: list[dict],
        new_pdf_path: str,
        prompt: str,
    ) -> str:
        """
        Few-shot grading: inlines example PDF texts + their JSON grades
        into the prompt, followed by the new PDF text.
        Boundaries are made very explicit to prevent context contamination.
        """
        parts = []

        parts.append(
            "IMPORTANT: You are about to see several EXAMPLE submissions that were "
            "already graded. Study the grading style only. Do NOT use the student "
            "names, IDs, or scores from these examples in your output.\n"
        )

        for i, ex in enumerate(examples, 1):
            pdf_text = self._pdf_to_text(ex["pdf"])
            with open(ex["json"], "r", encoding="utf-8") as f:
                graded_json = json.dumps(json.load(f), indent=2)

            parts.append(
                f"════════════════════════════════════════\n"
                f"EXAMPLE {i} — already graded, for style reference ONLY\n"
                f"════════════════════════════════════════\n"
                f"<example_pdf_{i}>\n{pdf_text}\n</example_pdf_{i}>\n\n"
                f"Human marker graded this example as:\n"
                f"<example_grade_{i}>\n{graded_json}\n</example_grade_{i}>"
            )

        new_pdf_text = self._pdf_to_text(new_pdf_path)
        # Extract student info from filename as a hint to anchor the model
        stem = Path(new_pdf_path).stem

        parts.append(
            f"════════════════════════════════════════\n"
            f"NEW SUBMISSION — THIS IS WHAT YOU MUST GRADE\n"
            f"Source file: {stem}\n"
            f"════════════════════════════════════════\n"
            f"<new_submission>\n{new_pdf_text}\n</new_submission>\n\n"
            f"Grade ONLY the above NEW SUBMISSION. "
            f"Extract the student name and ID from the new submission content above, "
            f"not from the examples."
        )

        full_prompt = "\n\n".join(parts) + "\n\n" + prompt

        response = self._http.post(
            f"{self._base_url}/api/generate",
            json={
                "model":  self._model,
                "prompt": full_prompt,
                "stream": False,
                "options": {
                    "temperature": float(os.getenv("OLLAMA_TEMPERATURE", "0.7"))
                },
            },
            timeout=300,
        )
        response.raise_for_status()
        return self.strip_fences(response.json()["response"])


# ── Factory ──────────────────────────────────────────────────────

def get_client() -> LLMClient:
    """
    Return the appropriate LLM client based on LLM_PROVIDER in .env.
    Defaults to Gemini if not set.
    """
    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()

    if provider == "gemini":
        print(f"  🔷 Using Gemini ({os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')})")
        return GeminiClient()
    elif provider == "ollama":
        model = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
        print(f"  🦙 Using Ollama ({model})")
        return OllamaClient()
    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER '{provider}'. Must be 'gemini' or 'ollama'."
        )
