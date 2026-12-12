"""Score the decision rules on generated tenders.

usage: python 04_compare.py --split validation|test [--n N] [--betas 0,0.1,0.2] [--frozen-beta B] [--out FILE]

validation: development seeds 1..n; every proposed variant (one per beta) and the four rivals.
test:       test seeds 100001..100000+n; the frozen proposed design and the four rivals, scored under the
            base truth (main metrics) and the stress truth (secondary metrics) on the same tenders.
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
R = model.S["evaluation"]["realisations"]
RIVALS = ["factory_price", "factory_only", "landed_cost", "breakeven", "tco"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["validation", "test", "smoke"])
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--betas", default="0,0.1,0.2")
    ap.add_argument("--frozen", default=None, help='JSON of the frozen design, e.g. {"beta": 0.1}')
    ap.add_argument("--batch2", action="store_true")
    ap.add_argument("--variants", default=None, help='JSON {name: kwargs of model.choose, with "rule"}')
    ap.add_argument("--seed-start", type=int, default=None, help="first tender seed (default 1, test 100001)")
    ap.add_argument("--stress", action="store_true", help="also score the stress truth on a validation split")
    ap.add_argument("--tag", default=None, help="suffix of the per-unit file")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    dev = [model.sample_instance(s) for s in range(1, 1001)]
    breakeven = model.make_breakeven(dev)
    json.dump(breakeven.table, open(RES / "breakeven_rule.json", "w"))

    if a.split in ("validation", "smoke"):
        start = a.seed_start or 1
        seeds = list(range(start, start + a.n))
        variants = {f"proposed_b{int(round(100 * float(b))):02d}": {"beta": float(b)} for b in a.betas.split(",")}
        if a.batch2:
            variants = {"proposed_b10_m50": {"beta": 0.10, "margin_frac": 0.5},
                        "proposed_b10_tol": {"beta": 0.10, "slack": model.LATE_TOL},
                        "proposed_b10_cheap": {"beta": 0.10, "size_rule": "cheapest"}}
        if a.variants:
            variants = json.loads(a.variants)
        truths = [("base", False)] + ([("stress", True)] if a.stress else [])
    else:
        start = a.seed_start or 100001
        seeds = list(range(start, start + a.n))
        variants = {"proposed": json.loads(a.frozen)}
        truths = [("base", False), ("stress", True)]

    rows, picks, oracle = [], Counter(), Counter()
    per_unit = []
    for s in seeds:
        p = model.sample_instance(s)
        choices = {name: model.choose(kw.get("rule", "proposed"), p, **{k: v for k, v in kw.items() if k != "rule"})
                   for name, kw in variants.items()}
        for r in RIVALS:
            choices[r] = model.choose(r, p, breakeven=breakeven)
        for tname, stress in truths:
            res = model.score(p, choices, R, seed=s + 7_000_000 + (13 if stress else 0), stress=stress)
            suffix = "" if tname == "base" else "_stress"
            for rule in choices:
                rows.append({"split": "test" if a.split == "test" else "validation", "metric": "regret" + suffix,
                             "method": rule, "unit": f"T{s}", "seed": "", "value": res[rule]["regret"]})
                rows.append({"split": "test" if a.split == "test" else "validation", "metric": "failure" + suffix,
                             "method": rule, "unit": f"T{s}", "seed": "", "value": res[rule]["failure"]})
                if tname == "base":
                    picks[(rule, res[rule]["mode"])] += 1
            if tname == "base":
                for m, v in res["_oracle_mode_share"].items():
                    oracle[m] += v
                per_unit.append({"unit": f"T{s}", "N": p["N"], "D": p["D"], "corridor_ok": p["corridor_ok"],
                                 "envelope_ok": p["envelope_ok"],
                                 **{f"{r}_mode": res[r]["mode"] for r in choices},
                                 **{f"{r}_regret": res[r]["regret"] for r in choices},
                                 **{f"{r}_failure": res[r]["failure"] for r in choices},
                                 **{f"oracle_{m}": v for m, v in res["_oracle_mode_share"].items()}})

    out = Path(a.out) if a.out else RES / f"scores_{a.split}.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["split", "metric", "method", "unit", "seed", "value"])
        w.writeheader(); w.writerows(rows)
    with (RES / f"per_unit_{a.split}{'_' + a.tag if a.tag else ''}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(per_unit[0].keys()))
        w.writeheader(); w.writerows(per_unit)

    rules = list(variants) + RIVALS
    print(f"split={a.split} tenders={len(seeds)} realisations={R}")
    print("oracle mode share:", {m: round(oracle[m] / len(seeds), 3) for m in model.MODES})
    for rule in rules:
        reg = np.mean([r["value"] for r in rows if r["method"] == rule and r["metric"] == "regret"])
        fa = np.mean([r["value"] for r in rows if r["method"] == rule and r["metric"] == "failure"])
        mix = {m: picks[(rule, m)] for m in model.MODES}
        line = f"{rule:18s} regret {reg:7.3f}  failure {fa:7.3f}  picks {mix}"
        if len(truths) > 1:
            rs = np.mean([r["value"] for r in rows if r["method"] == rule and r["metric"] == "regret_stress"])
            fs = np.mean([r["value"] for r in rows if r["method"] == rule and r["metric"] == "failure_stress"])
            line += f"  | stress regret {rs:7.3f} failure {fs:7.3f}"
        print(line)


if __name__ == "__main__":
    main()
