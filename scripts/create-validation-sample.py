#!/usr/bin/env python3
"""Create a reproducible manual-validation sample of 50 question records."""
import argparse
import csv
import json
import random
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/processed/questions.jsonl")
    parser.add_argument("--output", default="data/processed/validation_sample_50_questions.csv")
    parser.add_argument("--seed", type=int, default=20261206)
    args = parser.parse_args()

    records = []
    with Path(args.input).open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                record = json.loads(line)
                if record.get("record_type") == "question":
                    records.append(record)
    if len(records) < 50:
        raise SystemExit(f"São necessárias 50 questões; encontradas {len(records)}.")
    rng = random.Random(args.seed)
    selected = rng.sample(records, 50)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = ["id", "year", "course", "document_type", "question_type", "source_file", "page_start", "text", "semantic_correct", "segmentation_correct", "notes"]
    with output.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for record in selected:
            row = {key: record.get(key) for key in fields if key in record}
            row["semantic_correct"] = ""
            row["segmentation_correct"] = ""
            row["notes"] = ""
            writer.writerow(row)
    print(f"Amostra criada: {output} ({len(selected)} questões; seed={args.seed})")
    print("Preencha manualmente semantic_correct, segmentation_correct e notes após inspeção do PDF de origem.")


if __name__ == "__main__":
    main()
