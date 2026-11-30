# Robot–van cost model: when do delivery robots pay off?

> **New (Nov 2026):** a prototype that couples a courier layer and a robot layer through a handover queue, in the spirit of the macroscopic fundamental diagram. See [Prototype extension](#prototype-extension-two-layers-coupled-by-a-handover-queue).

A small, transparent model of a last-mile zone served by vans and sidewalk
delivery robots. Robots break down and wait for repair, and both robots and
vans lose time to transport unavailability: road traffic, access delays at
crossings, building entrances and lifts, waiting to be loaded, and waiting for
the recipient at handover. The model asks:

1. When does a mixed van–robot fleet stop being cheaper than vans alone?
2. How much does it cost to plan the fleet as if robots never fail and never wait?

Motivation: I ran a 41-robot sidewalk delivery programme at a national postal
operator (18,000+ parcels, 99% on time). The pilot was judged a success; the
robots are now used for internal logistics at special sites. Operating it
showed that pilot "free-flow" rates overstate what robots deliver in a real
day: they break down (about 1.5 breakdowns a day across 41 robots), queue to
be loaded, wait at crossings and lifts, and wait for recipients. Routing models
that treat the robot fleet as always available and always on schedule can
recommend automation that does not survive contact with operations. This
repository is a first, deliberately simple step towards disruption-aware fleet
planning.

> **One parameter is calibrated; the rest are illustrative placeholders.** The
> breakdown rate is set from an operator-reported figure (about 1.5 breakdowns
> a day across 41 robots on 10-hour shifts, i.e. 0.0037 per robot-hour). The
> delay values (access, loading, handover, no-shows) are my estimates and match
> my experience running the programme, but they are not measured data. Costs
> and repair time are plausible orders of magnitude. The numbers below show how the model behaves,
> not what any real fleet costs.

## Model

**Reliability.** Each robot alternates between up and down. Time to failure
while operating is exponential (rate λ per robot-hour); repair time is
exponential with mean MTTR. Shifts start every 24 h and unfinished repairs
carry over. The expected up-time within a shift has a closed form
(`expected_up_fraction_in_shift`), and the Monte Carlo simulation
(`simulate_up_fraction`) is checked against it in the tests.

**Transport unavailability.** A robot trip takes 30 minutes at the pilot
"free-flow" rate. On a real day each trip also loses time to
* access delays (curbs, crossings, entrances, lifts),
* waiting to be loaded at the hub or mother van,
* waiting for the recipient at handover.
Access and loading delays have a day-level component shared by the whole fleet
(bad weather, crowds, hub congestion) and a robot-level component. A share of
recipients do not show up; the parcel goes back and is redelivered next day.
Van rates already include typical traffic, so for vans only the day-to-day
variation in traffic is modelled (a multiplier on driving time), plus a smaller
no-show share.

**Planning stage.** Choose the number of robots R, reserve vans, and the
planned load per robot. Robots can serve only an eligible share of parcels.
Vans take the rest.

**Operating stage.** Parcels robots cannot reach are absorbed by spare van
capacity first (vans serve their own load first); the rest go to costly
recourse, and a share arrives late. Failed handovers are redelivered and count
as late.

**Daily cost.** Vans, robots (amortised capex, opex, planned maintenance),
remote supervision, repairs, recourse, redelivery and late penalties. Output:
expected cost per parcel and on-time rate over 300 simulated days.

**Policies.**
* *Vans only*: R = 0.
* *Naive*: sizes the fleet as if robots never fail and never wait, then is
  evaluated with breakdowns and delays.
* *Disruption-aware*: searches R, reserve vans and planned load per robot
  against simulated breakdowns and delays. The naive plan is always one of its
  candidates, so it can never be worse on the same random draws.

## Results with the default parameters

Adding disruptions one at a time (`results/decomposition.csv`):

| Scenario | Vans only, USD/parcel | Naive plan vs vans only | Naive on time | Aware plan vs vans only |
|---|---|---|---|---|
| Breakdowns only (calibrated) | 3.06 | −4% | 99.1% | −6% (25 robots) |
| + road traffic (vans) | 3.14 | −5% | 98.3% | −6% (25 robots) |
| + robot access delays | 3.21 | +4% | 95.8% | −4% (29 robots) |
| + loading waits | 3.22 | +15% | 93.2% | 0% (10 robots) |
| + handover waits and no-shows (full model) | 3.38 | **+23%** | 87.7% | 0% (no robots) |

At the calibrated breakdown rate, breakdowns alone do not sink the business
case: robots still save about 5%. What sinks the naive plan is time lost
around each trip. With about 12 extra minutes per 30-minute trip (illustrative),
the naive plan, which keeps 23 robots and drops to 3 vans, costs 23% more than
vans alone and delivers only 88% of parcels on time. A planner who accounts for
the same delays keeps the vans and buys few or no robots.

The research question this points to is not only "how often do robots fail",
but "how much of the robot's day is spent waiting, and who controls that time":
curb and crossing design, building access, loading at the mother van, and
handover rules.

The figure below sweeps failure rate and repair time with all delays switched
on (`results/breakeven.csv`). With these delay defaults robots never beat vans,
and the extra cost of naive planning rises from 18% (robots that never fail)
to 30% (calibrated failure rate, four-day repairs). To see the breakdown-only
picture, run the sweep on `Params().breakdowns_only()`.

![Break-even maps](results/breakeven.png)

## Prototype extension: two layers coupled by a handover queue

`vrcm/handover.py` is a first step from one delivery zone to a network-level
view of logistics run by chains of people and machines. Two layers are coupled
at a hub:

* a **courier layer** (people with vans or bikes) carries parcels to the hub;
  its speed falls with the number of parcels in transit, as in a
  macroscopic fundamental diagram (MFD);
* a **robot layer** carries parcels from the hub to recipients; robots break
  down at the calibrated pilot rate and slow down as sidewalk accumulation grows;
* the **handover** is a queue served by a few loading slots, and only when an
  idle working robot is available. When the queue overflows the hub buffer,
  waiting vans stand on the curb: they add to the courier layer's accumulation
  and block access to the loading slots (spillback).

`python run_handover.py` sweeps demand for three cases (under a minute) and
writes `results/handover_sweep.csv` and `results/handover.png`.

![Handover prototype](results/handover.png)

With illustrative parameters:

* if the handover never binds, the network delivers up to about 230 parcels/h
  (the robot fleet limit);
* with four loading slots, throughput is capped at the handover capacity
  (120 parcels/h) even though both the road and the robot fleet could carry more;
* with curb spillback, throughput does not just plateau: once demand passes the
  handover capacity, the curb queue blocks the slots and slows the courier
  layer, and delivered parcels fall sharply (110/h at a demand of 130/h, about
  26/h at 150/h). The network-level production curve rises, peaks and collapses.

At the calibrated failure rate breakdowns barely move these curves over one
shift; the handover, not the vehicles, sets the limit here. This is a
stylised fluid model: the collapse to near zero comes from treating the curb
queue as total blocking. The research questions it points to are whether real
multi-layer delivery networks have well-defined production curves, whether
handover capacity bounds them, and whether metering flows into the hub
(perimeter-style control) can keep the system below the collapse point.

## Run

```bash
pip install -r requirements.txt
python run.py          # writes results/summary.csv, decomposition.csv, breakeven.csv, breakeven.png (about 10 min)
python -m pytest -q    # 11 tests
```

Change parameters in `vrcm/params.py`, or in code:

```python
from vrcm import Params, UpTimePool, aware_plan, naive_plan
p = Params(robot_loading_wait_min=2, robot_no_show_share=0.03)
pool = UpTimePool(p)
print(naive_plan(p, pool), aware_plan(p, pool))
```

`Params().ideal()` switches off all disruptions; `Params().breakdowns_only()`
keeps only breakdowns (with `failure_rate_per_hour=0.02` it reproduces the
first version of this model exactly; see the tests).

## Calibration

Replace the defaults with values from operations data or published pilots:
robot trip time split into travel, access, loading and handover; no-show rate;
van stops per hour and its day-to-day spread; robot price and service life;
robots per remote supervisor; failure rate and repair time; cost of recovering
a stranded parcel. Report the source of each value next to it.

## Limitations and next steps

* No routing: work is measured in parcels per hour, not routes. The next step
  is to embed breakdowns and delays in a vehicle routing problem with time
  windows (vans plus robots), solved with a matheuristic.
* Delays are gamma-distributed with a shared day factor; real delays cluster by
  location and time of day, and access delays depend on infrastructure that a
  city can change.
* Failures are independent and memoryless; real failures cluster (weather,
  vandalism, software releases) and depend on robot age.
* Recourse is a fixed cost per parcel; in a routing model it becomes
  re-routing of the remaining van tours.
* One zone, one day type; no demand uncertainty.

## License

MIT
