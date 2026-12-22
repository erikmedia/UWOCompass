"""Read-only queries on data/quests.db."""
import sqlite3


def connect(path):
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def search(conn, text="", offer=None, city=None, skill=None, reward=""):
    """Quests matching every given filter. text is a substring of a name or discovery; reward, of the reward."""
    where, args = [], []
    if text:
        where.append("(" + " OR ".join(
            "instr(lower(ifnull(%s,'')), lower(?))" % c for c in ("name_ja", "name_en", "discovery_ja", "discovery_en")) + ")")
        args += [text] * 4
    if reward:
        where.append("(" + " OR ".join(
            "instr(lower(ifnull(%s,'')), lower(?))" % c for c in ("reward_ja", "reward_en")) + ")")
        args += [reward] * 2
    if offer:
        where.append("offer = ?")
        args.append(offer)
    if city:
        where.append("id IN (SELECT quest_id FROM quest_city WHERE city = ?)")
        args.append(city)
    if skill:
        where.append("id IN (SELECT quest_id FROM quest_skill WHERE skill = ?)")
        args.append(skill)
    sql = "SELECT * FROM quests" + (" WHERE " + " AND ".join(where) if where else "")
    return conn.execute(sql + " ORDER BY id", args).fetchall()


def get(conn, quest_id):
    return conn.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone()


def chain(conn, quest_id):
    """Every transitive prerequisite, in the order to do them. Safe on cycles."""
    order, seen = [], {quest_id}
    stack = [(quest_id, iter(_prereqs(conn, quest_id)))]
    while stack:
        current, pending = stack[-1]
        following = next((p for p in pending if p not in seen), None)
        if following is None:
            stack.pop()
            if current != quest_id:
                order.append(current)
        else:
            seen.add(following)
            stack.append((following, iter(_prereqs(conn, following))))
    return [get(conn, i) for i in order]


def _prereqs(conn, quest_id):
    return [r[0] for r in conn.execute(
        "SELECT prereq_id FROM prereq WHERE quest_id = ? ORDER BY prereq_id", (quest_id,))]


def followups(conn, quest_id):
    """Quests that directly require this one."""
    return conn.execute(
        "SELECT q.* FROM quests q JOIN prereq p ON p.quest_id = q.id WHERE p.prereq_id = ? ORDER BY q.id",
        (quest_id,)).fetchall()


def series(conn, series_ja):
    """Every quest of one named chain, in its part order."""
    if not series_ja:
        return []
    return conn.execute("SELECT * FROM quests WHERE series_ja = ? ORDER BY series_no IS NULL, series_no, id",
                        (series_ja,)).fetchall()


def series_needing(conn, quest_id):
    """Chains, other than the quest's own, holding a quest that cannot be done before this one."""
    own = get(conn, quest_id)["series_ja"]
    found, seen, waiting = [], {quest_id}, [quest_id]
    for current in waiting:  # breadth first, so the nearest chain comes first; grows as it goes
        for row in followups(conn, current):
            if row["id"] not in seen:
                seen.add(row["id"])
                waiting.append(row["id"])
                if row["series_ja"] and row["series_ja"] != own and row["series_ja"] not in found:
                    found.append(row["series_ja"])
    return [series(conn, name) for name in found]


def filters(conn):
    """(offers, cities, skills), each sorted."""
    return tuple(sorted(r[0] for r in conn.execute(sql)) for sql in (
        "SELECT DISTINCT offer FROM quests WHERE offer != ''",
        "SELECT DISTINCT city FROM quest_city",
        "SELECT DISTINCT skill FROM quest_skill"))


def towns(conn):
    return {row["name_en"]: (row["x"], row["y"])
            for row in conn.execute("SELECT name_en, x, y FROM town WHERE name_en != ''")}
