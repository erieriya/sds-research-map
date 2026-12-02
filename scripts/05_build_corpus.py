"""地図に載せる論文の集合を作る。

- 研究者情報の論文（hri_matched）＋ OpenAlex で足した論文（expanded。あれば）
- 研究の本文でないもの（書評・訂正・著者の返答・正誤表など）を除く
- 同じ題名のもの（プレプリントと掲載版など）は、要旨のあるほうを1本残す
- 埋め込みに使う文章：要旨があれば「題名. 要旨」、なければ題名だけ（has_abstract で区別）
出力: data/clean/corpus.jsonl
"""
import json, re
from collections import Counter
from common import CLEAN, norm

DROP = re.compile(r"^(book review|correction|erratum|corrigendum|author response|response to|reply to|retraction|editorial|preface|"
                  r"書評|正誤|訂正|巻頭言|はじめに|あとがき|特集にあたって)", re.I)


def main():
    rows = [json.loads(l) for l in open(CLEAN / "hri_matched.jsonl", encoding="utf-8")]
    for r in rows:
        r.setdefault("source", "hri")
    exp = CLEAN / "expanded.jsonl"
    if exp.exists():
        rows += [json.loads(l) for l in open(exp, encoding="utf-8")]
    dropped = [r for r in rows if DROP.search(r["title"].strip()) or (r.get("oa") or {}).get("type") in ("peer-review", "erratum", "retraction", "paratext", "dataset")]
    rows = [r for r in rows if r not in dropped]
    best = {}
    for r in rows:
        k = norm(r["title"])
        if k in best:
            keep, other = (r, best[k]) if (bool(r["abstract"]), r["year"] or 0) > (bool(best[k]["abstract"]), best[k]["year"] or 0) else (best[k], r)
            keep["faculty"] = sorted(set(keep["faculty"]) | set(other["faculty"]))
            best[k] = keep
        else:
            best[k] = r
    out = list(best.values())
    with open(CLEAN / "corpus.jsonl", "w", encoding="utf-8") as f:
        for i, r in enumerate(out):
            r["doc_id"] = f"d{i:04d}"
            r["has_abstract"] = bool(r["abstract"])
            r["text"] = f"{r['title']}. {r['abstract']}" if r["abstract"] else r["title"]
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"候補 {len(rows) + len(dropped)} → 除外 {len(dropped)}（書評・訂正など）→ 重複まとめ後 {len(out)} 本")
    print("要旨あり", sum(r["has_abstract"] for r in out), "／題名だけ", sum(not r["has_abstract"] for r in out),
          "（うち日本語", sum((not r["has_abstract"]) and r["lang"] == "ja" for r in out), "）")
    print("出どころ", Counter(r["source"] for r in out))
    print("除外の例", [d["title"][:50] for d in dropped[:6]])


if __name__ == "__main__":
    main()
