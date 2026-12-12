"""Variance-based global sensitivity of the order-volume bounds, by parameter and by evidence group.

Outputs (central schedule unless an input varies it):
  Y_cell_min  log10 of the smallest order size at which a relocatable cell qualifies (cap 10^4)
  Y_lic_min   log10 of the smallest order size at which licensed manufacture qualifies (cap 10^4)
  Y_ship      shipment landed cost per girder relative to local supply at 200 girders
Evidence groups follow the evidence plan of the study (product and tooling, repeatability and quality,
host acceptance and schedule, route and transfer, comparable prices).
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from SALib.analyze import sobol
from SALib.sample import sobol as sobol_sample

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model  # noqa: E402

spec = importlib.util.spec_from_file_location("win", Path(__file__).resolve().parent / "05_windows.py")
win = importlib.util.module_from_spec(spec)
spec.loader.exec_module(win)

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
S = model.S
CAP = 1e4

GROUPS = {
    "product and tooling": [("cell", "I_line"), ("cell", "s_site"), ("cell", "reloc"), ("cell", "Q_life"),
                            ("licence", "K_set"), ("package", "K_adapt")],
    "repeatability and quality": [("production", "y_fp"), ("licence", "r_set"), ("shipment", "d_t")],
    "host acceptance and schedule": [("package", "T_appr"), ("licence", "T_qual"), ("package", "T0"), ("package", "r_e")],
    "route and transfer": [("shipment", "f_sea"), ("shipment", "f_land"), ("shipment", "T_transit"), ("shipment", "F_ship"),
                           ("shipment", "k_pack"), ("cell", "T_setup"), ("licence", "T_tool"), ("cell", "F_mob"),
                           ("cell", "m_ov")],
    "comparable prices": [("production", "c_O"), ("production", "c_C"), ("production", "c_H"), ("production", "mu_H"),
                          ("production", "mu_star"), ("production", "rho"), ("shipment", "tau"), ("licence", "F_lic")],
}
PARAMS = [(g, sec, k) for g, items in GROUPS.items() for sec, k in items]


def outputs(x):
    p = win.central(N=200)
    for (g, sec, k), v in zip(PARAMS, x):
        p[k] = float(v)
    p["D"] = p["T0"] + p["N"] / p["r_e"]
    b = win.bounds(p)
    def nmin(mode):
        best = CAP
        for (m, cap, lo, hi) in b:
            if m != mode or not math.isfinite(lo):
                continue
            lo_i = max(16.0, lo)
            if hi >= lo_i:
                best = min(best, lo_i)
        return math.log10(best)
    ship = model.nominal(p, "SHIP", p["L_O"])["landed"] / model.nominal(p, "LOC", 0)["buyer"]
    return nmin("CELL"), nmin("LIC"), ship


def run(problem, base, seed):
    X = sobol_sample.sample(problem, base, calc_second_order=False, seed=seed)
    Y = np.array([outputs(x) for x in X])
    res = {}
    for j, name in enumerate(["Y_cell_min", "Y_lic_min", "Y_ship"]):
        a = sobol.analyze(problem, Y[:, j], calc_second_order=False, seed=seed, print_to_console=False)
        res[name] = a
    return X, Y, res


if __name__ == "__main__":
    names = [k for (_, _, k) in PARAMS]
    bounds_ = [[S[sec][k]["low"], S[sec][k]["high"]] for (_, sec, k) in PARAMS]
    base = 2048
    prob = {"num_vars": len(names), "names": names, "bounds": bounds_}
    X, Y, res = run(prob, base, seed=11)
    rows = []
    for out, a in res.items():
        for i, n in enumerate(names):
            rows.append({"output": out, "parameter": n, "group": PARAMS[i][0], "S1": a["S1"][i], "S1_conf": a["S1_conf"][i],
                         "ST": a["ST"][i], "ST_conf": a["ST_conf"][i]})
    pd.DataFrame(rows).to_csv(RES / "sobol_parameters.csv", index=False)
    probg = dict(prob, groups=[g for (g, _, _) in PARAMS])
    Xg, Yg, resg = run(probg, base, seed=12)
    grows = []
    for out, a in resg.items():
        for i, g in enumerate(a["names"] if "names" in a else list(GROUPS)):
            grows.append({"output": out, "group": g, "S1": a["S1"][i], "S1_conf": a["S1_conf"][i],
                          "ST": a["ST"][i], "ST_conf": a["ST_conf"][i]})
    pd.DataFrame(grows).to_csv(RES / "sobol_groups.csv", index=False)
    summary = {"base_samples": base, "evaluations_parameters": int(len(X)), "evaluations_groups": int(len(Xg)),
               "share_cell_never_qualifies": float(np.mean(Y[:, 0] >= math.log10(CAP) - 1e-9)),
               "share_lic_never_qualifies": float(np.mean(Y[:, 1] >= math.log10(CAP) - 1e-9)),
               "share_ship_below_local": float(np.mean(Y[:, 2] <= 1.0)),
               "median_cell_min": float(10 ** np.median(Y[:, 0])), "median_lic_min": float(10 ** np.median(Y[:, 1]))}
    json.dump(summary, open(RES / "sobol_summary.json", "w"), indent=1)
    print(json.dumps(summary, indent=1))
    df = pd.DataFrame(rows)
    for out in ["Y_cell_min", "Y_lic_min", "Y_ship"]:
        print("==", out)
        print(df[df.output == out].sort_values("ST", ascending=False).head(6)[["parameter", "group", "S1", "ST"]].to_string(index=False))
    print(pd.DataFrame(grows).pivot(index="group", columns="output", values="ST").round(3))
