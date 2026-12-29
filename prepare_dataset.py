"""Download SciQ, clean it and save its official train/validation/test splits."""
import os
import pandas as pd
from datasets import load_dataset

os.makedirs("data", exist_ok=True)
seen = set()
# test first, so a duplicate question can never leak from test into train
for split, ds in sorted(load_dataset("allenai/sciq").items(), key=lambda x: x[0] == "train"):
    df = ds.to_pandas().apply(lambda c: c.str.strip())
    df = df[(df.question != "") & (df.correct_answer != "")]
    cols = ["correct_answer", "distractor1", "distractor2", "distractor3"]
    df = df[df[cols].apply(lambda r: len(set(r.str.lower())) == 4, axis=1)]
    df = df[~df.question.str.lower().isin(seen)].drop_duplicates("question")
    seen |= set(df.question.str.lower())
    df.to_csv(f"data/sciq_{split}.csv", index=False)
    print(split, len(df), "rows,", (df.support != "").sum(), "with support text")
