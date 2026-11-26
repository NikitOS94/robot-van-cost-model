"""Run the baseline comparison and the break-even sweep.

    python run.py   # writes results/summary.csv, decomposition.csv, breakeven.csv, breakeven.png
"""
import csv
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from vrcm import Params, UpTimePool, van_only, naive_plan, aware_plan

OUT = Path(__file__).parent / "results"
FAILURE_RATES = [0.0, 0.0037, 0.01, 0.02, 0.04, 0.08]      # failures per robot-hour (0.0037 = calibrated)
MTTR = [2, 6, 12, 24, 48, 96]                              # hours


def baseline(p: Params):
    pool = UpTimePool(p)
    rows = []
    for name, res in [("vans only", van_only(p, pool)),
                      ("naive mixed plan", naive_plan(p, pool)),
                      ("disruption-aware plan", aware_plan(p, pool))]:
        rows.append([name, res.robots, res.vans, res.reserve_vans,
                     round(res.cost_per_parcel, 3), round(res.on_time_rate, 4),
                     round(res.stranded_per_day, 1)])
    return pool.mean_up, rows


def scenarios(p: Params):
    """Add disruptions one at a time, starting from calibrated breakdowns."""
    b = p.breakdowns_only()
    traffic = dict(van_traffic_cv=p.van_traffic_cv)
    access = dict(robot_access_delay_min=p.robot_access_delay_min, robot_access_cv=p.robot_access_cv)
    loading = dict(robot_loading_wait_min=p.robot_loading_wait_min, robot_loading_cv=p.robot_loading_cv)
    return [("breakdowns only", b),
            ("+ road traffic (vans)", b.with_(**traffic)),
            ("+ robot access delays", b.with_(**traffic, **access)),
            ("+ loading waits", b.with_(**traffic, **access, **loading)),
            ("+ handover waits and no-shows (full model)", p)]


def decomposition(p: Params):
    rows = []
    for name, q in scenarios(p):
        pool = UpTimePool(q)
        v, n, a = van_only(q, pool), naive_plan(q, pool), aware_plan(q, pool)
        rows.append([name, round(v.cost_per_parcel, 3), round(v.on_time_rate, 4),
                     n.robots, n.vans, round(n.cost_per_parcel, 3), round(n.on_time_rate, 4),
                     round(100 * (n.cost_per_parcel / v.cost_per_parcel - 1), 1),
                     a.robots, a.vans, a.reserve_vans, round(a.cost_per_parcel, 3),
                     round(a.on_time_rate, 4),
                     round(100 * (a.cost_per_parcel / v.cost_per_parcel - 1), 1)])
    return rows


def sweep(p: Params):
    saving = np.zeros((len(FAILURE_RATES), len(MTTR)))
    naive_gap = np.zeros_like(saving)
    best_r = np.zeros_like(saving, dtype=int)
    rows = []
    for i, lam in enumerate(FAILURE_RATES):
        for j, mttr in enumerate(MTTR):
            q = p.with_(failure_rate_per_hour=lam, mttr_hours=float(mttr))
            pool = UpTimePool(q)
            v, n, a = van_only(q, pool), naive_plan(q, pool), aware_plan(q, pool)
            saving[i, j] = 100 * (v.cost_per_parcel - a.cost_per_parcel) / v.cost_per_parcel
            naive_gap[i, j] = 100 * (n.cost_per_parcel - a.cost_per_parcel) / a.cost_per_parcel
            best_r[i, j] = a.robots
            rows.append([lam, mttr, round(pool.mean_up, 3), round(v.cost_per_parcel, 3),
                         round(n.cost_per_parcel, 3), round(a.cost_per_parcel, 3), a.robots,
                         a.reserve_vans, round(a.on_time_rate, 4)])
    return saving, naive_gap, best_r, rows


def plot(drows, naive_gap, path):
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True,
                             gridspec_kw={"width_ratios": [1.1, 1]})
    ax = axes[0]
    labels = [r[0].replace(" (full model)", "\n(full model)") for r in drows]
    y = np.arange(len(drows))[::-1]
    naive = [r[7] for r in drows]
    aware = [r[13] for r in drows]
    ax.barh(y + 0.18, naive, height=0.36, color="#c0392b", label="naive plan")
    ax.barh(y - 0.18, aware, height=0.36, color="#2e86c1", label="disruption-aware plan")
    for yi, v in zip(y, naive):
        ax.text(v + (0.6 if v >= 0 else -0.6), yi + 0.18, f"{v:+.0f}%", va="center",
                ha="left" if v >= 0 else "right", fontsize=8)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_yticks(y, labels, fontsize=8)
    ax.set_xlabel("Cost per parcel vs vans only (%)")
    ax.set_title("Adding disruptions one at a time", fontsize=10)
    ax.legend(fontsize=8, loc="upper right")
    lo = min(min(naive), min(aware)) - 4
    ax.set_xlim(lo, max(naive) + 8)

    ax = axes[1]
    im = ax.imshow(naive_gap, cmap="Reds", origin="lower", aspect="auto")
    ax.set_xticks(range(len(MTTR)), [str(m) for m in MTTR])
    ax.set_yticks(range(len(FAILURE_RATES)), [str(l) for l in FAILURE_RATES])
    ax.set_xlabel("Mean time to repair (h)")
    ax.set_ylabel("Failures per robot-hour (0.0037 = calibrated)")
    ax.set_title("Full model: extra cost of the naive plan (%)", fontsize=10)
    for i in range(naive_gap.shape[0]):
        for j in range(naive_gap.shape[1]):
            dark = naive_gap[i, j] > 0.6 * naive_gap.max()
            ax.text(j, i, f"{naive_gap[i, j]:.0f}", ha="center", va="center", fontsize=8,
                    color="white" if dark else "black")
    fig.colorbar(im, ax=ax, shrink=0.85)
    fig.suptitle("Robot breakdowns plus transport delays (illustrative parameters except the breakdown rate)",
                 fontsize=11)
    fig.savefig(path, dpi=110)


def replot():
    """Redraw the figure from the CSV files without rerunning the simulation."""
    drows = []
    with open(OUT / "decomposition.csv") as f:
        r = csv.reader(f); next(r)
        for row in r:
            drows.append([row[0]] + [float(x) for x in row[1:]])
    gap = np.zeros((len(FAILURE_RATES), len(MTTR)))
    with open(OUT / "breakeven.csv") as f:
        r = csv.reader(f); next(r)
        for row in r:
            i = FAILURE_RATES.index(float(row[0])); j = MTTR.index(int(row[1]))
            gap[i, j] = 100 * (float(row[4]) - float(row[5])) / float(row[5])
    plot(drows, gap, OUT / "breakeven.png")


def main():
    OUT.mkdir(exist_ok=True)
    p = Params()
    up, rows = baseline(p)
    with open(OUT / "summary.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["policy", "robots", "vans", "reserve_vans", "cost_per_parcel_usd",
                    "on_time_rate", "stranded_parcels_per_day"])
        w.writerows(rows)
    print(f"Baseline: simulated mean robot up-time in shift = {up:.3f}")
    for r in rows:
        print("  ", r)
    drows = decomposition(p)
    with open(OUT / "decomposition.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "vans_only_cpp", "vans_only_on_time", "naive_robots", "naive_vans",
                    "naive_cpp", "naive_on_time", "naive_vs_vans_pct", "aware_robots", "aware_vans",
                    "aware_reserve_vans", "aware_cpp", "aware_on_time", "aware_vs_vans_pct"])
        w.writerows(drows)
    print("Decomposition:")
    for r in drows:
        print("  ", r)
    saving, gap, best_r, srows = sweep(p)
    with open(OUT / "breakeven.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["failures_per_robot_hour", "mttr_h", "mean_up_fraction", "vans_only_cpp",
                    "naive_cpp", "aware_cpp", "aware_robots", "aware_reserve_vans", "aware_on_time"])
        w.writerows(srows)
    plot(drows, gap, OUT / "breakeven.png")
    print("Wrote", OUT / "summary.csv", OUT / "breakeven.csv", OUT / "breakeven.png")


if __name__ == "__main__":
    import sys
    replot() if "--replot" in sys.argv else main()
