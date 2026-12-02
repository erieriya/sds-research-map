"""論文が「その先生が SDS に着任していた間」に出たものかを判定する。

着任期間: data/clean/tenure.csv（手で作った表。根拠は一橋大学研究者情報の経歴と SDS サイトのニュース）
  - SDS 学部・研究科と、準備組織の SDS 教育研究推進センターにいた期間を数える
  - 一橋の他の部局（法学研究科・情報基盤センター・商学部・経済研究所）にいた期間は数えない
論文の日付: 研究者情報の掲載月（「2026年8月」など）を先に使い、なければ OpenAlex の publication_date。
  OpenAlex は月が分からないと「YYYY-01-01」を入れ、プレプリントの古い日付を返すこともあるので、1月1日は年だけとみなす。
  年しか分からないときは、その年がまるごと着任中なら「着任中」、まるごと外なら「着任前」、またがるなら「不明」。
年しか分からず着任の年にまたがるときは、論文に書かれた所属（その先生の著者欄に一橋があるか）で決める。
論文に先生が複数いるときは、着任中の先生が1人でもいれば地図に残し、その論文の先生は着任中の人だけにする。
出力: data/clean/tenure_flags.json（{doc_id: {date, date_src, status, faculty_in}}）
"""
import csv, json, re
from collections import Counter, defaultdict
from common import CLEAN, HITU, openalex


def load_tenure():
    T = defaultdict(list)
    for r in csv.DictReader(open(CLEAN / "tenure.csv", encoding="utf-8")):
        T[r["hri_id"]].append((r["start"], r["end"] or "9999-12"))
    return T


def oa_dates(ids):
    out = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        d = openalex({"filter": "openalex:" + "|".join(chunk), "per-page": 50, "select": "id,publication_date"}, f"date_{i}_{len(ids)}")
        for w in (d or {}).get("results", []):
            out[w["id"].rsplit("/", 1)[-1]] = w["publication_date"]
    return out


def affiliations(docs):
    """{doc_id: [(著者ID, 一橋の所属があるか), ...]}。OpenAlex に対応のある論文だけ。"""
    wid = {d["openalex"].rsplit("/", 1)[-1]: d["doc_id"] for d in docs if d.get("openalex")}
    if not wid:
        return {}
    ids = sorted(wid)
    d = openalex({"filter": "openalex:" + "|".join(ids), "per-page": 50, "select": "id,authorships"}, "aff_" + "_".join(ids)[:180])
    out = {}
    for w in (d or {}).get("results", []):
        out[wid[w["id"].rsplit("/", 1)[-1]]] = [((a.get("author") or {}).get("id", "").rsplit("/", 1)[-1],
                                                 any((i.get("id") or "").endswith(HITU) for i in a.get("institutions") or []))
                                                for a in w.get("authorships") or []]
    return out


def status_for(h, ym, year, T):
    """ym='YYYY-MM' があれば月で、なければ年で判定。"""
    if h not in T:
        return "unknown"
    if ym:
        return "in" if any(s <= ym <= e for s, e in T[h]) else "out"
    lo, hi = f"{year}-01", f"{year}-12"
    if any(s <= lo and hi <= e for s, e in T[h]):
        return "in"
    if all(hi < s or e < lo for s, e in T[h]):
        return "out"
    return "unclear"


def main():
    docs = [json.loads(l) for l in open(CLEAN / "corpus.jsonl", encoding="utf-8")]
    roster = {r["hri_id"]: r["name"] for r in csv.DictReader(open(CLEAN / "roster.csv", encoding="utf-8"))}
    T = load_tenure()
    wid = sorted({d["openalex"].rsplit("/", 1)[-1] for d in docs if d.get("openalex")})
    OA = oa_dates(wid)
    flags, per = {}, defaultdict(Counter)
    for d in docs:
        m = re.findall(r"(\d{4})年(\d{1,2})月", d.get("venue_hri") or "")
        oa = OA.get((d.get("openalex") or "").rsplit("/", 1)[-1]) or ""
        if m:
            ym, src = f"{m[-1][0]}-{int(m[-1][1]):02d}", "hri"
        elif oa and not oa.endswith("-01-01") and oa[:4] == str(d["year"]):
            ym, src = oa[:7], "openalex"
        else:
            ym, src = None, "year"
        flags[d["doc_id"]] = {"date": ym or str(d["year"]), "date_src": src,
                              "by_faculty": {h: status_for(h, ym, d["year"], T) for h in d["faculty"]}}

    # 年しか分からず着任の年にまたがるものは、論文に書かれた所属で決める（その先生の著者欄に一橋があれば着任中）
    aff = affiliations([d for d in docs if "unclear" in flags[d["doc_id"]]["by_faculty"].values()])
    AID = json.loads((CLEAN / "openalex_author_ids.json").read_text(encoding="utf-8"))
    for d in docs:
        f = flags[d["doc_id"]]
        for h, s in f["by_faculty"].items():
            if s == "unclear":
                got = [hitu for aid, hitu in aff.get(d["doc_id"], []) if aid in AID.get(h, [])]
                if got:
                    f["by_faculty"][h] = "in" if any(got) else "out"
                    f["resolved_by"] = "affiliation"
        f["faculty_in"] = [h for h, s in f["by_faculty"].items() if s == "in"]
        f["status"] = "in" if f["faculty_in"] else ("unclear" if "unclear" in f["by_faculty"].values() else "out")
        for h, s in f["by_faculty"].items():
            per[h][s] += 1
    (CLEAN / "tenure_flags.json").write_text(json.dumps(flags, ensure_ascii=False, indent=1), encoding="utf-8")

    c = Counter(f["status"] for f in flags.values())
    print(f"論文 {len(docs)} 本 → 着任中 {c['in']}、着任前 {c['out']}、年しか分からず判定できない {c['unclear']}")
    print("日付の出どころ", Counter(f["date_src"] for f in flags.values()))
    print("\n先生ごと（着任中 / 着任前 / 不明）")
    for h, cc in sorted(per.items(), key=lambda x: -sum(x[1].values())):
        if cc["out"] or cc["unclear"] or cc["unknown"]:
            print(f"  {roster[h]:8s} {cc['in']:3d} / {cc['out']:3d} / {cc['unclear']:2d}" + (f"  表になし {cc['unknown']}" if cc["unknown"] else ""))
    print("  （ほかの先生は全部着任中）")
    for d in docs:
        f = flags[d["doc_id"]]
        if f["status"] == "unclear":
            print("  不明:", f["date"], [roster[h] for h in d["faculty"]], d["title"][:60])


if __name__ == "__main__":
    main()
