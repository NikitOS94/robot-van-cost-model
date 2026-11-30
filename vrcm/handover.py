"""Prototype: two coupled delivery layers linked by a handover queue.

A deliberately small fluid (accumulation-based) model in the spirit of the
macroscopic fundamental diagram (MFD). It is a first step from the single-zone
cost model in this package towards a network-level view of logistics run by
chains of people and machines.

Layers
------
* Courier layer (people with vans or bikes) carries parcels from the depot to a
  handover hub. Its speed falls with accumulation (Greenshields-type speed-MFD),
  so its trip-completion rate has the usual rise-peak-fall shape.
* Robot layer carries parcels from the hub to recipients. Each parcel needs one
  robot round trip; robots break down at the calibrated pilot rate and wait for
  repair. Robot speed also falls with robot accumulation on the sidewalk.

Handover
--------
Parcels arriving at the hub join a queue served by a fixed number of handover
slots (loading bays, curb spaces). Each slot transfers parcels at a fixed rate,
and only when an idle, working robot is available. When the queue exceeds the
hub buffer, the excess waits on the curb and adds to the courier layer's
effective accumulation (spillback): congestion at the handover feeds back into
the road layer.

All values except the robot failure rate are ILLUSTRATIVE. The prototype shows
model behaviour, not what any real network delivers.
"""
from dataclasses import dataclass, replace

import numpy as np


@dataclass(frozen=True)
class HandoverParams:
    horizon_min: int = 600               # simulated minutes (10-hour shift)
    warmup_min: int = 180                # minutes ignored when averaging
    # Courier layer
    courier_free_speed_kmh: float = 18.0
    courier_trip_km: float = 4.0         # depot -> hub
    courier_jam_accumulation: float = 400.0  # parcels in transit at which the layer jams
    # Handover hub
    handover_slots: int = 4              # loading bays / curb spaces
    parcels_per_slot_min: float = 0.5    # transfer rate per slot (parcels/min)
    hub_buffer: float = 60.0             # parcels the hub can hold off-street
    spillback_weight: float = 1.0        # curb queue counted as courier accumulation
    curb_blocking_scale: float = 150.0   # curb queue at which double-parked vans block all slots
    # Robot layer
    robots: int = 150
    robot_free_speed_kmh: float = 5.0
    robot_trip_km: float = 1.2           # hub -> recipient (one way)
    robot_jam_accumulation: float = 600.0
    failure_rate_per_hour: float = 0.0037  # calibrated: 1.5 breakdowns/day, 41 robots, 10-h shifts
    mttr_hours: float = 24.0
    seed: int = 1

    def no_handover_limit(self):
        """Handover never binds: very many slots and an unbounded buffer."""
        return replace(self, handover_slots=10_000, hub_buffer=1e12)

    def no_spillback(self):
        """Finite handover capacity, but the hub queue never reaches the street."""
        return replace(self, hub_buffer=1e12)

    def no_failures(self):
        return replace(self, failure_rate_per_hour=0.0)


def _speed(free_speed, accumulation, jam):
    return free_speed * max(0.0, 1.0 - accumulation / jam)


def simulate(p: HandoverParams, demand_per_hour: float):
    """Simulate one shift at constant demand; return steady-state averages."""
    rng = np.random.default_rng(p.seed)
    dt = 1.0  # minute
    n_c = 0.0          # parcels in the courier layer
    queue = 0.0        # parcels waiting at the hub (buffer + curb)
    up = p.robots      # working robots
    busy = 0.0         # robots on a round trip
    down_clock = []    # remaining repair minutes of failed robots
    p_fail = p.failure_rate_per_hour / 60.0 * dt
    rec = []
    for t in range(p.horizon_min):
        # Breakdowns among busy and idle working robots, and repairs.
        fails = rng.binomial(int(up), p_fail) if up > 0 else 0
        if fails:
            busy_lost = min(busy, fails * busy / max(up, 1))
            busy -= busy_lost          # stranded parcels are recovered off-model
            up -= fails
            down_clock += list(rng.exponential(p.mttr_hours * 60.0, fails))
        down_clock = [c - dt for c in down_clock]
        repaired = sum(c <= 0 for c in down_clock)
        down_clock = [c for c in down_clock if c > 0]
        up += repaired

        # Courier layer: effective accumulation includes the curb queue.
        curb = max(0.0, queue - p.hub_buffer)
        n_eff = n_c + p.spillback_weight * curb
        v_c = _speed(p.courier_free_speed_kmh, n_eff, p.courier_jam_accumulation)
        out_c = min(n_c, n_c * v_c / 60.0 / p.courier_trip_km * dt)
        n_c += demand_per_hour / 60.0 * dt - out_c
        queue += out_c

        # Robot layer: round trip time depends on robot accumulation.
        v_r = _speed(p.robot_free_speed_kmh, busy, p.robot_jam_accumulation)
        round_trip_min = 2 * p.robot_trip_km / max(v_r, 1e-6) * 60.0
        returned = min(busy, busy / round_trip_min * dt)
        busy -= returned
        delivered = returned
        idle = max(0.0, up - busy)

        # Handover: limited by slots, by idle robots and by the queue.
        # Vans double-parked on the curb block access to the loading bays.
        curb = max(0.0, queue - p.hub_buffer)
        slots = p.handover_slots * max(0.0, 1.0 - curb / p.curb_blocking_scale)
        transfer = min(queue, slots * p.parcels_per_slot_min * dt, idle)
        queue -= transfer
        busy += transfer

        rec.append((t, n_c, queue, curb, busy, delivered, up))
    a = np.array(rec)[p.warmup_min:]
    return {
        "demand_per_hour": demand_per_hour,
        "throughput_per_hour": a[:, 5].mean() * 60.0 / dt,
        "courier_accumulation": a[:, 1].mean(),
        "hub_queue": a[:, 2].mean(),
        "curb_queue": a[:, 3].mean(),
        "robot_accumulation": a[:, 4].mean(),
        "robots_up": a[:, 6].mean(),
    }


def sweep(p: HandoverParams, demands):
    return [simulate(p, d) for d in demands]
