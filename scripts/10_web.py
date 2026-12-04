"""操作できるページ（docs/index.html）が読むデータ docs/data.js を書き出す。手元で動く軽い処理。

引数: 版の名前（記事は en_tenure）
入力: data/clean/map_{版}.json、notes/cluster_names_{版}.json
出力: docs/data.js（window.SDS_DATA = {...}。file:// で開いても読めるよう JSON ではなく JS にする）
載せるもの: 論文の題名（原文のまま）・年・先生・DOI・塊・2次元の位置・要旨の有無。要旨と英訳は載せない（要旨は出版社の著作権のため）。
"""
import json, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DISPLAY = {"Woo Yujin": "ウ・ユジン"}
# 記事の表と図5の順・色（08_plot.py の SLOTS / TABLE_ORDER と同じ）
TABLE_ORDER = ["CT・画像・3次元モデル", "計量経済・統計モデル", "不動産・住宅価格", "認知・意思決定・行動", "言語の意味・評価",
               "日本語データセット・LLMの検証", "社会・経済のテキストとLLM", "AI・データの法と規制"]
SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER = "#6b6b6b"


def main():
    var = sys.argv[1] if len(sys.argv) > 1 else "en_tenure"
    M = json.load(open(ROOT / f"data/clean/map_{var}.json", encoding="utf-8"))
    names = json.load(open(ROOT / f"notes/cluster_names_{var}.json", encoding="utf-8"))
    D = M["docs"]
    disp = lambda f: DISPLAY.get(f, f).replace(" ", "")

    clusters = []
    for c in M["clusters"]:
        nm = names[str(c["id"])]
        ds = [d for d in D if d["cluster"] == c["id"]]
        xs = sorted(d["x"] for d in ds); ys = sorted(d["y"] for d in ds)
        clusters.append({"id": c["id"], "name": nm, "n": len(ds),
                         "color": SLOTS[TABLE_ORDER.index(nm)] if nm in TABLE_ORDER else OTHER,
                         "order": TABLE_ORDER.index(nm) if nm in TABLE_ORDER else len(TABLE_ORDER),
                         "label": [round(xs[len(xs) // 2], 3), round(ys[len(ys) // 2], 3)]})
    clusters.sort(key=lambda c: c["order"])

    # 先生の並び：論文が一番多い塊（記事の表の順）ごとにまとめ、その中は名前順（本数の順にはしない）
    by = defaultdict(Counter)
    for d in D:
        for f in d["faculty"]:
            by[f][d["cluster"]] += 1
    order = {c["id"]: c["order"] for c in clusters}
    faculty = sorted(by, key=lambda f: (order[by[f].most_common(1)[0][0]], disp(f)))

    papers = [{"t": d["title"], "y": d["year"], "f": [faculty.index(f) for f in d["faculty"]], "doi": d.get("doi") or "",
               "c": d["cluster"], "x": round(d["x"], 4), "yy": round(d["y"], 4), "a": int(d["has_abstract"])} for d in D]
    out = {"clusters": clusters, "faculty": [disp(f) for f in faculty], "papers": papers}
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/data.js").write_text("window.SDS_DATA = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"docs/data.js: 論文 {len(papers)}、先生 {len(faculty)}、塊 {len(clusters)}")


if __name__ == "__main__":
    main()
