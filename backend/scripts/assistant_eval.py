"""Mesure de l'assistant (phase 14, ADR 018) : `uv run python -m scripts.assistant_eval`.

- Rappel de la recherche dans la doc : part des questions de config/assistant_eval.yaml dont un
  passage d'un document attendu est dans les k premiers résultats. Aucun appel au modèle.
- `--answers` : vraies réponses de chaque modèle gratuit (Groq, clé GROQ_API_KEY du .env) pour
  les mêmes questions. Mesures automatiques : réponse qui cite au moins une source, source citée
  parmi les documents attendus, « je ne trouve pas », temps de réponse. Les réponses sont gardées
  dans le rapport pour une relecture humaine. Appels espacés (8 000 tokens par minute et par
  modèle sur l'offre gratuite).
Écrit reports/assistant_eval.json (règle 5 : le README ne cite que ce fichier).
"""

import argparse
import datetime as dt
import json
import re
import time

import yaml
from dotenv import dotenv_values

from app.core.config import REPO_ROOT, load_rules
from app.services import assistant_service
from app.services.doc_index import DocIndex
from app.services.llm_service import LlmClient, LlmUnavailable

CITATION = re.compile(r"\[(\d+)\]")

KS = (1, 3, 5)


def retrieval(index: DocIndex, questions: list[dict]) -> dict:
    per_question = []
    for item in questions:
        hits = index.search(item["q"], k=max(KS))
        paths = [h.path for h in hits]
        rank = next((i + 1 for i, p in enumerate(paths) if p in item["expected"]), None)
        per_question.append({"question": item["q"], "rank": rank, "top": paths[:3]})
    n = len(per_question)
    recall = {f"recall@{k}": sum(1 for p in per_question if p["rank"] and p["rank"] <= k) / n
              for k in KS}  # fmt: skip
    return {"questions": n, **recall, "per_question": per_question}


def answers(rules, index: DocIndex, questions: list[dict], spacing_s: float) -> dict:
    key = dotenv_values(REPO_ROOT / ".env").get("GROQ_API_KEY")
    state = assistant_service.AssistantState.build(
        LlmClient(rules.assistant, api_key=key), index, rules.assistant
    )
    out = {}
    for model in rules.assistant.models:
        llm = LlmClient(rules.assistant.model_copy(update={"models": [model]}), api_key=key)
        rows = []
        for item in questions:
            found = assistant_service.passages(state, item["q"], rules.assistant)
            row = {"question": item["q"], "answer": None, "seconds": None}
            if found:
                t = time.time()
                try:
                    a = llm.complete(
                        assistant_service.ASK_SYSTEM, assistant_service.ask_prompt(item["q"], found)
                    )
                    row["answer"], row["seconds"] = a.text, round(time.time() - t, 2)
                except LlmUnavailable as exc:
                    row["error"] = str(exc)
                time.sleep(spacing_s)
            cited = {int(n) for n in CITATION.findall(row["answer"] or "")}
            cited_paths = {p["path"] for p in found if p["n"] in cited}
            row["cites_a_source"] = bool(cited & {p["n"] for p in found})
            row["cites_expected_doc"] = bool(cited_paths & set(item["expected"]))
            row["says_not_found"] = "trouve pas" in (row["answer"] or "").lower()
            rows.append(row)
        llm.close()
        n = len(rows)
        answered = [r for r in rows if r["answer"]]
        out[model] = {
            "answered": len(answered),
            "cites_a_source": sum(r["cites_a_source"] for r in rows) / n,
            "cites_expected_doc": sum(r["cites_expected_doc"] for r in rows) / n,
            "says_not_found": sum(r["says_not_found"] for r in rows) / n,
            "median_seconds": sorted(r["seconds"] for r in answered)[len(answered) // 2]
            if answered
            else None,
            "rows": rows,
        }
        m = out[model]
        print(
            f"{model} : réponses {len(answered)}/{n}, cite une source {m['cites_a_source']:.2f}, "
            f"cite un doc attendu {m['cites_expected_doc']:.2f}, "
            f"« ne trouve pas » {m['says_not_found']:.2f}, médiane {m['median_seconds']} s"
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--answers", action="store_true", help="vraies réponses (Groq, gratuit)")
    parser.add_argument("--spacing", type=float, default=25.0, help="secondes entre deux appels")
    args = parser.parse_args()
    rules = load_rules(REPO_ROOT / "config" / "settings.yaml")
    index = DocIndex.load(REPO_ROOT, rules.assistant.doc_sources)
    questions = yaml.safe_load((REPO_ROOT / "config" / "assistant_eval.yaml").read_text())
    report = {
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "index": {"chunks": len(index.chunks), "files": len({c.path for c in index.chunks})},
        "retrieval": retrieval(index, questions["questions"]),
    }
    if args.answers:
        report["answers"] = answers(rules, index, questions["questions"], args.spacing)
    out = REPO_ROOT / "reports" / "assistant_eval.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    r = report["retrieval"]
    print(f"{out} : {r['questions']} questions, rappel@1 {r['recall@1']:.2f}, "
          f"@3 {r['recall@3']:.2f}, @5 {r['recall@5']:.2f}")  # fmt: skip
    for p in r["per_question"]:
        if not p["rank"] or p["rank"] > 3:
            print(f"  raté (rang {p['rank']}) : {p['question']} -> {p['top']}")


if __name__ == "__main__":
    main()
