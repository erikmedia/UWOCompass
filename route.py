"""Quest notes -> the stops to make, matched to towns and landing points."""
import re

DIRS = r"(?:north|south|east|west)(?:[- ]?(?:north|south|east|west))*"
STEP = re.compile(r"^\s*[(（]?(\d{1,2})\s*[.．)）,，･・](?!\d)\s*(.*)")
DESTINATION = re.compile(r"^\s*(?:Destination|Deliver to)\s*[:：]\s*(.+)$", re.I | re.M)


def parse_steps(notes):
    """The numbered steps (1, 2, 3 ...), else the destination line, else nothing."""
    steps, current, last = [], False, 0
    for line in (notes or "").splitlines():
        match = STEP.match(line)
        number = int(match[1]) if match else 0
        # the notes sometimes skip or repeat a number; going back means a different list
        if match and (last < number <= last + 2 if steps else number == 1) or (number == last > 1):
            last = number
            steps.append(match[2].strip())
            current = True
        elif match and steps:
            break  # the numbering started again
        elif current and line.strip() and line.strip()[0] not in "※■":
            steps[-1] += " " + line.strip()
        else:
            current = False
    if not steps:
        match = DESTINATION.search(notes or "")
        steps = [match[1].strip()] if match else []
    return steps


def normal(text):
    """One spelling for directions: "South-West" -> "Southwest"."""
    return re.sub(r"\b" + DIRS + r"\b",
                  lambda m: m[0][0] + re.sub(r"[- ]", "", m[0][1:]).lower(), text, flags=re.I)


def rewrite(text):
    """"North of Beirut" -> "North Beirut"."""
    return re.sub(r"\b((?i:{}))\s+of\s+(?=[A-Z])".format(DIRS), lambda m: m[1].capitalize() + " ", normal(text))


def _pattern(names, flags=0):
    names = sorted(names, key=len, reverse=True)  # longest first
    return re.compile(r"(?<!\w)(?:{})(?!\w)".format("|".join(map(re.escape, names))), flags) if names else None


class Places:
    def __init__(self, towns, land):
        """towns: {name: (x, y)}; land: the points of data/land.json."""
        self.towns, self.land = towns, {}
        for point in land:
            names = [point["name"], point["page"]]
            short = re.sub(r" Landing$", "", point["name"])
            names.append(short)
            match = re.match(r"({}) (.+)$".format(DIRS), short, re.I)
            if match and short != point["name"]:
                names.append("{} {} Coast".format(match[2], match[1]))
            for name in list(names):  # "Africa North Coast" is also written "north coast of (the) Africa"
                match = re.match(r"(.+) ({}) Coast$".format(DIRS), normal(name), re.I)
                if match:
                    names += ["{} coast of {}{}".format(match[2], the, match[1]) for the in ("", "the ", "Great ")]
                names.append(re.sub(r"(?i)(north|south|east|west)ern coast", r"\1 coast", name))
            for name in names:
                if not point.get("at") and re.match(r"({}) of ".format(DIRS), name, re.I):
                    continue  # "North of Pegu" has no position: keep the Pegu pin
                self.land.setdefault(rewrite(name).casefold(), point)
        self.town_pattern = _pattern(towns)
        self.land_pattern = _pattern(self.land, re.I)

    def _land_at(self, point, seen=()):
        """Where to sail for a landing point: its own position, its gate city, or the point before it."""
        if point.get("at"):
            return tuple(point["at"])
        reach = point["reach"]
        if "Gatekeeper" in reach:
            city = self.town_pattern and self.town_pattern.search(reach)
            return self.towns[city[0]] if city else None
        before = self.land.get(rewrite(reach.split(" / ")[0]).casefold())
        if before and before is not point and before["name"] not in seen:
            return self._land_at(before, seen + (point["name"],))
        return None

    def find(self, text):
        """[(label, (x, y) or None, landing point name or None)] in the order they are named."""
        text = rewrite(text)
        # a quoted town is a fleet's name ("Dover Pirate Raiders"), not somewhere to go
        found, taken = [], []
        quoted = [m.span() for m in re.finditer(r'"[^"]*"|“[^”]*”', text)]
        for match in self.land_pattern.finditer(text) if self.land_pattern else ():
            point = self.land[match[0].casefold()]
            found.append((match.start(), (point["name"], self._land_at(point), point["name"])))
            taken.append(match.span())
        for match in self.town_pattern.finditer(text) if self.town_pattern else ():
            if not any(a < match.end() and match.start() < b for a, b in taken + quoted):
                found.append((match.start(), (match[0], self.towns[match[0]], None)))
        return list(dict.fromkeys(place for _, place in sorted(found, key=lambda f: f[0])))


def stops(notes, places):
    """One stop for every place a step names; a step naming none is still a stop."""
    result, previous = [], []
    for number, text in enumerate(parse_steps(notes), 1):
        found = places.find(text)
        if not found and text.startswith("〃"):  # ditto: the same place as the step before
            found = previous[-1:]
        previous = found
        for label, at, land in found or [(None, None, None)]:
            result.append({"step": number, "text": text, "place": label, "at": at, "land": land})
    return result
