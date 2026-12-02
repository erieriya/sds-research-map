"""研究者情報の一覧に漏れた論文を OpenAlex から足す（一覧が古い先生の分を補う）。

- 著者 ID は、研究者情報の論文を OpenAlex で引いたときの本人の著者欄から取る
- 一覧に論文がない先生は、英語名＋一橋大学の所属で著者を探す
- 足すのは「その先生の著者欄に一橋大学の所属が付いている」論文だけ（同姓同名の別人を避ける）
OpenAlex のキーなし枠は IP ごとに1日 $0.1。枠が切れたら止まり、次に実行するとキャッシュの続きから再開する。
環境変数 OPENALEX_API_KEY があれば使う。
出力: data/clean/expanded.jsonl, data/clean/openalex_author_ids.json
"""
import csv, json, re, sys
from collections import defaultdict
from common import CLEAN, HITU, OutOfBudget, norm, oa_abstract, openalex, is_japanese

SELECT = "id,doi,display_name,publication_year,type,language,abstract_inverted_index,primary_topic,authorships"


def tokens(name):
    return set(norm(name).split())


def is_me(authorship, name_en):
    k = tokens(name_en)
    return len(k) >= 2 and k <= tokens(authorship["author"].get("display_name", "")) | tokens(" ".join(authorship.get("raw_author_name", "").split()))


def has_hitu(a):
    return any((i.get("id") or "").endswith(HITU) for i in a.get("institutions", [])) or \
        any(re.search(r"hitotsubashi|一橋", s, re.I) for s in a.get("raw_affiliation_strings", []))


def main():
    roster = {r["hri_id"]: r for r in csv.DictReader(open(CLEAN / "roster.csv", encoding="utf-8"))}
    matched = [json.loads(l) for l in open(CLEAN / "hri_matched.jsonl", encoding="utf-8")]
    known_oa = {p["openalex"] for p in matched if p["openalex"]}
    known_doi = {p["doi"] for p in matched if p["doi"]}
    known_title = {norm(p["title"]) for p in matched}

    ids = defaultdict(set)
    for p in matched:
        for h in p["faculty"]:
            for a in p.get("oa_authorships", []):
                if a["id"] and tokens(roster[h]["name_en"]) <= tokens(a["name"] or "") and len(tokens(roster[h]["name_en"])) >= 2:
                    ids[h].add(a["id"])

    out = {}
    try:
        # 一覧に論文がない・OpenAlex で本人が見つからない先生 → 名前＋一橋で探す
        for h, r in roster.items():
            if ids.get(h) or not re.search(r"[A-Za-z]", r["name_en"]):
                continue
            q = " ".join(sorted(tokens(r["name_en"])))
            d = openalex({"filter": f"raw_author_name.search:{q},institutions.id:{HITU}", "per-page": 50, "select": "id,authorships"}, f"n_{h}")
            for w in (d or {}).get("results", []):
                for a in w["authorships"]:
                    if a["author"].get("id") and is_me(a, r["name_en"]) and has_hitu(a):
                        ids[h].add(a["author"]["id"].split("/")[-1])
        # 著者 ID ごとに 2023〜2026 年の論文
        for h, aids in ids.items():
            for aid in sorted(aids):
                d = openalex({"filter": f"authorships.author.id:{aid},publication_year:2023-2026", "per-page": 200, "select": SELECT}, f"a_{aid}")
                for w in (d or {}).get("results", []):
                    me = next((a for a in w["authorships"] if (a["author"].get("id") or "").endswith(aid)), None)
                    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
                    if not me or not has_hitu(me) or w["id"] in known_oa or (doi and doi in known_doi) or norm(w.get("display_name")) in known_title:
                        continue
                    p = out.setdefault(w["id"], {
                        "title": w.get("display_name") or "", "year": w.get("publication_year"), "doi": doi,
                        "faculty": set(), "abstract": oa_abstract(w), "abstract_src": "openalex" if oa_abstract(w) else "",
                        "openalex": w["id"], "field": ((w.get("primary_topic") or {}).get("field") or {}).get("display_name"),
                        "topic": (w.get("primary_topic") or {}).get("display_name"), "n_authors": len(w["authorships"]),
                        "oa": {"type": w.get("type"), "language": w.get("language")}, "source": "openalex_hitu"})
                    p["faculty"].add(h)
        done = True
    except OutOfBudget as e:
        done = False
        print("OpenAlex の枠切れで途中終了。明日（UTC 0時＝日本時間9時以降）に再実行するとキャッシュの続きから進む。", file=sys.stderr)

    with open(CLEAN / "expanded.jsonl", "w", encoding="utf-8") as f:
        for p in out.values():
            p["faculty"] = sorted(p["faculty"]); p["lang"] = "ja" if is_japanese(p["title"]) else "en"
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    json.dump({h: sorted(v) for h, v in ids.items()}, open(CLEAN / "openalex_author_ids.json", "w"), indent=1)
    print(f"完了={done} 著者 ID が分かった先生 {len(ids)}/{len(roster)}、足した論文 {len(out)}（要旨あり {sum(1 for p in out.values() if p['abstract'])}）")


if __name__ == "__main__":
    main()
