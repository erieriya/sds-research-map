"""研究者情報の論文一覧（2023年以降）に要旨を付ける。

1. 先生どうしの共著を1本にまとめる（DOI、なければ正規化した題名）
2. DOI → OpenAlex（40件ずつ一括）
3. 要旨がまだない DOI → Crossref
4. DOI がない論文 → Crossref の書誌検索（題名の一致度 0.9 以上かつ年が±1以内のものだけ採用）
5. それでも要旨がない DOI → Semantic Scholar の一括取得（混んでいたら飛ばす）
出力: data/clean/hri_matched.jsonl
"""
import csv, json, re, sys, urllib.parse
from collections import defaultdict
from common import CLEAN, OutOfBudget, cached_json, is_japanese, norm, oa_abstract, openalex, strip_jats, title_sim

SELECT = "id,doi,display_name,publication_year,type,language,abstract_inverted_index,primary_topic,authorships,primary_location"


def attach(p, w):
    """OpenAlex の論文 w の情報を p に付ける。要旨は p にまだないときだけ入れる。"""
    if not w:
        return
    p["openalex"] = w["id"]
    p["oa"] = {k: w.get(k) for k in ("type", "language")}
    p["field"] = ((w.get("primary_topic") or {}).get("field") or {}).get("display_name")
    p["topic"] = (w.get("primary_topic") or {}).get("display_name")
    p["n_authors"] = len(w.get("authorships", []))
    p["oa_authorships"] = [{"id": (a["author"].get("id") or "").split("/")[-1], "name": a["author"].get("display_name")} for a in w.get("authorships", [])]
    if not p["doi"] and w.get("doi"):
        p["doi"] = w["doi"].replace("https://doi.org/", "").lower()
    if oa_abstract(w) and not p["abstract"]:
        p["abstract"], p["abstract_src"] = oa_abstract(w), "openalex"


def main():
    hri = list(csv.DictReader(open(CLEAN / "hri_papers.csv", encoding="utf-8")))
    papers = {}
    for r in hri:
        k = ("doi", r["doi"]) if r["doi"] else ("t", norm(r["title"]))
        p = papers.setdefault(k, {"title": r["title"], "year": int(r["year"]), "doi": r["doi"], "authors_hri": r["authors"],
                                  "venue_hri": r["venue_date"], "faculty": set(), "abstract": "", "abstract_src": "", "openalex": ""})
        p["faculty"].add(r["hri_id"])
    print(f"研究者情報の論文 {len(hri)} 行 → 共著をまとめて {len(papers)} 本")

    # 2. OpenAlex（DOI 一括。前回の取得はキャッシュから読む）
    dois = sorted({p["doi"] for p in papers.values() if p["doi"]})
    by_doi = {}
    try:
        for i in range(0, len(dois), 40):
            d = openalex({"filter": "doi:" + "|".join(dois[i:i + 40]), "per-page": 200, "select": SELECT}, f"doi_{i}")
            for w in (d or {}).get("results", []):
                by_doi[(w.get("doi") or "").replace("https://doi.org/", "").lower()] = w
    except OutOfBudget:
        print("OpenAlex の枠切れ：DOI の一括取得を途中で止めた", file=sys.stderr)
    for p in papers.values():
        attach(p, by_doi.get(p["doi"]))

    # 3. Crossref（DOI）
    for p in papers.values():
        if p["doi"] and not p["abstract"]:
            d = cached_json(f"https://api.crossref.org/works/{urllib.parse.quote(p['doi'])}", "crossref_cache")
            ab = strip_jats(((d or {}).get("message") or {}).get("abstract", ""))
            if len(ab) > 80:
                p["abstract"], p["abstract_src"] = ab, "crossref"

    # 4. Crossref（題名で検索）
    found = 0
    for p in papers.values():
        if p["doi"]:
            continue
        q = urllib.parse.urlencode({"query.bibliographic": p["title"][:250], "rows": 5})
        d = cached_json(f"https://api.crossref.org/works?{q}", "crossref_cache")
        for it in ((d or {}).get("message") or {}).get("items", []):
            titles = (it.get("title") or []) + (it.get("original-title") or []) + (it.get("subtitle") or [])
            full = " ".join((it.get("title") or [""])[:1] + (it.get("subtitle") or [])[:1])
            sim = max([title_sim(t, p["title"]) for t in titles + [full]] or [0])
            yr = ((it.get("issued") or {}).get("date-parts") or [[None]])[0][0]
            if sim >= 0.9 and yr and abs(yr - p["year"]) <= 1:
                p["doi"] = it["DOI"].lower(); found += 1
                ab = strip_jats(it.get("abstract", ""))
                if len(ab) > 80:
                    p["abstract"], p["abstract_src"] = ab, "crossref"
                break
    print(f"DOI のない論文のうち Crossref で DOI が分かった {found}")

    # 4b. OpenAlex（Crossref で分かった DOI を一括、まだ DOI のない論文は題名で検索）
    try:
        new = sorted({p["doi"] for p in papers.values() if p["doi"] and not p["openalex"]} - set(by_doi))
        for i in range(0, len(new), 40):
            d = openalex({"filter": "doi:" + "|".join(new[i:i + 40]), "per-page": 200, "select": SELECT}, f"doi2_{len(new)}_{i}")
            for w in (d or {}).get("results", []):
                by_doi[(w.get("doi") or "").replace("https://doi.org/", "").lower()] = w
        for p in papers.values():
            if not p["openalex"]:
                attach(p, by_doi.get(p["doi"]))
        hit = 0
        for p in papers.values():
            if p["openalex"] or p["doi"]:
                continue
            q = re.sub(r"[\"'|:,()]", " ", p["title"])[:200]
            d = openalex({"search": q, "per-page": 5, "select": SELECT}, "t_" + re.sub(r"\W+", "_", norm(p["title"]))[:80])
            for c in (d or {}).get("results", []):
                yr = c.get("publication_year")
                if title_sim(c.get("display_name"), p["title"]) >= 0.9 and yr and abs(yr - p["year"]) <= 1:
                    attach(p, c); hit += 1; break
        print(f"OpenAlex の題名検索で見つかった {hit}")
    except OutOfBudget:
        print("OpenAlex の枠切れ：題名検索を途中で止めた（再実行で続きから）", file=sys.stderr)

    # 5. Semantic Scholar（DOI 一括）
    #    返事は DOI で対応づけ、取れた分は s2_by_doi.json に貯める（集合が変わっても取り直さない）
    s2file = CLEAN.parent / "raw/s2_cache/s2_by_doi.json"
    s2 = json.loads(s2file.read_text()) if s2file.exists() else {}
    ask = sorted({p["doi"] for p in papers.values() if p["doi"] and not p["abstract"]} - set(s2))
    if ask:
        import time
        for i in range(0, len(ask), 100):
            chunk = ask[i:i + 100]
            for attempt in range(6):
                d = cached_json("https://api.semanticscholar.org/graph/v1/paper/batch?fields=title,abstract,externalIds",
                                "s2_cache", data={"ids": [f"DOI:{x}" for x in chunk]})
                if d is not None:
                    break
                time.sleep(20)
            if d is None:
                print(f"Semantic Scholar は混雑で {len(chunk)} 件取れなかった（あとで再実行）", file=sys.stderr); continue
            for x, s in zip(chunk, d):
                s2[x] = (s or {}).get("abstract") or ""
        s2file.parent.mkdir(parents=True, exist_ok=True)
        s2file.write_text(json.dumps(s2, ensure_ascii=False))
    for p in papers.values():
        if p["doi"] and not p["abstract"] and s2.get(p["doi"]):
            p["abstract"], p["abstract_src"] = s2[p["doi"]], "semanticscholar"

    with open(CLEAN / "hri_matched.jsonl", "w", encoding="utf-8") as f:
        for p in papers.values():
            p["faculty"] = sorted(p["faculty"])
            p["lang"] = "ja" if is_japanese(p["title"]) else "en"
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    P = list(papers.values())
    src = defaultdict(int)
    for p in P:
        src[p["abstract_src"] or "なし"] += 1
    print("要旨の出どころ:", dict(src))
    print("要旨なしの日本語題名:", sum(1 for p in P if not p["abstract"] and p["lang"] == "ja"))


if __name__ == "__main__":
    main()
