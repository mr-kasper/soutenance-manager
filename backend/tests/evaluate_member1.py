import json
from pathlib import Path

from app.services import ai


def keyword_coverage(summary: str, keywords: list[str]) -> float:
    lowered = summary.lower()
    matched = sum(keyword.lower() in lowered for keyword in keywords)
    return matched / len(keywords) if keywords else 0.0


def cosine_similarity(text_a: str, text_b: str) -> float:
    value = ai._cosine_similarity(text_a, text_b)
    return value if value is not None else 0.0


def main() -> None:
    dataset_path = Path(__file__).with_name("evaluation_data.json")
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    domain_correct = 0
    summary_coverages = []
    for report in dataset["reports"]:
        prediction = ai.classify_domain(report["text"], report["domain"])
        predicted_domain = max(prediction, key=prediction.get)
        if predicted_domain == report["domain"]:
            domain_correct += 1

        summary = ai._extractive_summary(report["text"], report["title"])
        summary_coverages.append(
            keyword_coverage(summary, report["summary_keywords"])
        )

    similarity_errors = []
    for pair in dataset["similarity_pairs"]:
        actual = cosine_similarity(pair["text_a"], pair["text_b"])
        similarity_errors.append(abs(actual - pair["expected"]))

    report = {
        "model": dataset["model"],
        "provider_status": ai.AI_RUNTIME_STATUS.copy(),
        "domain_accuracy": round(domain_correct / len(dataset["reports"]), 4),
        "summary_keyword_coverage": round(
            sum(summary_coverages) / len(summary_coverages),
            4,
        ),
        "similarity_mae": round(
            sum(similarity_errors) / len(similarity_errors),
            4,
        ),
        "sample_count": len(dataset["reports"]),
        "similarity_pair_count": len(dataset["similarity_pairs"]),
    }

    output_path = Path(__file__).with_name("evaluation_report.json")
    output_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
