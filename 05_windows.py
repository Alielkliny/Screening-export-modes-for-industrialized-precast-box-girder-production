"""Order-volume windows of each export mode, closed-form bounds, a check against the model, and the worked examples.

Central dossier: every declared range at its midpoint, corridor feasible, spans inside the tooling envelope.
A mode qualifies for order size N when (i) its buyer installed cost per girder does not exceed local supply,
(ii) its buffered bid-time completion meets the deadline D = T0 + N / r_e, (iii) the exporter margin is met.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
S = model.S
_plan = json.load(open(ROOT / "study_plan.json"))["description"]
BETA = _plan["first_attempt"]["frozen_design"]["beta"]      # schedule buffer of the closed-form windows (first design)
LAM = _plan["frozen_design"]["lam"]                          # failure penalty of the risk-aware screening (second design)
BID_SEED = 9_000_000                                        # one set of bid-time draws for every central-dossier point


def mid(sec, k):
    d = S[sec][k]
    return d["value"] if "value" in d else 0.5 * (d["low"] + d["high"])


def central(N=500, r_e=None, T0=None):
    p = {"seed": 0, "N": int(N)}
    for sec in ("package", "shipment", "production", "cell", "licence", "local", "delay"):
        for k, d in S[sec].items():
            if isinstance(d, dict) and k not in p:
                p[k] = mid(sec, k)
    p["r_e"] = r_e if r_e is not None else p["r_e"]
    p["T0"] = T0 if T0 is not None else p["T0"]
    p["D"] = p["T0"] + p["N"] / p["r_e"]
    p.update(envelope_ok=True, corridor_ok=True, L_O=int(round(p["L_O"])), k_max=int(round(p["k_max"])),
             B_max=int(round(p["B_max"])))
    return p


# ------------------------------------------------------------------ closed-form bounds
def bounds(p, beta=BETA):
    """Lower (cost, margin) and upper (schedule) order-size bounds of each option; inf when none exists."""
    mu, rw = p["mu_star"], (1 - p["y_fp"]) * model.C_RW
    out = []
    # SHIP
    unit = (p["c_O"] + p["k_pack"] + p["f_sea"] + p["f_land"]) * (1 + p["d_t"]) + rw
    den = (1 - mu) / (1 + p["tau"]) - unit
    n_cost = p["F_ship"] / den if den > 0 else math.inf
    r = p["L_O"] * model.R_LINE
    a = (1 + beta) / r - 1 / p["r_e"]
    rhs = p["T0"] - (1 + beta) * (p["T_appr"] + p["T_transit"])
    n_sched = math.inf if a <= 0 and rhs >= 0 else (rhs / a if a > 0 else -math.inf)
    out.append(("SHIP", p["L_O"], n_cost, n_sched))
    # CELL
    for L in range(1, model.L_MAX + 1):
        dep = (1 - p["s_site"]) * p["I_line"] / p["Q_life"]
        unit = p["c_C"] + rw + dep
        A = L * p["I_line"] * (p["s_site"] + (1 - p["s_site"]) * p["reloc"]) + p["F_mob"] + p["m_ov"] * p["T_setup"] / 30.4
        den = (1 - mu) - unit - p["m_ov"] / (30.4 * L * model.R_LINE)
        n_cost = A / den if den > 0 else math.inf
        a = (1 + beta) / (L * model.R_LINE) - 1 / p["r_e"]
        rhs = p["T0"] - (1 + beta) * (p["T_appr"] + p["T_setup"])
        n_sched = math.inf if a <= 0 and rhs >= 0 else (rhs / a if a > 0 else -math.inf)
        out.append(("CELL", L, n_cost, n_sched))
    # LIC
    for k in range(1, p["k_max"] + 1):
        tool = k * p["K_set"] + p["F_lic"]
        den = (1 - mu) * (1 / (1 + p["mu_H"]) - p["c_H"] - rw - p["rho"])
        n_cost = tool / den if den > 0 else math.inf
        lead = p["T_tool"] + model.T_INST + p["T_qual"]
        den_m = (1 - mu) * p["rho"] - p["m_ov"] / (30.4 * k * p["r_set"])
        n_margin = p["m_ov"] * lead / 30.4 / den_m if den_m > 0 else math.inf
        a = (1 + beta) / (k * p["r_set"]) - 1 / p["r_e"]
        rhs = p["T0"] - (1 + beta) * (p["T_appr"] + lead)
        n_sched = math.inf if a <= 0 and rhs >= 0 else (rhs / a if a > 0 else -math.inf)
        out.append(("LIC", k, max(n_cost, n_margin), n_sched))
    return out


def qualifies_grid(p, mode, cap, beta=BETA):
    o = model.nominal(p, mode, cap)
    loc = model.nominal(p, "LOC", 0)["buyer"]
    return (o["buyer"] <= loc + 1e-12 and o["T"] * (1 + beta) <= p["D"] + 1e-9
            and o["margin"] >= p["mu_star"] - 1e-9)


if __name__ == "__main__":
    results = {}
    p0 = central()
    json.dump({k: v for k, v in p0.items()}, open(RES / "central_dossier.json", "w"), indent=1)

    # check the closed forms against the model on a fine grid of order sizes
    grid = np.arange(16, 4001)
    worst = 0
    checks = 0
    for (mode, cap, lo, hi) in bounds(p0):
        for n in grid[::7]:
            p = central(N=n)
            q = qualifies_grid(p, mode, cap)
            q_cf = (n >= lo - 1e-6) and (n <= hi + 1e-6)
            checks += 1
            if q != q_cf:
                # disagreement can only sit at the integer boundary
                dist = min(abs(n - lo), abs(n - hi))
                worst = max(worst, dist)
    results["closed_form_checks"] = {"value": checks}
    results["closed_form_max_boundary_gap_girders"] = {"value": worst}
    print("closed-form checks", checks, "largest disagreement distance from a bound (girders):", worst)

    rows = []
    for (mode, cap, lo, hi) in bounds(p0):
        lo_i = math.ceil(lo) if math.isfinite(lo) else None
        hi_i = math.floor(hi) if math.isfinite(hi) else None
        rows.append({"mode": mode, "capacity": cap, "n_min": lo_i, "n_max": hi_i,
                     "window_open": (lo_i is not None) and (hi_i is None or hi_i >= lo_i)})
    win = pd.DataFrame(rows)
    win.to_csv(RES / "windows_central.csv", index=False)
    print(win.to_string())

    # cost curves of the best option of each mode at the central dossier, for the decision chart
    curves = []
    for n in np.unique(np.round(np.geomspace(16, 3000, 160)).astype(int)):
        p = central(N=int(n))
        row = {"N": int(n), "LOC": model.nominal(p, "LOC", 0)["buyer"]}
        for mode, caps in (("SHIP", [p["L_O"]]), ("CELL", range(1, model.L_MAX + 1)), ("LIC", range(1, p["k_max"] + 1))):
            best, best_cap, feas = math.inf, None, False
            for c in caps:
                o = model.nominal(p, mode, c)
                ok = o["T"] * (1 + BETA) <= p["D"] and o["margin"] >= p["mu_star"] - 1e-9
                if ok and o["buyer"] < best:
                    best, best_cap, feas = o["buyer"], c, True
            row[mode] = best if feas else np.nan
            row[mode + "_cap"] = best_cap
        row["chosen"] = model.choose("proposed", p, beta=BETA)[0]
        row["chosen_risk"] = model.risk_choice(p, LAM, bid_seed=BID_SEED)[0]
        curves.append(row)
    pd.DataFrame(curves).to_csv(RES / "cost_curves_central.csv", index=False)

    # decision map over order size and erection rate, and over order size and lead to first erection
    maps = []
    for r_e in np.linspace(S["package"]["r_e"]["low"], S["package"]["r_e"]["high"], 41):
        for n in np.unique(np.round(np.geomspace(16, 3000, 81)).astype(int)):
            p = central(N=int(n), r_e=float(r_e))
            maps.append({"axis": "r_e", "y": float(r_e), "N": int(n), "mode": model.choose("proposed", p, beta=BETA)[0],
                         "mode_risk": model.risk_choice(p, LAM, bid_seed=BID_SEED)[0]})
    for T0 in np.linspace(S["package"]["T0"]["low"], S["package"]["T0"]["high"], 41):
        for n in np.unique(np.round(np.geomspace(16, 3000, 81)).astype(int)):
            p = central(N=int(n), T0=float(T0))
            maps.append({"axis": "T0", "y": float(T0), "N": int(n), "mode": model.choose("proposed", p, beta=BETA)[0],
                         "mode_risk": model.risk_choice(p, LAM, bid_seed=BID_SEED)[0]})
    pd.DataFrame(maps).to_csv(RES / "decision_map_central.csv", index=False)

    # worked examples on real packages of the reference project
    ref = json.load(open(RES / "reference_results.json"))
    gb = pd.read_csv(RES / "girders_by_bridge.csv")
    ev = pd.read_csv(RES / "evidence_register.csv").set_index("id")["value"].to_dict()
    examples = []
    cases = [("whole project (plan count)", int(ev["EV01"]), ref["levelling_to_main_end_days"]["value"]),
             ("largest bridge package", int(gb["girders"].max()), None),
             ("median-size bridge package", int(gb.loc[(gb["girders"] - gb["girders"].median()).abs().idxmin(), "girders"]), None)]
    for name, n, D in cases:
        p = central(N=n, r_e=ev["EV08"])
        if D is not None:
            p["D"] = D
            p["T0"] = D - n / p["r_e"]
        opts = {}
        for mode, caps in (("LOC", [0]), ("SHIP", [p["L_O"]]), ("CELL", range(1, model.L_MAX + 1)),
                           ("LIC", range(1, p["k_max"] + 1))):
            for c in caps:
                o = model.nominal(p, mode, c)
                opts[f"{mode}{c if mode in ('CELL', 'LIC') else ''}"] = {
                    "buyer": o["buyer"], "T": o["T"], "late": o["late"], "margin": o["margin"],
                    "schedule_ok": o["T"] * (1 + BETA) <= p["D"],
                    "margin_ok": (o["margin"] is None) or (o["margin"] >= p["mu_star"] - 1e-9)}
        ch = model.choose("proposed", p, beta=BETA)
        ch_risk = model.risk_choice(p, LAM, bid_seed=BID_SEED)
        _, sim_buyer, _, sim_fail, _ = model.realise(p, 200, seed=BID_SEED)
        sim = {f"{m}{c if m in ('CELL', 'LIC') else ''}": {"expected_buyer": float(sim_buyer[i].mean()),
               "failure_prob": float(sim_fail[i].mean())} for i, (m, c) in enumerate(model.options(p))}
        rivals = {r: model.choose(r, p, breakeven=model.make_breakeven([model.sample_instance(s) for s in range(1, 1001)]))
                  for r in ["factory_price", "factory_only", "landed_cost", "breakeven", "tco"]}
        examples.append({"case": name, "N": n, "D": p["D"], "T0": p["T0"], "r_e": p["r_e"], "chosen": ch, "chosen_risk": ch_risk, "simulated": sim,
                         "rivals": rivals, "options": opts})
        print(name, n, round(p["D"]), "->", ch, ch_risk, rivals)
    json.dump(examples, open(RES / "worked_examples.json", "w"), indent=1, default=str)
    json.dump(results, open(RES / "windows_results.json", "w"), indent=1)
