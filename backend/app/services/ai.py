"""OpenRouter and local embedding integration for thesis report analysis."""

from __future__ import annotations

import os
import json
import logging
import time
from typing import List, Optional, Dict
from pathlib import Path

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    import PyPDF2
except ImportError:
    PyPDF2 = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    SentenceTransformer = None

logger = logging.getLogger(__name__)

OPENROUTER_MODEL = "openrouter/free"
AI_RUNTIME_STATUS = {
    "provider": "openrouter",
    "configured": bool(os.getenv("OPENROUTER_API_KEY")),
    "summary": "not_run",
    "classification": "not_run",
    "similarity": "not_run",
    "jury": "not_run",
    "last_error": None,
}

_embedding_model = None


def _get_embedding_model():
    global _embedding_model
    if _embedding_model is not None:
        return _embedding_model
    if SentenceTransformer is None:
        return None
    try:
        _embedding_model = SentenceTransformer(
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        )
        return _embedding_model
    except Exception as exc:
        AI_RUNTIME_STATUS["last_error"] = str(exc)
        logger.warning("Local embedding model unavailable: %s", exc)
        return None


def _cosine_similarity(text_a: str, text_b: str) -> Optional[float]:
    model = _get_embedding_model()
    if model is None:
        return None
    vectors = model.encode([text_a[:2000], text_b[:2000]])
    left = vectors[0].tolist()
    right = vectors[1].tolist()
    dot_product = sum(a * b for a, b in zip(left, right))
    left_norm = sum(a * a for a in left) ** 0.5
    right_norm = sum(b * b for b in right) ** 0.5
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return max(0.0, min(1.0, dot_product / (left_norm * right_norm)))


def _openrouter_request(model: str, payload: Dict) -> Optional[object]:
    """Call an OpenRouter free chat model through the OpenAI-compatible API."""
    token = os.getenv("OPENROUTER_API_KEY")
    if not token:
        AI_RUNTIME_STATUS["configured"] = False
        AI_RUNTIME_STATUS["last_error"] = "OPENROUTER_API_KEY is not configured"
        return None
    if OpenAI is None:
        AI_RUNTIME_STATUS["last_error"] = "OpenAI client package is not installed"
        logger.warning(AI_RUNTIME_STATUS["last_error"])
        return None

    started_at = time.perf_counter()
    try:
        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=token,
        )
        parameters = payload.get("parameters", {})
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": str(payload.get("inputs", "")),
                }
            ],
            max_tokens=int(parameters.get("max_new_tokens", parameters.get("max_tokens", 180))),
            temperature=float(parameters.get("temperature", 0.2)),
        )
        message = completion.choices[0].message if completion.choices else None
        if hasattr(message, "model_dump"):
            message_data = message.model_dump()
        elif message is not None:
            message_data = {
                "content": getattr(message, "content", None),
                "reasoning": getattr(message, "reasoning", None),
                "reasoning_details": getattr(message, "reasoning_details", None),
            }
        else:
            message_data = {}
        logger.info(
            "OpenRouter model %s completed in %.0f ms",
            model,
            (time.perf_counter() - started_at) * 1000,
        )
        return {"choices": [{"message": message_data}]}
    except Exception as exc:
        detail = str(exc).strip() or exc.__class__.__name__
        AI_RUNTIME_STATUS["last_error"] = detail
        logger.warning("OpenRouter model %s failed: %s", model, detail)
        return None


def _extract_generated_text(result: object) -> str:
    if isinstance(result, list) and result:
        first = result[0]
        if isinstance(first, dict):
            return str(first.get("generated_text") or first.get("text") or "")
    if isinstance(result, dict):
        choices = result.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message")
            if isinstance(message, dict) and message.get("content"):
                return str(message["content"])
            if isinstance(message, dict):
                reasoning_details = message.get("reasoning_details")
                if isinstance(reasoning_details, list):
                    reasoning_text = " ".join(
                        str(detail.get("text", "")).strip()
                        for detail in reasoning_details
                        if isinstance(detail, dict)
                    ).strip()
                    if reasoning_text:
                        return reasoning_text
                if message.get("reasoning"):
                    return str(message["reasoning"])
            if choices[0].get("text"):
                return str(choices[0]["text"])
        if result.get("generated_text"):
            return str(result["generated_text"])
    return ""


def _openrouter_summary(content: str) -> Optional[str]:
    result = _openrouter_request(
        OPENROUTER_MODEL,
        {
            "inputs": (
                "Summarize the following academic thesis report in 3 concise sentences. "
                "Return only the summary.\n\n" + content
            ),
            "parameters": {"max_new_tokens": 600, "temperature": 0.2},
        },
    )
    generated = _extract_generated_text(result)
    if generated:
        generated = generated.strip()
        if "Thinking Process:" in generated:
            marker = "*Draft 2:*"
            if marker in generated:
                generated = generated.split(marker, 1)[1]
            elif "Draft 2:" in generated:
                generated = generated.split("Draft 2:", 1)[1]

            cut_markers = ["Let's count", "Total:", "Check Constraints:"]
            for cut_marker in cut_markers:
                if cut_marker in generated:
                    generated = generated.split(cut_marker, 1)[0]

            cleaned_lines = []
            for line in generated.splitlines():
                line = line.strip()
                if not line or line.startswith("*") and line.endswith("*"):
                    continue
                cleaned_lines.append(line)
            generated = " ".join(cleaned_lines).strip()

            if generated:
                sentences = [
                    sentence.strip()
                    for sentence in generated.replace("?", ".").replace("!", ".").split(".")
                    if len(sentence.strip()) >= 20
                ]
                if len(sentences) > 3:
                    generated = ". ".join(sentences[:3]).strip() + "."
                elif sentences:
                    generated = ". ".join(sentences).strip() + "."

        AI_RUNTIME_STATUS["summary"] = "openrouter"
        AI_RUNTIME_STATUS["last_error"] = None
        return generated.strip()
    if isinstance(result, list) and result and isinstance(result[0], dict):
        summary = result[0].get("summary_text")
        if isinstance(summary, str) and summary.strip():
            AI_RUNTIME_STATUS["summary"] = "openrouter"
            AI_RUNTIME_STATUS["last_error"] = None
            return summary.strip()
    AI_RUNTIME_STATUS["summary"] = "fallback"
    return None


def _openrouter_classification(content: str, domains: List[str]) -> Optional[Dict[str, float]]:
    result = _openrouter_request(
        OPENROUTER_MODEL,
        {
            "inputs": (
                "Classify this thesis into exactly one or more of these domains: "
                + ", ".join(domains)
                + ". Return only valid JSON using domain names as keys and values "
                "between 0 and 1.\n\nThesis:\n"
                + content
            ),
            "parameters": {"max_new_tokens": 300, "temperature": 0.1},
        },
    )
    generated = _extract_generated_text(result)
    if generated:
        try:
            cleaned = generated.strip()
            if "```" in cleaned:
                cleaned = cleaned.split("```")[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
            if not cleaned.lstrip().startswith("{"):
                start = cleaned.find("{")
                end = cleaned.rfind("}")
                if start >= 0 and end > start:
                    cleaned = cleaned[start:end + 1]
            parsed = json.loads(cleaned)
            classified = {
                str(key): float(value)
                for key, value in parsed.items()
                if str(key) in domains
                and isinstance(value, (int, float))
            }
            if classified:
                AI_RUNTIME_STATUS["classification"] = "openrouter"
                AI_RUNTIME_STATUS["last_error"] = None
                return classified
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
    if not isinstance(result, dict):
        return None
    labels = result.get("labels")
    scores = result.get("scores")
    if not isinstance(labels, list) or not isinstance(scores, list):
        AI_RUNTIME_STATUS["classification"] = "fallback"
        return None
    classified = {
        label: round(float(score), 4)
        for label, score in zip(labels, scores)
        if isinstance(label, str) and isinstance(score, (int, float))
    }
    if classified:
        AI_RUNTIME_STATUS["classification"] = "openrouter"
        AI_RUNTIME_STATUS["last_error"] = None
        return classified
    AI_RUNTIME_STATUS["classification"] = "fallback"
    return None


def _extractive_summary(content: str, title: str) -> str:
    """Create an extractive summary when OpenRouter is unavailable."""
    clean_content = " ".join(content.replace("\n", " ").split())
    if not clean_content:
        return f"No readable PDF content is available for '{title}'."

    sentences = [
        sentence.strip()
        for sentence in clean_content.replace("?", ".").replace("!", ".").split(".")
        if len(sentence.strip()) >= 35
    ]
    if not sentences:
        sentences = [clean_content]

    keywords = {
        "objective", "purpose", "method", "methodology", "result",
        "conclusion", "problem", "approach", "analysis", "system",
    }
    ranked = sorted(
        enumerate(sentences),
        key=lambda item: (
            sum(word.lower().strip("(),;:") in keywords for word in item[1].split()),
            len(item[1]),
        ),
        reverse=True,
    )
    selected = [sentences[index] for index, _ in sorted(
        ranked[:3],
        key=lambda item: item[0],
    )]
    return ". ".join(selected).strip() + "."


def extract_pdf_text(pdf_path: str) -> str:
    """Extract text from PDF using multiple methods for best accuracy."""
    text = ""

    # Try pdfplumber first (most accurate)
    if pdfplumber:
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            if text.strip():
                return text.strip()
        except Exception:
            pass

    # Fallback to PyPDF2
    if PyPDF2:
        try:
            with open(pdf_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            if text.strip():
                return text.strip()
        except Exception:
            pass

    return text.strip() or "[Unable to extract text from PDF]"


def summarize(title: str, pdf_path: str | None = None) -> str:
    """Generate an English summary using OpenRouter."""

    # Extract PDF content if path provided
    content = ""
    if pdf_path and Path(pdf_path).exists():
        content = extract_pdf_text(pdf_path)
        # Limit to first 8000 chars to avoid token limits
        if len(content) > 8000:
            content = content[:8000] + "..."

    if not content or content == "[Unable to extract text from PDF]":
        content = f"Title: {title}"

    openrouter_result = _openrouter_summary(content)
    if openrouter_result:
        return openrouter_result

    fallback = _extractive_summary(content, title)
    AI_RUNTIME_STATUS["summary"] = "fallback"
    logger.warning("OpenRouter summary unavailable; using extractive fallback")
    return fallback


def classify_domain(content: str, user_provided_domain: str, pdf_path: str | None = None) -> Dict[str, float]:
    """Classify domain with confidence percentages to verify user input.

    Returns dict like: {'AI': 0.7, 'Mobile': 0.2, 'Security': 0.1}
    """
    domains = ["Web", "AI", "IoT", "Mobile", "Security", "Data Science", "Other"]
    # More realistic fallback: give claimed domain high confidence, but not 100%
    fallback = {user_provided_domain: 0.85, "Other": 0.15}

    # Extract PDF content if available
    full_content = content
    if pdf_path and Path(pdf_path).exists():
        pdf_text = extract_pdf_text(pdf_path)
        if pdf_text and pdf_text != "[Unable to extract text from PDF]":
            full_content = pdf_text[:5000]  # Limit for token efficiency

    openrouter_result = _openrouter_classification(full_content, domains)
    if openrouter_result:
        total = sum(openrouter_result.values())
        if total > 0:
            return {key: round(value / total, 4) for key, value in openrouter_result.items()}

    AI_RUNTIME_STATUS["classification"] = "fallback"
    logger.warning("OpenRouter domain classification unavailable; using claimed domain fallback")
    return fallback


def similarity_score(current_content: str, previous_reports: List[Dict], pdf_path: str | None = None) -> Optional[Dict[str, any]]:
    """Calculate similarity using local embeddings, with Jaccard fallback."""
    if not previous_reports:
        return None

    # Extract current PDF text
    current_text = current_content
    if pdf_path and Path(pdf_path).exists():
        current_text = extract_pdf_text(pdf_path)[:3000]

    if not current_text or len(current_text) < 50:
        return None

    max_embedding_sim = 0.0
    embedding_match = None
    for prev_report in previous_reports[:5]:
        prev_content = prev_report.get('content', prev_report.get('title', ''))
        if not prev_content or len(prev_content) < 50:
            continue
        sim = _cosine_similarity(current_text, prev_content)
        if sim is not None and sim > max_embedding_sim:
            max_embedding_sim = sim
            embedding_match = prev_report.get("id", "Unknown")

    if embedding_match is not None:
        AI_RUNTIME_STATUS["similarity"] = "sentence-transformers"
        return {
            "max_similarity": round(max_embedding_sim, 2),
            "similar_to": embedding_match,
            "method": "sentence-transformers",
        }

    # Fallback: Jaccard similarity with bigrams
    AI_RUNTIME_STATUS["similarity"] = "fallback"
    def get_bigrams(text: str) -> set:
        words = [w.lower() for w in text.split() if len(w) > 2]
        return set(zip(words[:-1], words[1:]))

    current_bigrams = get_bigrams(current_text)
    if not current_bigrams:
        return None

    max_sim = 0.0
    similar_to = None

    for prev_report in previous_reports:
        prev_content = prev_report.get('content', prev_report.get('title', ''))
        prev_bigrams = get_bigrams(prev_content)

        if not prev_bigrams:
            continue

        intersection = len(current_bigrams & prev_bigrams)
        union = len(current_bigrams | prev_bigrams)
        sim = intersection / union if union else 0.0

        if sim > max_sim:
            max_sim = sim
            similar_to = prev_report.get('id', 'Unknown')

    return {
        'max_similarity': round(max_sim, 2),
        'similar_to': similar_to,
        'method': 'jaccard'
    } if max_sim > 0 else None


# Helpers

def _heuristic_domain(text: str, fallback: str = "Other") -> str:
    keywords = {
        "ai": "AI",
        "machine": "AI",
        "deep": "AI",
        "web": "Web",
        "http": "Web",
        "mobile": "Mobile",
        "android": "Mobile",
        "ios": "Mobile",
        "iot": "IoT",
        "sensor": "IoT",
        "security": "Security",
        "encrypt": "Security",
        "data": "Data Science",
        "analytics": "Data Science",
    }
    lower = text.lower()
    for kw, domain in keywords.items():
        if kw in lower:
            return domain
    return fallback


def _normalize_domain(text: str, fallback: str) -> str:
    clean = text.strip().lower()
    mapping = {
        "web": "Web",
        "ai": "AI",
        "ia": "AI",
        "iot": "IoT",
        "mobile": "Mobile",
        "security": "Security",
        "sécurité": "Security",
        "data": "Data Science",
        "data science": "Data Science",
        "autre": "Other",
        "other": "Other",
    }
    return mapping.get(clean, fallback)
