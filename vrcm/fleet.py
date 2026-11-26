"""Daily cost of a mixed van-robot fleet under robot failures.

Planning stage (before the shift): choose the number of robots R and reserve
vans. Each robot is planned to carry L parcels; vans carry the rest.
Operating stage (during the shift): robots fail at random. Parcels a failed
robot cannot deliver are first absorbed by spare van capacity, the rest go to
costly recourse (ad hoc pick-up). A share of stranded parcels arrives late.

Two planning policies are compared:
  * naive  - plans robot loads as if robots never fail (u_plan = 1);
  * aware  - plans with the expected up-time fraction and picks the fleet
             (robots, reserve vans) that minimises expected cost.
"""
from dataclasses import dataclass
import math

import numpy as np

from .params import Params
from .reliability import simulate_up_fraction


@dataclass
class Result:
    robots: int
    vans: int
    reserve_vans: int
    cost_per_parcel: float
    on_time_rate: float
    stranded_per_day: float


class UpTimePool:
    """Simulated robot-day outcomes, reused to evaluate many fleet plans."""

    def __init__(self, p: Params, n_robots: int = 20, n_days: int = 200, seed: int = 1):
        rng = np.random.default_rng(seed)
        up, fails = simulate_up_fraction(p, n_robots, n_days, rng)
        self.up = up.ravel()
        self.fails = fails.ravel()

    @property
    def mean_up(self) -> float:
        return float(self.up.mean())


def _day_factor(rng, n, mean, cv):
    """Day-level delay draws with the given mean and coefficient of variation."""
    if mean <= 0:
        return np.zeros(n)
    if cv <= 0:
        return np.full(n, mean)
    k = 1.0 / cv ** 2
    return rng.gamma(k, mean / k, size=n)


def evaluate(p: Params, pool: UpTimePool, robots: int, u_plan: float,
             reserve_vans: int = 0, n_days: int = 300, seed: int = 7) -> Result:
    """Expected daily cost of a fleet plan under failures and transport delays.

    u_plan scales the nominal robot capacity used at planning time (1.0 = plan
    at the free-flow pilot rate). Robot capacity on a given day falls with
    breakdowns, access delays, loading waits and handover waits; recipient
    no-shows send parcels back. Van capacity varies with road traffic.
    Parcels robots cannot deliver go to spare van capacity first, then to
    recourse; failed deliveries are redelivered next day.
    """
    rng = np.random.default_rng(seed)
    h = p.shift_hours
    van_cap_nom = p.van_parcels_per_hour * h
    robot_cap = p.robot_parcels_per_hour * h          # nominal, free-flow
    trip_min = 60.0 / p.robot_parcels_per_hour

    eligible = p.robot_eligible_share * p.parcels_per_day
    load = robot_cap * u_plan                         # planned parcels per robot
    robot_total = min(robots * load, eligible)
    per_robot = robot_total / robots if robots else 0.0
    van_load = p.parcels_per_day - robot_total
    vans = math.ceil(van_load / van_cap_nom - 1e-9) + reserve_vans

    # Day-level shocks shared by the fleet.
    access_day = _day_factor(rng, n_days, p.robot_access_delay_min, p.robot_access_cv)
    loading_day = _day_factor(rng, n_days, p.robot_loading_wait_min, p.robot_loading_cv)
    if p.van_traffic_cv > 0:
        traffic = _day_factor(rng, n_days, 1.0, p.van_traffic_cv)
    else:
        traffic = np.ones(n_days)
    van_time_factor = (1 - p.van_driving_share) + p.van_driving_share * traffic
    van_cap_total = vans * van_cap_nom / van_time_factor            # per day

    if robots:
        idx = rng.integers(0, pool.up.size, size=(n_days, robots))
        up = pool.up[idx]
        failures = pool.fails[idx].sum(axis=1)
        n = max(1, p.trips_per_robot_day)
        # per-robot-day averages of per-trip waits (exponential per trip)
        def robot_day(mean_by_day):
            if not np.any(mean_by_day):
                return np.zeros((n_days, robots))
            return mean_by_day[:, None] * rng.gamma(n, 1.0 / n, size=(n_days, robots))
        extra = (robot_day(access_day) + robot_day(loading_day)
                 + robot_day(np.full(n_days, p.robot_handover_wait_min)))
        cap = robot_cap * up * trip_min / (trip_min + extra)
        attempted = np.minimum(per_robot, cap)
        if p.robot_no_show_share > 0:
            no_show = rng.binomial(np.round(attempted).astype(int), p.robot_no_show_share).sum(axis=1)
        else:
            no_show = np.zeros(n_days)
        stranded = (per_robot - attempted).sum(axis=1)               # never attempted
    else:
        stranded = np.zeros(n_days)
        failures = np.zeros(n_days)
        no_show = np.zeros(n_days)

    # vans serve their own load first, then parcels robots never reached
    recourse = np.maximum(0.0, van_load + stranded - van_cap_total)
    van_short = np.maximum(0.0, van_load - van_cap_total)
    van_attempts = np.minimum(van_load + stranded, van_cap_total)
    van_no_show = van_attempts * p.van_no_show_share
    failed = no_show + van_no_show
    late = (stranded + van_short) * p.recourse_late_share + failed

    van_cost = vans * (p.van_fixed_per_day + p.van_cost_per_hour * h)
    robot_cost = robots * (p.robot_capex / p.robot_life_days + p.robot_daily_opex
                           + p.planned_maintenance_per_day)
    supervision = math.ceil(robots / p.robots_per_supervisor) * p.supervisor_cost_per_hour * h
    daily = (van_cost + robot_cost + supervision
             + failures * p.repair_cost_per_failure
             + recourse * p.recourse_cost_per_parcel
             + failed * p.redelivery_cost_per_parcel
             + late * p.late_penalty_per_parcel)
    return Result(robots, vans - reserve_vans, reserve_vans,
                  float(daily.mean() / p.parcels_per_day),
                  float(1.0 - late.mean() / p.parcels_per_day),
                  float(stranded.mean()))


def van_only(p: Params, pool: UpTimePool) -> Result:
    return evaluate(p, pool, robots=0, u_plan=1.0)


def max_useful_robots(p: Params) -> int:
    eligible = p.robot_eligible_share * p.parcels_per_day
    return math.ceil(eligible / (p.robot_parcels_per_hour * p.shift_hours * 0.2))


def naive_plan(p: Params, pool: UpTimePool) -> Result:
    """Pick R as if robots never fail or wait, then evaluate it under both."""
    ideal = p.ideal()
    ideal_pool = UpTimePool(ideal, n_robots=1, n_days=1)
    best_r = min(range(max_useful_robots(p) + 1),
                 key=lambda r: evaluate(ideal, ideal_pool, r, 1.0, n_days=1).cost_per_parcel)
    return evaluate(p, pool, best_r, u_plan=1.0)


def aware_plan(p: Params, pool: UpTimePool, max_reserve: int = 3) -> Result:
    """Search robots, reserve vans and the planned robot load under failures.

    The planned up-time fraction is searched on a grid that includes the
    simulated mean up-time and 1.0, so the naive plan is always a candidate and
    the aware plan can never be worse on the same random draws.
    """
    grid = sorted({1.0, round(pool.mean_up, 3), *np.round(np.arange(0.3, 1.0, 0.05), 2)})
    candidates = (evaluate(p, pool, r, u, k)
                  for r in range(max_useful_robots(p) + 1)
                  for k in range(max_reserve + 1)
                  for u in grid)
    return min(candidates, key=lambda res: res.cost_per_parcel)
