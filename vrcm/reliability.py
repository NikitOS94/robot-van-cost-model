"""Robot reliability: analytical availability and a Monte Carlo shift simulation.

Each robot alternates between UP and DOWN states. Time to failure while
operating is exponential with rate lambda; repair time is exponential with
mean MTTR (an alternating renewal process).
"""
import numpy as np

from .params import Params


def steady_state_availability(p: Params) -> float:
    """Long-run share of time a robot is up: MTBF / (MTBF + MTTR)."""
    if p.failure_rate_per_hour <= 0:
        return 1.0
    mtbf = 1.0 / p.failure_rate_per_hour
    return mtbf / (mtbf + p.mttr_hours)


def expected_up_fraction_in_shift(p: Params) -> float:
    """Expected share of a shift a robot is up, given it starts the shift up.

    For the two-state Markov chain with failure rate a and repair rate b,
    P(up at t | up at 0) = b/(a+b) + a/(a+b) * exp(-(a+b) t). Averaging over
    [0, H] gives the closed form below.
    """
    a = p.failure_rate_per_hour
    if a <= 0:
        return 1.0
    b = 1.0 / p.mttr_hours
    s = a + b
    h = p.shift_hours
    return b / s + (a / s) * (1.0 - np.exp(-s * h)) / (s * h)


def simulate_up_fraction(p: Params, n_robots: int, n_days: int, rng: np.random.Generator):
    """Simulate per-robot up-time fractions and failure counts over many shifts.

    Shifts start every 24 h. A repair that is not finished by the end of a
    shift continues overnight; a robot still in repair at the next shift start
    stays down until the repair ends.
    Returns (up_fraction[n_days, n_robots], failures[n_days, n_robots]).
    """
    a = p.failure_rate_per_hour
    h = p.shift_hours
    up_frac = np.ones((n_days, n_robots))
    fails = np.zeros((n_days, n_robots), dtype=int)
    if a <= 0 or n_robots == 0:
        return up_frac, fails
    remaining_repair = np.zeros(n_robots)
    for d in range(n_days):
        for r in range(n_robots):
            t = 0.0
            up_time = 0.0
            # carry-over repair from previous day (24 h elapsed since last shift start)
            if remaining_repair[r] >= h:
                # down for the whole shift; a full day passes before the next one
                up_frac[d, r] = 0.0
                remaining_repair[r] = max(0.0, remaining_repair[r] - 24.0)
                continue
            if remaining_repair[r] > 0:
                t = remaining_repair[r]
                remaining_repair[r] = 0.0
            while t < h:
                ttf = rng.exponential(1.0 / a)
                if t + ttf >= h:
                    up_time += h - t
                    break
                up_time += ttf
                t += ttf
                fails[d, r] += 1
                rep = rng.exponential(p.mttr_hours)
                if t + rep >= h:
                    remaining_repair[r] = max(0.0, t + rep - 24.0)
                    break
                t += rep
            up_frac[d, r] = up_time / h
    return up_frac, fails
