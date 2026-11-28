"""Evaluate candidate<->job matching against HUMAN labels. Use this with real, recruiter-labelled data.

Input CSV columns:  job_id, job_title, job_required_skills, candidate_id, candidate_skills, candidate_years, label
  - *_skills are ';'-separated;  label is a human relevance grade (0 = poor ... 3 = excellent).
Reports, per job and averaged: NDCG@k, precision@k (label>=2 counts as relevant) and Spearman correlation between the
system's score and the human label. Also reports how many jobs/candidates the data covers: with only a handful of
labelled pairs the numbers are NOT trustworthy -- the script says so.

Usage: python scripts/evaluate_ranking.py labels.csv [--k 5]
       python scripts/evaluate_ranking.py --demo      # tiny SYNTHETIC file, only proves the harness runs
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from app.services.matching_service import calculate_match

MIN_PAIRS_FOR_CONFIDENCE = 200


def dcg(labels):
    return sum((2 ** l - 1) / math.log2(i + 2) for i, l in enumerate(labels))


def ndcg_at_k(ranked_labels, k):
    ideal = dcg(sorted(ranked_labels, reverse=True)[:k])
    return dcg(ranked_labels[:k]) / ideal if ideal > 0 else float("nan")


def evaluate(df: pd.DataFrame, k: int) -> dict:
    rows, scores = [], []
    for job_id, g in df.groupby("job_id"):
        job = {"title": g.iloc[0].get("job_title", ""), "required_skills": [s for s in str(g.iloc[0]["job_required_skills"]).split(";") if s]}
        sc = []
        for _, r in g.iterrows():
            cand = {"skills": [s for s in str(r["candidate_skills"]).split(";") if s], "experience_years": float(r.get("candidate_years", 0) or 0), "education": [], "location": None}
            sc.append(calculate_match(cand, job)["match_score"])
        g = g.assign(score=sc).sort_values("score", ascending=False)
        labels = g["label"].tolist()
        rel = [1 if l >= 2 else 0 for l in labels]
        rows.append({"job_id": job_id, "n": len(g), "ndcg": ndcg_at_k(labels, k), "precision": sum(rel[:k]) / min(k, len(rel))})
        scores.append(g[["score", "label"]])
    allp = pd.concat(scores)
    spearman = allp["score"].corr(allp["label"], method="spearman")
    res = pd.DataFrame(rows)
    return {"jobs": len(res), "pairs": len(allp), f"ndcg@{k}": res["ndcg"].mean(), f"precision@{k}": res["precision"].mean(), "spearman": spearman}


def demo_frame() -> pd.DataFrame:
    return pd.DataFrame([
        ("j1", "Java Dev", "Java;Spring Boot;SQL", "a", "Java;Spring Boot;SQL;Docker", 4, 3),
        ("j1", "Java Dev", "Java;Spring Boot;SQL", "b", "Java;SQL", 2, 2),
        ("j1", "Java Dev", "Java;Spring Boot;SQL", "c", "Photoshop;Figma", 5, 0),
        ("j2", "Data Analyst", "Python;SQL;Tableau", "d", "Python;SQL;Tableau", 3, 3),
        ("j2", "Data Analyst", "Python;SQL;Tableau", "e", "Java;Spring Boot", 6, 0),
        ("j2", "Data Analyst", "Python;SQL;Tableau", "f", "Python", 1, 1),
    ], columns=["job_id", "job_title", "job_required_skills", "candidate_id", "candidate_skills", "candidate_years", "label"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if a.demo:
        df = demo_frame()
        print("DEMO MODE: 6 hand-made synthetic pairs. This only proves the harness runs; it says nothing about real quality.\n")
    elif a.csv:
        df = pd.read_csv(a.csv)
    else:
        ap.error("give a CSV or --demo")
    res = evaluate(df, a.k)
    for k, v in res.items():
        print(f"{k:>14}: {v:.3f}" if isinstance(v, float) else f"{k:>14}: {v}")
    if res["pairs"] < MIN_PAIRS_FOR_CONFIDENCE:
        print(f"\nWARNING: only {res['pairs']} labelled pairs (< {MIN_PAIRS_FOR_CONFIDENCE}); treat these numbers as indicative, not as evidence of quality.")


if __name__ == "__main__":
    main()
