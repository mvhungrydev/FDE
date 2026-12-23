"""Generate synthetic flights shaped like BTS on-time performance records.

Columns follow the BTS TranStats download. Delays propagate along each aircraft's day:
a late arrival eats the turn time, and what is left over becomes LATE_AIRCRAFT_DELAY on
the next leg. Run: python data/make_data.py
"""

import csv
import random
from datetime import date, timedelta

random.seed(2026)
AIRPORTS = ["DFW", "ORD", "ATL", "DEN", "LAX"]
BLOCK = {
    frozenset(p): m
    for p, m in [
        (("DFW", "ORD"), 150),
        (("DFW", "ATL"), 130),
        (("DFW", "DEN"), 125),
        (("DFW", "LAX"), 195),
        (("ORD", "ATL"), 125),
        (("ORD", "DEN"), 160),
        (("ORD", "LAX"), 255),
        (("ATL", "DEN"), 190),
        (("ATL", "LAX"), 290),
        (("DEN", "LAX"), 150),
    ]
}
TAILS = [f"N{100 + i}LS" for i in range(10)]
start = date(2026, 9, 1)
rows = []
for day in range(91):
    d = start + timedelta(days=day)
    stormy = {a for a in AIRPORTS if random.random() < (0.18 if a in ("ORD", "DFW") else 0.07)}
    for tail in TAILS:
        here, clock, prev_arr_delay = random.choice(AIRPORTS), 6 * 60 + random.randint(0, 60), 0
        turn = 0
        for leg in range(4):
            dest = random.choice([a for a in AIRPORTS if a != here])
            block = BLOCK[frozenset((here, dest))]
            dep = clock
            arr = dep + block
            if arr >= 24 * 60:  # no red-eyes: the aircraft's day ends here
                break
            slack = 0 if leg == 0 else turn
            late_aircraft = max(0, prev_arr_delay - slack) if leg else 0
            weather = random.randint(20, 120) if here in stormy and random.random() < 0.6 else 0
            nas = random.randint(10, 45) if dest in stormy and random.random() < 0.5 else 0
            carrier = random.randint(15, 90) if random.random() < 0.08 else 0
            security = random.randint(15, 30) if random.random() < 0.005 else 0
            dep_delay = late_aircraft + weather + carrier + security + random.randint(-5, 5)
            arr_delay = dep_delay + nas + random.randint(-12, 8)
            causes = dict(
                CARRIER_DELAY=carrier,
                WEATHER_DELAY=weather,
                NAS_DELAY=nas,
                SECURITY_DELAY=security,
                LATE_AIRCRAFT_DELAY=late_aircraft,
            )
            if arr_delay < 15:  # BTS reports causes only for flights 15+ minutes late
                causes = dict.fromkeys(causes, "")
            rows.append(
                dict(
                    FL_DATE=d.isoformat(),
                    OP_CARRIER="LS",
                    TAIL_NUM=tail,
                    OP_CARRIER_FL_NUM=1000 + TAILS.index(tail) * 10 + leg,
                    ORIGIN=here,
                    DEST=dest,
                    CRS_DEP_TIME=f"{dep // 60:02d}{dep % 60:02d}",
                    CRS_ARR_TIME=f"{arr // 60:02d}{arr % 60:02d}",
                    CRS_ELAPSED_TIME=block,
                    DEP_DELAY=dep_delay,
                    ARR_DELAY=arr_delay,
                    WEATHER_FORECAST_BAD=int(here in stormy or dest in stormy),
                    **causes,
                )
            )
            turn = random.choice([35, 45, 60, 90])
            here, clock, prev_arr_delay = dest, arr + turn, max(0, arr_delay)
with open("data/flights.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(len(rows), "flights")
