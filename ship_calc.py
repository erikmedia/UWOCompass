"""Free-style shipbuilding estimate."""
import math

# (label, slot in the data, needed for a new build)
SLOTS = (("Hull", "hull", True), ("Main sail", "sail", True), ("Gun port", "gun", True),
         ("Armament 1", "arm", False), ("Armament 2", "arm", False))
DURABILITY, VSAIL, HSAIL, ROW, WAVE = 0, 1, 2, 3, 5
LOAD_PENALTY = {VSAIL: -5, HSAIL: -5, ROW: -1, WAVE: -1}  # per % of load changed beyond your limit

# (name, boost, counts as equipment)
BOOSTS = (("Shipwright's saw", 1, True), ("Pirate's Sword", 1, True), ("Sea Monster's Ring", 2, True), ("Enrique's clothes", 2, True), ("José's clothes", 2, True),
          ("Secrets of Shipbuilding", 1, True), ("Speckler Chocolate", 1, True),
          ("Shipwright job", 1, False), ("Aide (e.g. Igor, Venice)", 1, False),
          ("Shipbuilding Instruction Memo", 1, False), ("Trading district facility effect", 1, False),
          ("Emperor election effect", 1, False))
EQUIPMENT_CAP, BOOST_CAP, RANK_CAP = 4, 9, 20
# (name, % extra skill proficiency, for one hour)
CHARMS = (("Thunder Beast's Charm", 10), ("Thunder King's Charm", 30), ("Thunder God's Charm", 50))


def proficiency_gain(rank, days, percent=0):
    """Shipbuilding proficiency for one finished order: your own rank (no boosts) x build days x 0.525."""
    return rank * days * 525 * (100 + percent) // 100000


def boosted_rank(rank, names):
    """(rank with boosts, boost counted) for the BOOSTS named."""
    chosen = [b for b in BOOSTS if b[0] in names]
    equipment = min(EQUIPMENT_CAP, sum(b[1] for b in chosen if b[2]))
    boost = min(BOOST_CAP, equipment + sum(b[1] for b in chosen if not b[2]))
    total = min(RANK_CAP, rank + boost)
    return total, total - rank


def parts_for(parts, slot, ship_class):
    """Parts of a slot that fit the ship's size (all of the slot if none is marked for it)."""
    size = "L" if int(ship_class) <= 80 else "S" if int(ship_class) <= 120 else "H"
    every = [p for p in parts if p["slot"] == slot]
    return [p for p in every if not p["sizes"] or size in p["sizes"]] or every


def calculate(ship, limits, chosen, material=None, proficiency=None, excess=0):
    """One row per stat: (index, base, parts min, parts max, class limit, expected, low, high).

    chosen: {slot position: part}. material only applies to a new build. proficiency is the
    ship's sailing proficiency (its class number is the maximum), which scales the limit.
    """
    maximum = int(ship["class"])
    proficiency = maximum if proficiency is None else max(0, min(maximum, proficiency))
    base = list(ship["base"])
    if material:
        for i, key in ((DURABILITY, "durability"), (VSAIL, "vsail"), (HSAIL, "hsail")):
            base[i] = base[i] * material[key] // 100
    low, high = [0] * len(base), [0] * len(base)
    for part in chosen.values():
        for key, (least, most) in part["stats"].items():
            low[int(key)] += least
            high[int(key)] += most
    rows = []
    for i, value in enumerate(base):
        limit = limits[i]
        cap = limit * proficiency // maximum if maximum else limit
        penalty = LOAD_PENALTY.get(i, 0) * excess if chosen else 0
        expected = min(math.floor((low[i] + high[i]) / 2 + 0.5), cap)
        if value or low[i] or high[i] or limit:
            rows.append((i, value, low[i], high[i], cap, value + expected + penalty,
                         value + min(low[i], cap) + penalty, value + min(high[i], cap) + penalty))
    return rows


def missing(chosen, new_build):
    """What the choice of parts still lacks, or ""."""
    if new_build:
        return "" if all(i in chosen for i, s in enumerate(SLOTS) if s[2]) else \
            "A new build needs a hull, a main sail and a gun port."
    return "" if sum(i in chosen for i in range(1, len(SLOTS))) >= 2 else "An upgrade needs at least 2 parts."
