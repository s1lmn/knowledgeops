"""Re-evaluate the independent questions on a clean DB. This replay is not blind."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--second", action="store_true", help="Replay the 18-question second round")
    dataset = Path("docs/review-questions.json" if parser.parse_args().second else "docs/independent-questions.json")
    questions = json.loads(dataset.read_text())
    cases = []
    with tempfile.TemporaryDirectory() as root:
        os.environ["KNOWLEDGE_DB"] = str(Path(root) / "control.sqlite")
        from ko import core
        core.seed()
        for question, slug, fact in questions:
            answer = core.answer(question, "guest")
            hit = next(iter(answer["citations"]), {})
            ok = (
                answer["retrieval_status"] == "grounded"
                and hit.get("slug") == slug
                and fact in hit["body"]
                and fact in answer["answer"]
                if slug else
                answer["retrieval_status"] == "refused" and not answer["citations"]
            )
            cases.append(dict(
                question=question, expected_source=slug, expected_fact=fact, top_source=hit.get("slug"),
                result=answer["retrieval_status"], excerpt=hit.get("body"), ok=ok,
            ))
    def sha(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    print(json.dumps(dict(
        protocol="Replay after inspecting errors. Synthetic guest, not a held-out result.",
        dataset_sha256=sha(dataset), seed_sha256=sha("ko/seed.py"), core_sha256=sha("ko/core.py"),
        refusals=sum(x["ok"] for x in cases if not x["expected_source"]),
        positives=sum(x["ok"] for x in cases if x["expected_source"]), cases=cases,
    ), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
