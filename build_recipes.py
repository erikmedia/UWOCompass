"""data/raw/solardb.html (a saved copy of https://solardb.pages.dev/) -> data/recipes.json.

Only recipe books and their recipes are taken.
"""
import json
import sys

from paths import APP_DIR


def convert(site):
    items = {row[0]: row[1] for row in site["itens"]}
    towns = {c["id"]: c["nome"] for c in site["cidades"]}
    books, by_title = {}, {}
    for row in site["livros"]:
        how = row[-1] or {}
        places = ", ".join(towns[c] for c in how.get("cidades", []) if c in towns)
        where = how.get("en") or " - ".join(p for p in (places, how.get("papel")) if p)
        books[row[0]] = {"name": row[1].strip(), "where": where.strip(), "recipes": [], "skills": []}

    def listed(entry):
        item, count = (entry[0], entry[1]) if isinstance(entry, list) else (entry, 1)
        name = items.get(item) or "?"
        return "{} x{}".format(name, count) if count and count != 1 else name

    for row in site["receitas"]:
        _id, name, skill, rank, _yield, kind, title, needs, makes, book_id = row[:10]
        book = books.get(book_id)
        if book is None:  # equipment such as alchemy benches, not in the book list
            if not title:
                continue
            book = by_title.setdefault(title, {"name": title.strip(), "where": "", "recipes": [], "skills": []})
        if kind == "fail":
            continue
        if skill and skill not in book["skills"]:
            book["skills"].append(skill)
        book["recipes"].append({"name": name, "rank": rank if isinstance(rank, int) else 0,
                                "note": "" if kind == "normal" else kind,
                                "needs": ", ".join(listed(e) for e in needs),
                                "makes": ", ".join(listed(e) for e in makes)})
    every = sorted(list(books.values()) + list(by_title.values()), key=lambda b: b["name"].casefold())
    return {"books": every}


def extract(page):
    return json.JSONDecoder().raw_decode(page, page.index("const EMB=") + len("const EMB="))[0]


def main():
    source = APP_DIR / "data" / "raw" / "solardb.html"
    if not source.exists():
        sys.exit("Save https://solardb.pages.dev/ as {} first.".format(source))
    data = convert(extract(source.read_text(encoding="utf-8")))
    target = APP_DIR / "data" / "recipes.json"
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(len(data["books"]), "books,", sum(len(b["recipes"]) for b in data["books"]), "recipes")


if __name__ == "__main__":
    main()
