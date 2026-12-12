"""Discrete-event simulation of the ring production line of the reference yard.

Documented inputs (evidence register): lines, pedestals per line, one casting station and one curing
room per line, hydraulic side-formwork closing and opening time, curing duration, casting-to-tensioning
strength-gain wait, planned takt of one girder per line per day.
Declared inputs (no source; ranges stated in DES_DECLARED): cage and inner-formwork preparation, casting,
pre-set before demoulding, tensioning, grouting, lifting to storage, pedestal return and cleaning.

The model is not calibrated to the reported output. Validation compares its predictions with the planned
takt (EV26), the reported production cycle of 3 to 4 days (EV54, EV55) and the reported pedestal turnover gain.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import simpy

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
ev = pd.read_csv(RES / "evidence_register.csv").set_index("id")["value"].to_dict()

# declared step times (hours), triangular (low, mode, high)
DES_DECLARED = {
    "prep_h": (3.0, 4.0, 5.0),          # cage lift-in, inner formwork, top-slab cage on the pedestal
    "cast_h": (2.5, 3.0, 4.0),          # casting with torpedo ladle and distributor
    "preset_h": (2.0, 3.0, 4.0),        # rest in the mould before the side forms open
    "tension_h": (3.0, 4.0, 6.0),       # intelligent tensioning
    "grout_h": (2.0, 3.0, 4.0),         # intelligent grouting
    "lift_h": (1.0, 1.5, 2.0),          # transfer gantry lifts the girder to storage
    "shuttle_h": (0.5, 1.0, 1.5),       # shuttle car moves the empty pedestal to the return track
    "return_h": (1.0, 2.0, 3.0),        # return travel, cleaning and release agent
}
SHIFT_START_H = 8.0
FORM_H = ev["EV31"] / 60.0              # hydraulic side formwork closing (and opening), documented 20 min
CURE = (ev["EV61"], ev["EV62"])         # documented smart curing 15 to 20 h
WAIT = (ev["EV59"] * 24, ev["EV60"] * 24)  # documented strength-gain wait 2 to 3 days, hours
TAKT_H = 24.0 / ev["EV26"]              # planned one girder per line per day


def tri(rng, key):
    a, m, b = DES_DECLARED[key]
    return rng.triangular(a, m, b)


def simulate(seed, lines=5, peds=4, cure=CURE, wait=WAIT, takt=TAKT_H, days=400, warm=40,
             crews=2, use_room=True):
    rng = np.random.default_rng(seed)
    env = simpy.Environment()
    cast_st = [simpy.Resource(env, 1) for _ in range(lines)]
    room = [simpy.Resource(env, 1) for _ in range(lines)]
    gantry = simpy.Resource(env, 1)
    shuttle = simpy.Resource(env, 1)
    crew = simpy.Resource(env, crews)
    last_slot = [-1] * lines
    done, loops, cycle, castcount = [], [], [], [0] * lines
    busy_room = [0.0] * lines

    def pedestal(line):
        while True:
            t0 = env.now
            yield env.timeout(tri(rng, "prep_h"))
            with cast_st[line].request() as rq:
                yield rq
                # next casting slot of this line at the shift start, one per takt
                k = int(np.ceil((env.now - SHIFT_START_H) / takt))
                k = max(k, last_slot[line] + 1)
                last_slot[line] = k
                yield env.timeout(max(0.0, SHIFT_START_H + k * takt - env.now))
                t_cast = env.now
                castcount[line] += 1
                yield env.timeout(FORM_H + tri(rng, "cast_h"))
                t_cast_end = env.now
                yield env.timeout(tri(rng, "preset_h") + FORM_H)
                if use_room:
                    rr = room[line].request()
                    yield rr                       # the pedestal blocks the station until the room is free
            if use_room:
                c = rng.uniform(*cure)
                t_in = env.now
                yield env.timeout(c)
                room[line].release(rr)
                if env.now > warm * 24:
                    busy_room[line] += env.now - max(t_in, warm * 24)
            w = rng.uniform(*wait)
            yield env.timeout(max(0.0, t_cast_end + w - env.now))
            with crew.request() as rq:
                yield rq
                yield env.timeout(tri(rng, "tension_h") + tri(rng, "grout_h"))
            with gantry.request() as rq:
                yield rq
                yield env.timeout(tri(rng, "lift_h"))
            if env.now > warm * 24:
                done.append(env.now)
                cycle.append(env.now - t_cast)
            with shuttle.request() as rq:
                yield rq
                yield env.timeout(tri(rng, "shuttle_h"))
            yield env.timeout(tri(rng, "return_h"))
            if t0 > warm * 24:
                loops.append(env.now - t0)

    for ln in range(lines):
        for _ in range(peds):
            env.process(pedestal(ln))
    env.run(until=days * 24)
    span_days = days - warm
    return {
        "per_line_day": len(done) / span_days / lines,
        "output_day": len(done) / span_days,
        "cycle_days": float(np.mean(cycle)) / 24 if cycle else np.nan,
        "loop_days": float(np.mean(loops)) / 24 if loops else np.nan,
        "room_util": float(np.mean(busy_room)) / (span_days * 24) if use_room else np.nan,
    }


def run(name, reps=30, **kw):
    rows = [simulate(1000 + r, **kw) for r in range(reps)]
    df = pd.DataFrame(rows)
    res = {"scenario": name}
    for c in df.columns:
        res[f"{c}_mean"] = df[c].mean()
        res[f"{c}_lo"] = df[c].quantile(0.025)
        res[f"{c}_hi"] = df[c].quantile(0.975)
    res.update({k: (str(v) if isinstance(v, tuple) else v) for k, v in kw.items()})
    print(f"{name:34s} out/line/day {res['per_line_day_mean']:.3f} [{res['per_line_day_lo']:.3f},{res['per_line_day_hi']:.3f}] "
          f"cycle {res['cycle_days_mean']:.2f} d  loop {res['loop_days_mean']:.2f} d  room {res['room_util_mean']:.3f}")
    return res


if __name__ == "__main__":
    out = []
    # validation scenario: documented configuration and documented operated durations
    out.append(run("reference", lines=5, peds=4))
    # sensitivity of the documented configuration to the strength-gain wait at a destination
    for lo, hi in [(3, 4), (4, 5), (5, 6)]:
        out.append(run(f"wait_{lo}_{hi}d", lines=5, peds=4, wait=(lo * 24, hi * 24)))
    out.append(run("cure_20_24h", lines=5, peds=4, cure=(20, 24)))
    # pedestals per line under longer waits
    for p in [3, 5, 6]:
        out.append(run(f"peds_{p}", lines=5, peds=p))
    for p in [5, 6, 7]:
        out.append(run(f"peds_{p}_wait_4_5d", lines=5, peds=p, wait=(96, 120)))
    # ablation: the ring loop without the curing room, with the conventional strength-gain wait
    for p in [4, 6, 8, 10]:
        out.append(run(f"no_room_conv_wait_peds_{p}", lines=5, peds=p, wait=(ev["EV57"] * 24, ev["EV58"] * 24),
                       use_room=False))
    # cell sizes for export configurations
    for L in [1, 2, 3, 4]:
        out.append(run(f"lines_{L}", lines=L, peds=4))
    df = pd.DataFrame(out)
    df.to_csv(RES / "des_scenarios.csv", index=False)
    json.dump({"declared_step_times_h": DES_DECLARED, "shift_start_h": SHIFT_START_H, "reps": 30,
               "days": 400, "warm_up_days": 40, "seeds": "1000-1029"},
              open(RES / "des_settings.json", "w"), indent=1)
