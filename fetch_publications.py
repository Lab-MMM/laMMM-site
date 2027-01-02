"""Builds files/includes/_publications.md from OpenAlex, using the ORCID iDs in orcids.txt."""
import json, os, re, sys, urllib.parse, urllib.request

FROM_DATE = ""  # e.g. "2018-01-01" to skip older papers; "" keeps everything
OUTPUT = "files/includes/_publications.md"
ORCID = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]")

FIXES = {}
if os.path.exists("corrections.json"):
    with open("corrections.json", encoding="utf-8") as f:
        FIXES = {k.lower(): v for k, v in json.load(f).items()}

def read_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [l.split("#")[0].strip() for l in f if l.split("#")[0].strip()]


def fetch(ids):
    filters = "author.orcid:" + "|".join(ids) + ",type:article|review|book-chapter|preprint"
    if FROM_DATE:
        filters += ",from_publication_date:" + FROM_DATE
    cursor = "*"
    while cursor:
        params = {"filter": filters, "per_page": 100, "cursor": cursor}
        if os.environ.get("OPENALEX_API_KEY"):
            params["api_key"] = os.environ["OPENALEX_API_KEY"]
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=60) as r:
            data = json.load(r)
        yield from data["results"]
        cursor = data["meta"].get("next_cursor")


def clean(text):
    text = re.sub(r"<[^>]+>", "", text or "")
    text = " ".join(text.split())
    return re.sub(r"([\\`*_\[\]<>$^~@])", r"\\\1", text)


def entry(w):
    doi = (w.get("doi") or "").lower().replace("https://doi.org/", "")
    if doi in FIXES:
        return f"::: {{.pub}}\n{FIXES[doi]} [doi:{doi}](<https://doi.org/{doi}>)\n:::\n"
    names = ", ".join(clean(a["author"]["display_name"]) for a in w["authorships"])
    location = w.get("primary_location") or {}
    journal = clean((location.get("source") or {}).get("display_name"))
    link = w.get("doi") or location.get("landing_page_url") or w["id"]
    b = w.get("biblio") or {}
    details = b.get("volume") or ""
    if details and b.get("issue"):
        details += f"({b['issue']})"
    if b.get("first_page"):
        pages = b["first_page"]
        if b.get("last_page") and b["last_page"] != pages:
            pages += "–" + b["last_page"]
        details = f"{details}, {pages}" if details else pages
    source = ", ".join(x for x in [f"*{journal}*" if journal else "", clean(details)] if x)
    text = f"{names}. **{clean(w['title']).rstrip('.')}**."
    if source:
        text += f" {source}."
    return f"::: {{.pub}}\n{text} [{link.replace('https://doi.org/', 'doi:')}](<{link}>)\n:::\n"


def main():
    ids = [m.group() for line in read_lines("orcids.txt") if (m := ORCID.search(line))]
    if not ids:
        sys.exit("Add at least one ORCID iD to orcids.txt")
    excluded = {x.lower().replace("https://doi.org/", "") for x in read_lines("exclude.txt")}

    works = {}
    # published versions first, so they win over preprints with the same title
    for w in sorted(fetch(ids), key=lambda w: w.get("type") == "preprint"):
        doi = (w.get("doi") or "").lower().replace("https://doi.org/", "")
        if w.get("title") and doi not in excluded:
            works.setdefault(re.sub(r"\W", "", w["title"].lower()), w)
    if not works:
        sys.exit("No publications found; keeping the existing list")

    out, year = [], None
    for w in sorted(works.values(), key=lambda w: w.get("publication_date") or "", reverse=True):
        if w.get("publication_year") != year:
            year = w.get("publication_year")
            out.append(f"## {year}\n")
        out.append(entry(w))
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"Wrote {len(works)} publications to {OUTPUT}")


if __name__ == "__main__":
    main()
