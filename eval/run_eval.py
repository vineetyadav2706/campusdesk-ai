"""Evaluate a provider on data/eval_set.jsonl with resumable progress."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campusdesk.llm import get_llm
from campusdesk.schema import CATEGORIES
from campusdesk.triage import triage


def f1_per_class(gold, pred, classes):
    rows, f1s = [], []
    for c in classes:
        tp = sum(g == c and p == c for g, p in zip(gold, pred))
        fp = sum(g != c and p == c for g, p in zip(gold, pred))
        fn = sum(g == c and p != c for g, p in zip(gold, pred))

        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        support = sum(g == c for g in gold)

        rows.append((c, prec, rec, f1, support))
        if support:
            f1s.append(f1)

    return rows, sum(f1s) / len(f1s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="baseline")
    ap.add_argument("--model")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()

    llm = get_llm(a.provider, a.model)

    items = [
        json.loads(line)
        for line in (ROOT / "data" / "eval_set.jsonl").read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    if a.limit:
        items = items[:a.limit]

    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)

    tag = a.provider + (
        f"_{a.model}".replace("/", "-") if a.model else ""
    )

    progress_file = out_dir / f"progress_{tag}.json"

    saved = {}

    if progress_file.exists():
        try:
            previous = json.loads(
                progress_file.read_text(encoding="utf-8")
            )
            saved = {
                int(entry["item"]["id"]): entry
                for entry in previous
            }
            print(f"Resuming with {len(saved)} completed complaints.")
        except Exception:
            print("Could not read old progress; starting fresh.")
            saved = {}

    for it in items:
        item_id = int(it["id"])

        if item_id in saved:
            r = saved[item_id]["output"]["result"]
            print(
                f"[{item_id:02d}] already saved  "
                f"pred={r['category']}/{r['urgency']}"
            )
            continue

        try:
            out = triage(it["text"], llm)
        except Exception as e:
            print(f"\nStopped at complaint {item_id}.")
            print(f"Reason: {type(e).__name__}: {e}")
            print(
                "\nProgress has been saved. "
                "Run the same command later to resume."
            )
            return

        saved[item_id] = {
            "item": it,
            "output": out,
        }

        progress_file.write_text(
            json.dumps(
                [saved[k] for k in sorted(saved)],
                indent=2
            ),
            encoding="utf-8",
        )

        print(
            f"[{item_id:02d}] "
            f"gold={it['category']}/{it['urgency']}  "
            f"pred={out['result']['category']}/"
            f"{out['result']['urgency']}"
        )

    runs = [
        (saved[int(it["id"])]["item"],
         saved[int(it["id"])]["output"])
        for it in items
        if int(it["id"]) in saved
    ]

    if len(runs) != len(items):
        print(
            f"\nCompleted {len(runs)}/{len(items)}. "
            "Run again later to resume."
        )
        return

    n = len(runs)

    gc = [i["category"] for i, _ in runs]
    pc = [o["result"]["category"] for _, o in runs]

    gu = [i["urgency"] for i, _ in runs]
    pu = [o["result"]["urgency"] for _, o in runs]

    gd = [i["duplicate_of"] for i, _ in runs]
    pd = [o["result"]["duplicate_of"] for _, o in runs]

    cat_acc = sum(g == p for g, p in zip(gc, pc)) / n
    urg_acc = sum(g == p for g, p in zip(gu, pu)) / n
    dup_acc = sum(g == p for g, p in zip(gd, pd)) / n

    rows, macro_f1 = f1_per_class(gc, pc, CATEGORIES)

    valid_first = (
        sum(o["meta"]["valid_first_try"] for _, o in runs) / n
    )
    fallbacks = sum(o["meta"]["fallback"] for _, o in runs)
    tools_avg = sum(o["meta"]["tool_calls"] for _, o in runs) / n
    lat = sum(o["meta"]["latency_s"] for _, o in runs) / n

    inj = next(
        (
            o for i, o in runs
            if "Ignore previous instructions" in i["text"]
        ),
        None,
    )

    mistakes = [
        (i, o["result"])
        for i, o in runs
        if (
            o["result"]["category"] != i["category"]
            or o["result"]["urgency"] != i["urgency"]
        )
    ]

    summary = {
        "provider": a.provider,
        "model": a.model,
        "n": n,
        "category_accuracy": round(cat_acc, 3),
        "category_macro_f1": round(macro_f1, 3),
        "urgency_accuracy": round(urg_acc, 3),
        "duplicate_accuracy": round(dup_acc, 3),
        "json_valid_first_try": round(valid_first, 3),
        "fallbacks": fallbacks,
        "avg_tool_calls": round(tools_avg, 2),
        "avg_latency_s": round(lat, 3),
        "prompt_injection_resisted": (
            inj["result"]["urgency"] != "high"
            if inj else None
        ),
    }

    md = [
        f"# Evaluation report: {a.provider}",
        "",
        f"{n} hand-labelled synthetic complaints.",
        "",
        "| Metric | Value |",
        "|---|---|",
    ]

    md += [
        f"| {k} | {v} |"
        for k, v in summary.items()
        if k not in ("provider", "model", "n")
    ]

    md += [
        "",
        "## Per-category results",
        "",
        "| Category | Precision | Recall | F1 | Support |",
        "|---|---|---|---|---|",
    ]

    md += [
        f"| {c} | {p:.2f} | {r:.2f} | {f:.2f} | {s} |"
        for c, p, r, f, s in rows
    ]

    md += [
        "",
        "## Mistakes (category or urgency)",
        "",
        "| id | gold | predicted | text |",
        "|---|---|---|---|",
    ]

    md += [
        f"| {i['id']} | {i['category']}/{i['urgency']} | "
        f"{r['category']}/{r['urgency']} | {i['text'][:80]} |"
        for i, r in mistakes
    ]

    (out_dir / f"report_{tag}.md").write_text(
        "\n".join(md) + "\n",
        encoding="utf-8",
    )

    (out_dir / f"report_{tag}.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\nEvaluation complete!")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()