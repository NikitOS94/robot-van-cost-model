from vrcm.handover import HandoverParams, simulate


def test_low_demand_is_served_in_all_cases():
    p = HandoverParams()
    for q in (p, p.no_spillback(), p.no_handover_limit()):
        assert abs(simulate(q, 60)["throughput_per_hour"] - 60) < 2


def test_handover_capacity_bounds_throughput():
    p = HandoverParams()
    cap = p.handover_slots * p.parcels_per_slot_min * 60
    r = simulate(p.no_spillback(), 300)
    assert abs(r["throughput_per_hour"] - cap) < 2
    assert simulate(p.no_handover_limit(), 300)["throughput_per_hour"] > cap + 50


def test_kerb_spillback_makes_throughput_fall_past_capacity():
    p = HandoverParams()
    cap = p.handover_slots * p.parcels_per_slot_min * 60
    assert simulate(p, 200)["throughput_per_hour"] < 0.5 * cap
