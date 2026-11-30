"""Prototype: courier and robot layers coupled by a handover queue.

Writes results/handover_sweep.csv and results/handover.png (under a minute).
All parameters except the robot failure rate are illustrative.
"""
import csv

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from vrcm.handover import HandoverParams, simulate

CASES = {
    "handover never binds": lambda p: p.no_handover_limit(),
    "finite handover, no kerb spillback": lambda p: p.no_spillback(),
    "finite handover with kerb spillback": lambda p: p,
}


def main():
    base = HandoverParams()
    demands = list(range(20, 410, 10))
    rows = []
    for name, make in CASES.items():
        p = make(base)
        for d in demands:
            r = simulate(p, d)
            r["case"] = name
            r["total_accumulation"] = r["courier_accumulation"] + r["hub_queue"] + r["robot_accumulation"]
            rows.append(r)
    keys = ["case", "demand_per_hour", "throughput_per_hour", "courier_accumulation", "hub_queue",
            "kerb_queue", "robot_accumulation", "total_accumulation", "robots_up"]
    with open("results/handover_sweep.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(r[k], 2) if isinstance(r[k], float) else r[k]) for k in keys})

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    cap = base.handover_slots * base.parcels_per_slot_min * 60
    for name in CASES:
        rs = [r for r in rows if r["case"] == name]
        ax[0].plot([r["demand_per_hour"] for r in rs], [r["throughput_per_hour"] for r in rs], label=name)
        ax[1].plot([r["total_accumulation"] for r in rs], [r["throughput_per_hour"] for r in rs], ".-", label=name)
    ax[0].axhline(cap, ls=":", c="grey")
    ax[0].text(25, cap + 5, "handover capacity", color="grey", fontsize=8)
    ax[0].set_xlabel("demand (parcels/h)")
    ax[0].set_ylabel("delivered (parcels/h)")
    ax[0].set_title("Throughput vs demand")
    ax[1].set_xscale("log")
    ax[1].set_xlabel("parcels in the system (couriers + hub + robots), log scale")
    ax[1].set_ylabel("delivered (parcels/h)")
    ax[1].set_title("Network-level production curve")
    ax[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig("results/handover.png", dpi=150)


if __name__ == "__main__":
    main()
