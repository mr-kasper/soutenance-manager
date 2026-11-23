"""OpenRouter-powered jury recommendation system."""

from typing import List, Dict
import logging
import os
from .ai import _openrouter_request, AI_RUNTIME_STATUS
from .ai import _extract_generated_text
import json

logger = logging.getLogger(__name__)


def suggest_jury_members(
    thesis_title: str,
    thesis_domain: str | Dict,
    available_professors: List[Dict],
    num_suggestions: int = 3
) -> List[Dict]:
    """
    Use OpenRouter to recommend the best jury members based on thesis domain and professor specialties.

    Args:
        thesis_title: Title of the thesis
        thesis_domain: Domain classification (string or dict with confidences)
        available_professors: List of {id, name, specialty} dicts
        num_suggestions: Number of professors to recommend

    Returns:
        List of recommended professors with reasoning
    """
    if not available_professors:
        return []

    # Fallback: simple keyword matching
    fallback_suggestions = _fallback_jury_matching(thesis_domain, available_professors, num_suggestions)

    domain_text = thesis_domain
    if isinstance(thesis_domain, dict):
        domain_text = ", ".join(
            f"{key} ({value * 100:.0f}%)"
            for key, value in sorted(thesis_domain.items(), key=lambda item: item[1], reverse=True)
        )
    model = "openrouter/free"
    specialties = list(dict.fromkeys(
        prof.get("specialty", "General") for prof in available_professors
    ))
    try:
        result = _openrouter_request(model, {
            "inputs": (
                "Recommend professors for this thesis by specialty. "
                "Return only valid JSON with professor names and confidence scores.\n\n"
                f"Thesis: {thesis_title}\nDomain: {domain_text}\n"
                f"Specialties: {', '.join(specialties)}"
            ),
            "parameters": {"max_new_tokens": 180, "temperature": 0.1},
        })
        generated = _extract_generated_text(result)
        parsed = None
        if generated:
            cleaned = generated.strip()
            if "```" in cleaned:
                cleaned = cleaned.split("```")[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
            if not cleaned.lstrip().startswith("{") and not cleaned.lstrip().startswith("["):
                start_object = cleaned.find("{")
                start_array = cleaned.find("[")
                starts = [position for position in (start_object, start_array) if position >= 0]
                if starts:
                    start = min(starts)
                    cleaned = cleaned[start:]
            try:
                parsed = json.loads(cleaned)
            except json.JSONDecodeError:
                parsed = None
        labels = []
        scores = []
        if isinstance(parsed, dict):
            labels = list(parsed.keys())
            scores = [float(parsed[key]) for key in labels]
        elif isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, dict) and item.get("name"):
                    labels.append(item["name"])
                    scores.append(float(item.get("score", item.get("confidence", 0.5))))
        if not labels and generated:
            generated_lower = generated.lower()
            for specialty in specialties:
                if specialty.lower() in generated_lower:
                    labels.append(specialty)
                    scores.append(0.75)
        scored = sorted(zip(labels, scores), key=lambda item: item[1], reverse=True)
        suggestions = []
        live_jury_result = False
        for specialty, score in scored:
            for prof in available_professors:
                if prof.get("specialty", "General") == specialty or specialty.lower() in prof.get("specialty", "").lower():
                    suggestions.append({
                        "professor_id": prof["id"],
                        "name": prof["name"],
                        "reason": f"OpenRouter specialty match: {specialty} ({score:.1%})",
                    })
                    live_jury_result = True
                    break
            if len(suggestions) >= num_suggestions:
                break
        if suggestions:
            AI_RUNTIME_STATUS["jury"] = "openrouter" if live_jury_result else "fallback"
            if live_jury_result:
                AI_RUNTIME_STATUS["last_error"] = None
            return suggestions
        AI_RUNTIME_STATUS["jury"] = "fallback"
        return fallback_suggestions
    except Exception as exc:
        logger.warning("OpenRouter jury recommendation failed: %s", exc)
        return fallback_suggestions


def _fallback_jury_matching(domain, professors: List[Dict], num: int) -> List[Dict]:
    """Simple keyword-based matching as fallback."""
    domain_str = str(domain).lower()

    scored_profs = []
    for prof in professors:
        specialty = prof.get('specialty', '').lower()
        score = 0

        # Simple keyword matching
        keywords = domain_str.split()
        for keyword in keywords:
            if keyword in specialty or specialty in keyword:
                score += 1

        scored_profs.append({
            "professor_id": prof['id'],
            "name": prof['name'],
            "reason": f"Specialty match: {prof.get('specialty', 'General')}",
            "score": score
        })

    # Sort by score and return top N
    scored_profs.sort(key=lambda x: x['score'], reverse=True)
    return [{"professor_id": p["professor_id"], "name": p["name"], "reason": p["reason"]}
            for p in scored_profs[:num]]
