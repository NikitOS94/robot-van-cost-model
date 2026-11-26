"""Model parameters.

All default values are ILLUSTRATIVE placeholders chosen to be of a plausible
order of magnitude. They are not calibrated to any operator's data. Replace
them with values from published pilots or your own sources before drawing
conclusions (see README, section "Calibration").
"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Params:
    # Demand and service area
    parcels_per_day: int = 1000         # parcels to deliver in the zone per day
    shift_hours: float = 10.0           # length of the delivery shift (h)
    robot_eligible_share: float = 0.5   # share of parcels a robot can serve (distance, size)

    # Vans (driver + vehicle)
    van_cost_per_hour: float = 45.0     # driver wage + vehicle running cost (USD/h)
    van_fixed_per_day: float = 60.0     # depreciation, insurance, parking (USD/van/day)
    van_parcels_per_hour: float = 18.0  # delivered parcels per van-hour

    # Robots
    robot_capex: float = 5500.0         # purchase price (USD)
    robot_life_days: float = 900.0      # service life in operating days
    robot_parcels_per_hour: float = 2.0 # one customer per round trip
    robot_daily_opex: float = 6.0       # energy, connectivity, cleaning (USD/robot/day)
    robots_per_supervisor: int = 10     # remote supervision ratio
    supervisor_cost_per_hour: float = 25.0

    # Reliability and maintenance
    # Calibrated to one operator-reported figure: about 1.5 breakdowns a day
    # across a 41-robot fleet on 10-hour shifts -> 1.5 / (41 * 10) per robot-hour.
    failure_rate_per_hour: float = 0.0037  # lambda: failures per robot operating hour
    mttr_hours: float = 24.0             # mean time to repair (h), incl. waiting for a technician
    repair_cost_per_failure: float = 60.0
    planned_maintenance_per_day: float = 8.0  # preventive maintenance (USD/robot/day)

    # Recourse when a robot fails mid-shift
    recourse_cost_per_parcel: float = 7.0   # ad hoc van or courier pick-up of a stranded parcel
    late_penalty_per_parcel: float = 3.0    # service-failure cost for a parcel delivered late
    recourse_late_share: float = 0.5        # share of stranded parcels that end up late

    # Transport unavailability (all illustrative). Robot rates above are
    # "free-flow" pilot rates; these delays come on top of them. Van rates above
    # are long-run averages that already include typical traffic, so for vans
    # only the day-to-day variation is modelled.
    #   Robot access: kerbs, pedestrian crossings, building entrances, lifts.
    robot_access_delay_min: float = 4.0     # mean extra minutes per robot trip
    robot_access_cv: float = 0.5            # day-to-day variation, shared by the fleet
    #   Waiting to be loaded at the hub or mother van.
    robot_loading_wait_min: float = 5.0     # mean minutes per robot trip
    robot_loading_cv: float = 0.5           # day-to-day variation (hub congestion)
    #   Waiting for the recipient at handover; no-show sends the parcel back.
    robot_handover_wait_min: float = 3.0    # mean extra minutes per robot trip
    robot_no_show_share: float = 0.08       # robot cannot leave a parcel with a neighbour
    #   Road traffic for vans (day-level multiplier on driving time, mean 1).
    van_driving_share: float = 0.5          # share of van time spent driving
    van_traffic_cv: float = 0.25
    van_no_show_share: float = 0.03
    redelivery_cost_per_parcel: float = 2.5 # second attempt next day
    trips_per_robot_day: int = 16           # trips over which per-trip waits average out

    def with_(self, **kw) -> "Params":
        return replace(self, **kw)

    def ideal(self) -> "Params":
        """What a naive planner assumes: no failures, no delays, no no-shows."""
        return self.with_(failure_rate_per_hour=0.0, robot_access_delay_min=0.0,
                          robot_access_cv=0.0, robot_loading_wait_min=0.0,
                          robot_loading_cv=0.0, robot_handover_wait_min=0.0,
                          robot_no_show_share=0.0, van_traffic_cv=0.0,
                          van_no_show_share=0.0)

    def breakdowns_only(self) -> "Params":
        """Keep robot failures, switch off all transport unavailability."""
        return self.ideal().with_(failure_rate_per_hour=self.failure_rate_per_hour)
