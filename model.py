"""Supply-mode model for a bridge girder package: four modes, bid-time evaluation, realised outcomes.

Modes
  LOC   host-market local supply from a conventional fixed-bed yard (benchmark, 1 LPU per girder)
  SHIP  finished girders produced on spare lines of the origin ring-line yard and shipped
  CELL  relocatable ring-line production cell with L lines deployed near the receiving project
  LIC   licensed manufacture by a host producer with k transferred formwork-and-pedestal sets

Every decision rule sees only the bid-time dossier (nominal values). Outcomes are scored on realised
values the rules never see: the base truth uses the uncertainty of the settings file; the stress truth
adds phenomena that the decision model does not contain.
"""
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
S = json.load(open(ROOT / "pipeline" / "settings.json", encoding="utf-8"))
MODES = ("LOC", "SHIP", "CELL", "LIC")


def _u(rng, d):
    return float(rng.uniform(d["low"], d["high"]))


def sample_instance(seed):
    """Bid-time dossier of one generated tender."""
    rng = np.random.default_rng(seed)
    g = lambda sec, k: _u(rng, S[sec][k])
    p = {"seed": seed}
    N = S["package"]["N"]
    p["N"] = int(round(math.exp(rng.uniform(math.log(N["low"]), math.log(N["high"])))))
    p["r_e"] = g("package", "r_e")
    p["T0"] = g("package", "T0")
    p["D"] = p["T0"] + p["N"] / p["r_e"]
    p["envelope_ok"] = bool(rng.random() < S["package"]["p_envelope"]["value"])
    p["K_adapt"] = g("package", "K_adapt")
    p["T_adapt"] = g("package", "T_adapt")
    p["T_appr"] = g("package", "T_appr")
    p["corridor_ok"] = bool(rng.random() < S["shipment"]["p_corridor"]["value"])
    for k in ("f_sea", "f_land", "T_transit", "tau", "F_ship", "k_pack", "d_t"):
        p[k] = g("shipment", k)
    p["L_O"] = int(rng.integers(S["shipment"]["L_O"]["low"], S["shipment"]["L_O"]["high"] + 1))
    for k in ("c_O", "c_C", "c_H", "mu_H", "rho", "mu_star", "y_fp"):
        p[k] = g("production", k)
    for k in ("I_line", "s_site", "reloc", "Q_life", "F_mob", "m_ov", "T_setup"):
        p[k] = g("cell", k)
    for k in ("K_set", "F_lic", "T_tool", "T_qual", "r_set"):
        p[k] = g("licence", k)
    p["k_max"] = int(rng.integers(S["licence"]["k_max"]["low"], S["licence"]["k_max"]["high"] + 1))
    p["T_L"] = g("local", "T_L")
    p["B_max"] = int(round(g("local", "B_max")))
    p["delta_B"] = g("delay", "delta_B")
    p["ell"] = g("delay", "ell")
    p["T_reproc"] = g("delay", "T_reproc")
    return p


R_LINE = S["production"]["r_line"]["value"]
C_RW = S["production"]["c_rework"]["value"]
T_INST = S["licence"]["T_inst"]["value"]
L_MAX = S["cell"]["L_max"]["value"]
W_BED = S["local"]["W_bed"]["value"]
HOST_BUF = S["local"]["host_buffer"]["value"]
LD_CAP = S["delay"]["ld_cap"]["value"]
LATE_TOL = S["delay"]["late_tolerance"]["value"]


def options(p):
    """All supply options of a tender: (mode, capacity)."""
    opts = [("LOC", 0), ("SHIP", p["L_O"])]
    opts += [("CELL", L) for L in range(1, L_MAX + 1)]
    opts += [("LIC", k) for k in range(1, p["k_max"] + 1)]
    return opts


def host_beds(p):
    avail = p["D"] / (1 + HOST_BUF) - p["T_L"]
    need = math.ceil(p["N"] * W_BED / avail) if avail > 0 else p["B_max"]
    return int(min(max(need, 1), p["B_max"]))


def nominal(p, mode, cap):
    """Bid-time figures of one option: prices, completion time, exporter revenue and cost."""
    N = p["N"]
    ne = 0.0 if p["envelope_ok"] else 1.0
    adapt_t = ne * p["T_adapt"]
    mu = p["mu_star"]
    rw = (1 - p["y_fp"]) * C_RW
    o = {"mode": mode, "cap": cap}
    if mode == "LOC":
        B = host_beds(p)
        o.update(T=p["T_L"] + N * W_BED / B, price=1.0, exw=1.0, landed=1.0, duty=0.0, beds=B)
        o.update(rev=None, cost=None)
    elif mode == "SHIP":
        unit = (p["c_O"] + p["k_pack"] + p["f_sea"] + p["f_land"]) * (1 + p["d_t"]) + rw
        fixed = p["F_ship"] + ne * p["K_adapt"] * cap
        price = (unit + fixed / N) / (1 - mu)
        exw = (p["c_O"] + p["k_pack"] + rw + fixed / N) / (1 - mu)
        o.update(T=p["T_appr"] + adapt_t + N / (cap * R_LINE) + p["T_transit"], price=price, exw=exw,
                 landed=price * (1 + p["tau"]), duty=p["tau"], rev=price * N, cost=unit * N + fixed)
    elif mode == "CELL":
        L = cap
        prod = N / (L * R_LINE)
        months = (p["T_setup"] + adapt_t + prod) / 30.4
        dep = (1 - p["s_site"]) * p["I_line"] / p["Q_life"]
        fixed = (L * p["I_line"] * (p["s_site"] + (1 - p["s_site"]) * p["reloc"]) + p["F_mob"]
                 + p["m_ov"] * months + ne * p["K_adapt"] * L)
        unit = p["c_C"] + rw + dep
        price = (unit + fixed / N) / (1 - mu)
        o.update(T=p["T_appr"] + p["T_setup"] + adapt_t + prod, price=price, exw=price, landed=price, duty=0.0,
                 rev=price * N, cost=unit * N + fixed, months=months)
    elif mode == "LIC":
        k = cap
        prod = N / (k * p["r_set"])
        lead = p["T_tool"] + T_INST + p["T_qual"] + adapt_t
        months = (lead + prod) / 30.4
        tool = k * (p["K_set"] + ne * p["K_adapt"])
        rev = (tool + p["F_lic"]) / (1 - mu) + p["rho"] * N
        cost = tool + p["F_lic"] + p["m_ov"] * months
        price = (p["c_H"] + rw + p["rho"] + (tool + p["F_lic"]) / ((1 - mu) * N)) * (1 + p["mu_H"])
        o.update(T=p["T_appr"] + lead + prod, price=price, exw=price, landed=price, duty=0.0, rev=rev, cost=cost,
                 months=months)
    late = max(0.0, o["T"] - p["D"])
    ld = min(p["ell"] * late, LD_CAP) * o["price"]          # per girder
    o["late"] = late
    o["buyer"] = o["landed"] + p["delta_B"] * late - ld
    if o["rev"] is not None:
        exporter_ld = ld * N if mode in ("SHIP", "CELL") else 0.0
        o["margin"] = (o["rev"] - o["cost"] - exporter_ld) / o["rev"]
    else:
        o["margin"] = None
    return o


# ------------------------------------------------------------------------------------------ decision rules
def _size(p, mode, beta=0.0):
    """Smallest capacity whose bid-time completion, stretched by (1 + beta), meets the deadline."""
    if mode == "LOC":
        return 0
    if mode == "SHIP":
        return p["L_O"]
    caps = range(1, L_MAX + 1) if mode == "CELL" else range(1, p["k_max"] + 1)
    for c in caps:
        if nominal(p, mode, c)["T"] * (1 + beta) <= p["D"]:
            return c
    return caps[-1]


def risk_choice(p, lam, K=200, bid_seed=None, nominal_only=False, smallest=False):
    """Risk-aware screening (second design): simulate every option of the dossier K times at bid time from the
    declared base uncertainty of the settings file (draws independent of the scoring draws), then pick the option
    with the lowest expected buyer installed cost plus lam x its simulated failure probability. lam is in local
    price units per girder for a certain failure. A shipment the dossier marks outside the corridor is not offered.

    Ablation switches: nominal_only replaces the simulation by the bid-time values (cost = nominal buyer cost,
    failure = 1 when the nominal completion is more than the tolerance late or the nominal margin is negative);
    smallest restricts each mode to the smallest capacity that meets the bid-time deadline."""
    opts = options(p)
    if nominal_only:
        eb, pf = [], []
        for mode, cap in opts:
            o = nominal(p, mode, cap)
            eb.append(o["buyer"])
            pf.append(float(o["late"] > LATE_TOL or (o["margin"] is not None and o["margin"] < 0)))
        eb, pf = np.array(eb), np.array(pf)
    else:
        seed = p["seed"] + 9_000_000 if bid_seed is None else bid_seed
        opts, buyer, _, fail, _ = realise(p, K, seed=seed, stress=False)
        eb, pf = buyer.mean(axis=1), fail.mean(axis=1)
    usable = [i for i, o in enumerate(opts) if not (o[0] == "SHIP" and not p["corridor_ok"])]
    if smallest:
        keep = {("LOC", 0), ("SHIP", p["L_O"]), ("CELL", _size(p, "CELL")), ("LIC", _size(p, "LIC"))}
        usable = [i for i in usable if opts[i] in keep]
    return opts[min(usable, key=lambda i: eb[i] + lam * pf[i])]


def choose(rule, p, beta=0.0, breakeven=None, margin_frac=1.0, slack=0.0, size_rule="smallest", ablate=(),
           lam=0.02, K=200):
    """Return the (mode, capacity) a decision rule selects from the dossier of tender p.

    proposed: technical screen (corridor), schedule screen with buffer beta (bid-time completion stretched by
    1 + beta must not pass the deadline plus slack days), exporter screen (bid-time contribution margin after
    expected damages at least margin_frac x required margin), then the lowest buyer installed cost.
    risk: the risk-aware screening of risk_choice.
    """
    if rule == "risk":
        return risk_choice(p, lam, K)
    if rule == "proposed":
        def value(o):
            v = o["exw"] if "route" in ablate else o["landed"]
            if "delay" not in ablate:
                v += p["delta_B"] * o["late"] - min(p["ell"] * o["late"], LD_CAP) * o["price"]
            return v
        best, best_cost = ("LOC", 0), value(nominal(p, "LOC", 0))
        for mode in ("SHIP", "CELL", "LIC"):
            if mode == "SHIP" and not p["corridor_ok"] and "corridor" not in ablate:
                continue
            if size_rule == "smallest":
                caps = [_size(p, mode, beta)]
            else:
                caps = ([p["L_O"]] if mode == "SHIP" else
                        list(range(1, L_MAX + 1)) if mode == "CELL" else list(range(1, p["k_max"] + 1)))
            for cap in caps:
                o = nominal(p, mode, cap)
                if "schedule" not in ablate and o["T"] * (1 + beta) > p["D"] + slack:
                    continue                               # schedule screen with buffer
                if "margin" not in ablate and o["margin"] < margin_frac * p["mu_star"] - 1e-9:
                    continue                               # exporter margin requirement
                if value(o) < best_cost:
                    best, best_cost = (mode, cap), value(o)
        return best
    # Every rival uses the corridor fact of the dossier: a shipment the dossier marks infeasible is never offered.
    usable = [m for m in MODES if not (m == "SHIP" and not p["corridor_ok"])]
    if rule in ("factory_price", "factory_only", "landed_cost"):
        best, best_cost = None, float("inf")
        for mode in usable:
            cap = _size(p, mode, 0.0)
            o = nominal(p, mode, cap)
            if rule == "factory_only":
                prod_days = {"LOC": p["N"] * W_BED / max(o.get("beds", 1), 1), "SHIP": p["N"] / (cap * R_LINE) if cap else 0,
                             "CELL": p["N"] / (cap * R_LINE) if cap else 0, "LIC": p["N"] / (cap * p["r_set"]) if cap else 0}[mode]
                if prod_days > p["D"]:
                    continue                               # production-capacity screen only
            value = o["landed"] if rule == "landed_cost" else o["exw"]
            if value < best_cost:
                best, best_cost = (mode, cap), value
        return best if best is not None else ("LOC", 0)
    if rule == "breakeven":
        mode = breakeven(p["N"])
        if mode not in usable:
            mode = "LOC"
        return (mode, _size(p, mode, 0.0))
    if rule == "tco":
        # total cost of ownership: every cost component and the bid-time delay cost, no feasibility screens
        best, best_cost = None, float("inf")
        for mode in usable:
            o = nominal(p, mode, _size(p, mode, 0.0))
            if o["buyer"] < best_cost:
                best, best_cost = (mode, o["cap"]), o["buyer"]
        return best
    raise ValueError(rule)


def make_breakeven(dev_instances):
    """Classical cost-volume break-even rule: total-cost lines of each mode at the mean dossier values of the
    development tenders; the mode with the lowest landed cost per girder at order size N is chosen."""
    keys = [k for k, v in dev_instances[0].items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    mean = {k: float(np.mean([d[k] for d in dev_instances])) for k in keys}
    mean.update(envelope_ok=True, corridor_ok=True, L_O=int(round(mean["L_O"])), k_max=int(round(mean["k_max"])),
                B_max=int(round(mean["B_max"])))
    grid = np.unique(np.round(np.geomspace(16, 1800, 200)).astype(int))
    table = []
    for n in grid:
        q = dict(mean, N=int(n), D=mean["T0"] + n / mean["r_e"])
        costs = {m: nominal(q, m, _size(q, m))["landed"] for m in MODES}
        table.append((int(n), min(costs, key=costs.get)))
    ns = np.array([t[0] for t in table])
    modes = [t[1] for t in table]

    def rule(n):
        i = int(np.searchsorted(ns, n, side="right") - 1)
        return modes[max(i, 0)]
    rule.table = table
    return rule


# ------------------------------------------------------------------------------------------ realised outcomes
def realise(p, R, seed, stress=False):
    """Realised outcomes of every option of tender p over R draws. Returns (options, buyer, late, fail, feasible)."""
    rng = np.random.default_rng(seed)
    ub, us = S["uncertainty_base"], S["uncertainty_stress"]
    ln = lambda sd, size=R: rng.lognormal(0.0, sd, size)
    sd_fx = us["sd_fx"] if stress else ub["sd_fx"]
    z_fx = rng.standard_normal(R)
    fx = sd_fx * z_fx
    if stress:
        c = us["corr_fx_freight"]
        z_f = c * z_fx + math.sqrt(1 - c * c) * rng.standard_normal(R)
        freight = p["f_sea"] * np.exp(ub["sd_freight"] * z_f)
    else:
        freight = p["f_sea"] * ln(ub["sd_freight"])
    e = {k: ln(ub["sd_cost"]) for k in ("c_O", "k_pack", "f_land", "c_C", "c_H", "F_mob", "site", "reloc", "K", "F")}
    T_appr = p["T_appr"] * ln(ub["sd_appr"])
    if stress:
        T_setup = p["T_setup"] * (1 + us["setup_shift"]) * ln(us["sd_setup"])
    else:
        T_setup = p["T_setup"] * ln(ub["sd_setup"])
    T_tool = p["T_tool"] * ln(ub["sd_tool"])
    T_transit = p["T_transit"] * ln(ub["sd_transit"])
    T_L = p["T_L"] * ln(ub["sd_TL"])
    u_ring = rng.uniform(ub["rate_low"], ub["rate_high"], R)
    u_host = rng.uniform(ub["rate_low"], ub["rate_high"], R)
    u_bed = rng.uniform(ub["rate_low"], ub["rate_high"], R)
    esc = ln(ub["sd_local_price"])
    ramp = rng.uniform(us["ramp_low"], us["ramp_high"], R) if stress else np.zeros(R)
    requal = (rng.random(R) < us["p_requal"]) * rng.uniform(us["requal_low"], us["requal_high"], R) if stress else np.zeros(R)
    cong = (us["congestion_mean"] * rng.lognormal(-0.5 * us["congestion_sd"] ** 2, us["congestion_sd"], R)) if stress else np.zeros(R)
    voyage = rng.uniform(us["voyage_low"], us["voyage_high"], R) if stress else None

    N = p["N"]
    ne = 0.0 if p["envelope_ok"] else 1.0
    adapt_t = ne * p["T_adapt"]
    rw = (1 - p["y_fp"]) * C_RW
    opts = options(p)
    buyer = np.zeros((len(opts), R))
    late = np.zeros((len(opts), R))
    fail = np.zeros((len(opts), R), dtype=bool)
    feasible = np.ones(len(opts), dtype=bool)

    # local supply, needed also as the fallback after an infeasible award
    B = host_beds(p)
    T_loc = T_L + N * W_BED / (B * u_bed)
    late_loc = np.maximum(0.0, T_loc - p["D"])
    buyer_loc = esc + p["delta_B"] * late_loc - np.minimum(p["ell"] * late_loc, LD_CAP) * esc

    for i, (mode, cap) in enumerate(opts):
        nom = nominal(p, mode, cap)
        if mode == "LOC":
            buyer[i], late[i] = buyer_loc, late_loc
            fail[i] = late_loc > LATE_TOL
            continue
        price = nom["price"]
        if mode == "SHIP":
            if not p["corridor_ok"]:
                feasible[i] = False
                T = T_loc + p["T_reproc"]
                lt = np.maximum(0.0, T - p["D"])
                buyer[i] = esc + p["delta_B"] * lt - np.minimum(p["ell"] * lt, LD_CAP) * esc
                late[i] = lt
                fail[i] = True
                continue
            T = T_appr + adapt_t + N / (cap * R_LINE * u_ring) + T_transit + cong + requal
            f_unit = freight
            if stress:
                f_unit = np.ceil(N / voyage) * voyage / N * freight
            unit = ((p["c_O"] * e["c_O"] + p["k_pack"] * e["k_pack"]) * (1 + fx) + f_unit + p["f_land"] * e["f_land"]) \
                * (1 + p["d_t"]) + rw
            cost = unit * N + p["F_ship"] + ne * p["K_adapt"] * cap
            rev = price * N
            lt = np.maximum(0.0, T - p["D"])
            ld = np.minimum(p["ell"] * lt, LD_CAP) * price
            margin = (rev - cost - ld * N) / rev
            buyer[i] = price * (1 + p["tau"]) + p["delta_B"] * lt - ld
        elif mode == "CELL":
            L = cap
            rate = L * R_LINE * u_ring
            T = T_appr + T_setup + adapt_t + N / rate + (ramp / rate if stress else 0.0) + requal
            months = (T - T_appr) / 30.4
            ov = p["m_ov"] * months * (1 + fx) * (L ** us["oversight_exponent"] if stress else 1.0)
            fixed = (L * p["I_line"] * (p["s_site"] * e["site"] + (1 - p["s_site"]) * p["reloc"] * e["reloc"] * (1 + fx))
                     + p["F_mob"] * e["F_mob"] + ov + ne * p["K_adapt"] * L)
            cost = (p["c_C"] * e["c_C"] + rw + (1 - p["s_site"]) * p["I_line"] / p["Q_life"]) * N + fixed
            rev = price * N
            lt = np.maximum(0.0, T - p["D"])
            ld = np.minimum(p["ell"] * lt, LD_CAP) * price
            margin = (rev - cost - ld * N) / rev
            buyer[i] = price + p["delta_B"] * lt - ld
        else:  # LIC
            k = cap
            rate = k * p["r_set"] * u_host
            lead = T_tool + T_INST + p["T_qual"] + adapt_t
            T = T_appr + lead + N / rate + (ramp / rate if stress else 0.0) + requal
            months = (T - T_appr) / 30.4
            tool = k * (p["K_set"] * e["K"] * (1 + fx) + ne * p["K_adapt"])
            cost = tool + p["F_lic"] * e["F"] + p["m_ov"] * months * (1 + fx)
            margin = (nom["rev"] - cost) / nom["rev"]
            lt = np.maximum(0.0, T - p["D"])
            ld = np.minimum(p["ell"] * lt, LD_CAP) * price
            buyer[i] = price + p["delta_B"] * lt - ld
        late[i] = lt
        fail[i] = (lt > LATE_TOL) | (margin < 0)
    return opts, buyer, late, fail, feasible


def score(p, choices, R, seed, stress=False):
    """Regret (% of the realised best feasible buyer cost) and failure rate (%) of each rule's choice."""
    opts, buyer, late, fail, feasible = realise(p, R, seed, stress)
    best = buyer[feasible].min(axis=0)
    idx = {o: i for i, o in enumerate(opts)}
    out = {}
    for rule, ch in choices.items():
        i = idx[ch]
        out[rule] = {"regret": float(np.mean(100 * (buyer[i] - best) / best)),
                     "failure": float(100 * np.mean(fail[i])),
                     "late_days": float(np.mean(late[i])),
                     "mode": ch[0], "cap": ch[1]}
    oracle_modes = [opts[j][0] for j in np.where(feasible)[0][buyer[feasible].argmin(axis=0)]]
    out["_oracle_mode_share"] = {m: oracle_modes.count(m) / R for m in MODES}
    return out
