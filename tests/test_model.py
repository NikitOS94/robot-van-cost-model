import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vrcm import (Params, UpTimePool, evaluate, van_only, naive_plan, aware_plan,
                  steady_state_availability, expected_up_fraction_in_shift, simulate_up_fraction)


def test_steady_state_availability():
    p = Params(failure_rate_per_hour=0.02, mttr_hours=24)
    assert math.isclose(steady_state_availability(p), 50 / 74)


def test_no_failures_means_full_uptime():
    p = Params(failure_rate_per_hour=0.0)
    up, fails = simulate_up_fraction(p, 5, 10, np.random.default_rng(0))
    assert np.all(up == 1.0) and fails.sum() == 0


def test_short_repairs_match_closed_form():
    # with repairs far shorter than the gap between shifts, days are nearly independent
    p = Params(failure_rate_per_hour=0.05, mttr_hours=1.0)
    up, _ = simulate_up_fraction(p, 50, 400, np.random.default_rng(3))
    assert abs(up.mean() - expected_up_fraction_in_shift(p)) < 0.01


def test_van_only_cost():
    p = Params().ideal()
    res = van_only(p, UpTimePool(p, n_robots=1, n_days=1))
    vans = math.ceil(p.parcels_per_day / (p.van_parcels_per_hour * p.shift_hours))
    expected = vans * (p.van_fixed_per_day + p.van_cost_per_hour * p.shift_hours) / p.parcels_per_day
    assert res.vans == vans and math.isclose(res.cost_per_parcel, expected)


def test_aware_never_worse_than_naive():
    for lam, mttr in [(0.005, 12), (0.02, 24), (0.04, 48)]:
        p = Params(failure_rate_per_hour=lam, mttr_hours=mttr).breakdowns_only()
        pool = UpTimePool(p)
        assert aware_plan(p, pool).cost_per_parcel <= naive_plan(p, pool).cost_per_parcel + 1e-9


def test_failures_raise_cost_of_a_fixed_fleet():
    base = Params().ideal()
    worse = base.with_(failure_rate_per_hour=0.04)
    a = evaluate(base, UpTimePool(base), robots=10, u_plan=1.0).cost_per_parcel
    b = evaluate(worse, UpTimePool(worse), robots=10, u_plan=1.0).cost_per_parcel
    assert b > a


def test_calibrated_failure_rate_matches_reported_breakdowns():
    # about 1.5 breakdowns a day across 41 robots on 10-hour shifts
    p = Params()
    assert abs(p.failure_rate_per_hour * 41 * p.shift_hours - 1.5) < 0.05


def test_breakdowns_only_reproduces_v1_baseline():
    # with transport delays off and the v1 failure rate, results match v1 exactly
    p = Params(failure_rate_per_hour=0.02).breakdowns_only()
    pool = UpTimePool(p)
    assert math.isclose(naive_plan(p, pool).cost_per_parcel, 3.628, abs_tol=1e-3)
    assert math.isclose(van_only(p, pool).cost_per_parcel, 3.06, abs_tol=1e-9)


def test_delays_reduce_robot_deliveries():
    calm = Params().breakdowns_only()
    busy = calm.with_(robot_access_delay_min=8.0, robot_loading_wait_min=8.0)
    a = evaluate(calm, UpTimePool(calm), robots=20, u_plan=1.0)
    b = evaluate(busy, UpTimePool(busy), robots=20, u_plan=1.0)
    assert b.stranded_per_day > a.stranded_per_day and b.cost_per_parcel > a.cost_per_parcel


def test_aware_never_worse_than_naive_full_model():
    p = Params()
    pool = UpTimePool(p)
    assert aware_plan(p, pool).cost_per_parcel <= naive_plan(p, pool).cost_per_parcel + 1e-9


def test_traffic_makes_van_only_costlier_or_later():
    p = Params().ideal()
    q = p.with_(van_traffic_cv=0.3)
    pool = UpTimePool(p, n_robots=1, n_days=1)
    assert van_only(q, pool).cost_per_parcel > van_only(p, pool).cost_per_parcel
