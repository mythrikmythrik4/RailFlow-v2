"""Sample (fictional) stations, routes and trains. Edit this file to add more trains."""

# Each corridor: list of (station, minutes from start, km from start)
CORRIDORS = {
    "mys": [("Bengaluru", 0, 0), ("Ramanagara", 45, 46), ("Mandya", 85, 93), ("Mysuru", 140, 139)],
    "che": [("Bengaluru", 0, 0), ("Bangarapet", 65, 70), ("Jolarpettai", 130, 145), ("Katpadi", 200, 229), ("Chennai", 320, 359)],
    "hbl": [("Bengaluru", 0, 0), ("Tumakuru", 60, 70), ("Arsikere", 150, 166), ("Davangere", 280, 325), ("Hubballi", 420, 469)],
    "hyd": [("Bengaluru", 0, 0), ("Hindupur", 90, 100), ("Anantapur", 210, 213), ("Kurnool", 370, 390), ("Hyderabad", 600, 575)],
    "mng": [("Bengaluru", 0, 0), ("Hassan", 190, 183), ("Sakleshpur", 250, 226), ("Subrahmanya Road", 390, 281), ("Mangaluru", 540, 383)],
    "mum": [("Bengaluru", 0, 0), ("Hubballi", 420, 469), ("Belagavi", 570, 610), ("Pune", 990, 1030), ("Mumbai", 1200, 1220)],
    "del": [("Bengaluru", 0, 0), ("Hyderabad", 560, 575), ("Nagpur", 1060, 1150), ("Bhopal", 1420, 1500), ("Delhi", 2040, 2180)],
    "koc": [("Bengaluru", 0, 0), ("Salem", 190, 205), ("Erode", 250, 268), ("Coimbatore", 350, 368), ("Kochi", 590, 560)],
}

# Rupees per km, and a fixed Tatkal charge, for each class
CLASSES = {
    "SL": {"name": "Sleeper", "rate": 0.55, "tatkal": 120},
    "3A": {"name": "AC 3 Tier", "rate": 1.45, "tatkal": 350},
    "2A": {"name": "AC 2 Tier", "rate": 2.05, "tatkal": 450},
    "CC": {"name": "AC Chair Car", "rate": 1.30, "tatkal": 200},
    "EC": {"name": "Executive Chair", "rate": 2.40, "tatkal": 400},
    "2S": {"name": "Second Sitting", "rate": 0.40, "tatkal": 40},
}

# Train templates: look (art), colours, classes with seat capacity, speed factor
TEMPLATES = {
    "bolt":      {"label": "Semi High Speed", "art": "nose",   "c1": "#f4f7fb", "c2": "#1f5fd1", "classes": {"CC": 78, "EC": 24}, "speed": 0.82},
    "royal":     {"label": "Premium Night",   "art": "loco",   "c1": "#b3263a", "c2": "#f2c14e", "classes": {"3A": 64, "2A": 46}, "speed": 0.88},
    "century":   {"label": "Day Premium",     "art": "nose",   "c1": "#2557a7", "c2": "#9fd3ff", "classes": {"CC": 72, "EC": 20}, "speed": 0.9},
    "superfast": {"label": "Superfast",       "art": "loco",   "c1": "#d9541e", "c2": "#fff1d6", "classes": {"SL": 72, "3A": 48, "2A": 24}, "speed": 1.0},
    "intercity": {"label": "Intercity",       "art": "double", "c1": "#12806a", "c2": "#c8f3e6", "classes": {"2S": 108, "CC": 60}, "speed": 1.02},
    "heritage":  {"label": "Heritage Mail",   "art": "steam",  "c1": "#2c2f3a", "c2": "#c0392b", "classes": {"SL": 60, "2S": 90}, "speed": 1.25},
}

# (number, name, corridor, template, departure "HH:MM", reverse direction?)
_T = [
    ("90101", "Deccan Demo Express", "mys", "superfast", "06:15", False),
    ("90102", "Garden City Demo", "mys", "intercity", "10:30", False),
    ("90103", "Coastal Demo Express", "mys", "heritage", "18:10", False),
    ("90104", "Palace Demo Bolt", "mys", "bolt", "05:45", False),
    ("90105", "Sandalwood Demo Intercity", "mys", "intercity", "14:00", True),
    ("90106", "Chamundi Demo Mail", "mys", "heritage", "07:00", True),
    ("90201", "Marina Demo Bolt", "che", "bolt", "05:50", False),
    ("90202", "Coromandel Demo Century", "che", "century", "16:20", False),
    ("90203", "Temple City Demo Superfast", "che", "superfast", "22:40", False),
    ("90204", "Silk Route Demo Intercity", "che", "intercity", "08:00", True),
    ("90205", "Night Star Demo", "che", "royal", "23:15", True),
    ("90301", "Tungabhadra Demo Express", "hbl", "superfast", "07:30", False),
    ("90302", "Cotton County Demo Century", "hbl", "century", "13:00", False),
    ("90303", "Kittur Demo Mail", "hbl", "heritage", "21:00", True),
    ("90304", "Davangere Demo Bolt", "hbl", "bolt", "05:40", True),
    ("90401", "Charminar Demo Rajwada", "hyd", "royal", "19:00", False),
    ("90402", "Golconda Demo Superfast", "hyd", "superfast", "17:25", False),
    ("90403", "Pearl Line Demo Bolt", "hyd", "bolt", "06:00", True),
    ("90501", "Western Ghats Demo Express", "mng", "superfast", "20:30", False),
    ("90502", "Monsoon Demo Intercity", "mng", "intercity", "07:10", False),
    ("90503", "Netravati Demo Mail", "mng", "heritage", "21:45", True),
    ("90601", "Sahyadri Demo Royale", "mum", "royal", "14:30", False),
    ("90602", "Gateway Demo Superfast", "mum", "superfast", "08:45", True),
    ("90603", "Udyan Demo Mail", "mum", "heritage", "20:10", False),
    ("90701", "Capital Demo Rajwada", "del", "royal", "20:00", False),
    ("90702", "Grand Trunk Demo Superfast", "del", "superfast", "19:20", True),
    ("90801", "Kaveri Demo Bolt", "koc", "bolt", "05:10", False),
    ("90802", "Spice Coast Demo Express", "koc", "superfast", "20:15", False),
    ("90803", "Backwater Demo Century", "koc", "century", "06:30", True),
    ("90900", "Tatkal Rush Demo Special", "mys", "royal", "08:00", False),
]
# Very few seats on this one, so that the waiting list is easy to demonstrate
SMALL_CAPACITY = {"90900": {"3A": 2, "2A": 1}}

STATIONS = sorted({s for stops in CORRIDORS.values() for s, _, _ in stops})


def build_trains():
    trains = {}
    for no, name, cor, tpl, dep, rev in _T:
        t = TEMPLATES[tpl]
        stops = CORRIDORS[cor]
        if rev:
            end_min, end_km = stops[-1][1], stops[-1][2]
            stops = [(s, end_min - m, end_km - k) for s, m, k in reversed(stops)]
        h, m = map(int, dep.split(":"))
        route = []
        for station, mins, km in stops:
            total = h * 60 + m + round(mins * t["speed"])
            route.append({"station": station, "time": f"{total // 60 % 24:02d}:{total % 60:02d}",
                          "minutes": total, "day": total // 1440 + 1, "km": km})
        trains[no] = {"no": no, "name": name, "tpl": tpl, **t, "route": route,
                      "classes": SMALL_CAPACITY.get(no, t["classes"])}
    return trains


TRAINS = build_trains()


def leg(train, src, dst):
    """Details of travel from src to dst on this train, or None if it does not serve that leg."""
    names = [r["station"] for r in train["route"]]
    if src not in names or dst not in names or names.index(src) >= names.index(dst):
        return None
    a, b = train["route"][names.index(src)], train["route"][names.index(dst)]
    mins = b["minutes"] - a["minutes"]
    return {"dep": a["time"], "arr": b["time"], "km": b["km"] - a["km"],
            "duration": f"{mins // 60}h {mins % 60:02d}m", "next_day": b["day"] - a["day"]}


def fare(cls, km):
    c = CLASSES[cls]
    return int(round(max(km * c["rate"], 60) + c["tatkal"]))
