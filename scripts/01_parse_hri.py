"""一橋大学研究者情報の「研究活動」ページから、SDS 教員の論文一覧を読み取る。

入力: data/raw/hri_people.json, data/raw/hri_profiles/*_research_activity_ja.html, *_profile_en.html
出力: data/clean/roster.csv（教員）, data/clean/hri_papers.csv（論文。2023年以降）
"""
import csv, html, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
OUT = ROOT / "data/clean"


def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\s+", " ", s).strip()


def parse_table(s, table_id):
    m = re.search(rf'<table id="{table_id}">(.*?)</table>', s, re.S)
    if not m:
        return []
    rows = []
    for td in re.findall(r"<td>(.*?)</td>", m.group(1), re.S):
        doi = re.search(r'href="https?://(?:dx\.)?doi\.org/([^"]+)"', td)
        body = re.sub(r'<span class="right">.*?</span>', "", td, flags=re.S)
        parts = [clean(p) for p in re.split(r"<br\s*/?>", body)]
        parts = [p for p in parts if p]
        if not parts:
            continue
        title = re.sub(r"（査読有り）|（招待有り）|\(査読有り\)", "", parts[0]).strip()
        rest = parts[1:]
        date = rest[-1] if rest else ""
        authors = rest[0] if len(rest) >= 2 else ""
        ym = re.search(r"(19|20)\d{2}(?=年)", date) or re.search(r"(19|20)\d{2}", date)
        rows.append({
            "title": title,
            "authors": authors,
            "venue_date": date,
            "year": int(ym.group(0)) if ym else None,
            "doi": html.unescape(doi.group(1)).lower() if doi else "",
            "peer_reviewed": "査読有り" in parts[0],
        })
    return rows


def main():
    people = json.load(open(RAW / "hri_people.json"))
    roster, papers = [], []
    for p in people:
        pid = p["hri"].split("/")[-1].split("_")[0]
        ja = (RAW / f"hri_profiles/{pid}_research_activity_ja.html").read_text(encoding="utf-8")
        en = (RAW / f"hri_profiles/{pid}_profile_en.html").read_text(encoding="utf-8")
        prof = (RAW / f"hri_profiles/{pid}_profile_ja.html").read_text(encoding="utf-8")
        name_en = re.search(r"<dd>(.*?)</dd>", en, re.S)
        title_m = re.search(r"所属・職名.*?<td[^>]*>(.*?)</td>", prof, re.S)
        sections = [clean(h) for h in re.findall(r"<h2>(.*?)</h2>", ja, re.S)]
        rows = parse_table(ja, "ronbn")
        for r in rows:
            r.update({"hri_id": pid, "name": p["name"]})
        papers += rows
        roster.append({
            "hri_id": pid,
            "name": p["name"],
            "name_en": clean(name_en.group(1)) if name_en else "",
            "units": "/".join(p["units"]),
            "position": clean(title_m.group(1)) if title_m else "",
            "n_papers_all": len(rows),
            "n_papers_2023plus": sum(1 for r in rows if (r["year"] or 0) >= 2023),
            "sections": " / ".join(sections),
        })
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "roster.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(roster[0]))
        w.writeheader(); w.writerows(roster)
    recent = [r for r in papers if (r["year"] or 0) >= 2023]
    with open(OUT / "hri_papers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["hri_id", "name", "year", "title", "authors", "venue_date", "doi", "peer_reviewed"])
        w.writeheader(); w.writerows({k: r[k] for k in w.fieldnames} for r in recent)
    for r in roster:
        print(f"{r['name']:<8} {r['name_en']:<22} {r['position'][:24]:<24} all={r['n_papers_all']:>3} 2023+={r['n_papers_2023plus']:>3}")
    print("papers 2023+:", len(recent), " with DOI:", sum(1 for r in recent if r["doi"]))


if __name__ == "__main__":
    main()
