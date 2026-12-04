"""地図の静止画（記事用 PNG）を描く。手元で動く軽い処理。

引数: 版の名前（en, en_tenure など。07_analyze.py の出力名）
入力: data/clean/map_{版}.json、notes/cluster_names_{版}.json（塊の名前。なければ C0, C1…）
出力: figs/{版}_fig1_map.png（論文の地図＋塊の名前）, figs/{版}_fig2_faculty.png（先生の位置）, figs/{版}_fig3_theses.png（修論の位置）,
      figs/{版}_fig4_by_faculty.png（先生ごとの小さな図を並べたもの）, figs/{版}_fig5_clusters.png（塊ごとに色を分けた図）
色は dataviz の既定パレット：論文 = slot1 青、修論 = slot2 橙、背景の点 = 灰。塊の区別は色でなく直接書いた名前で示す。
"""
import json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[1]
BLUE, ORANGE, GRAY, INK, INK2 = "#257de0", "#f47230", "#c9c9c9", "#191919", "#666666"
for f in ["/mnt/c/Windows/Fonts/BIZ-UDGothicR.ttc", "/mnt/c/Windows/Fonts/NotoSansJP-VF.ttf"]:
    if Path(f).exists():
        font_manager.fontManager.addfont(f)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
        break
plt.rcParams.update({"font.size": 11, "axes.edgecolor": "none"})
HALO = [pe.withStroke(linewidth=3.5, foreground="white")]
DISPLAY = {"Woo Yujin": "ウ・ユジン"}  # 図に出す名前


def base(ax, title, sub):
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(title, loc="left", fontsize=15, color=INK, pad=22)
    ax.text(0, 1.012, sub, transform=ax.transAxes, fontsize=10, color=INK2, va="bottom")


def cluster_labels(ax, M, names, **kw):
    """塊の名前を塊の中央（x, y の中央値）に書き、ほかの名前と重なるときは近くの空いた位置へずらす。軸の範囲と配置を決めたあとで呼ぶ。"""
    D = M["docs"]
    texts = []
    for c in M["clusters"]:
        xs = sorted(d["x"] for d in D if d["cluster"] == c["id"]); ys = sorted(d["y"] for d in D if d["cluster"] == c["id"])
        texts.append(ax.text(xs[len(xs) // 2], ys[len(ys) // 2], names.get(str(c["id"]), f"C{c['id']}"), ha="center", va="center", **kw))
    ax.figure.canvas.draw()
    r = ax.figure.canvas.get_renderer()
    inv = ax.transData.inverted()
    placed = []
    A = ax.get_window_extent(r)
    for t in sorted(texts, key=lambda t: -t.get_position()[1]):
        x0, y0 = ax.transData.transform(t.get_position())
        b = t.get_window_extent(r); w, h = b.width, b.height
        # 元の位置に近い順に候補を試し、ほかの名前と重ならず軸からはみ出さない最初の位置に置く
        cands = sorted(((i * w * 0.2, j * h * 0.55) for i in range(-8, 9) for j in range(-8, 9)), key=lambda d: d[0] ** 2 + (2 * d[1]) ** 2)
        for dx, dy in cands:
            bb = b.translated(dx, dy)
            if bb.x0 >= A.x0 and bb.x1 <= A.x1 and not any(bb.expanded(1.04, 1.25).overlaps(o) for o in placed):
                break
        else:
            dx = dy = 0
        t.set_position(inv.transform((x0 + dx, y0 + dy)))
        placed.append(t.get_window_extent(r).expanded(1.04, 1.25))


def main():
    var = sys.argv[1] if len(sys.argv) > 1 else "en"
    M = json.load(open(ROOT / f"data/clean/map_{var}.json", encoding="utf-8"))
    names_f = ROOT / f"notes/cluster_names_{var}.json"
    names = json.load(open(names_f, encoding="utf-8")) if names_f.exists() else {}
    D = M["docs"]
    out = ROOT / "figs"; out.mkdir(exist_ok=True)
    n_abs = sum(d["has_abstract"] for d in D)
    what = "SDS 着任後に出た論文" if var.endswith("_tenure") else "SDS 教員の論文"
    sub = f"{what} {len(D)} 本（2023年以降）を bge-m3 で埋め込み UMAP で2次元に。近い点ほど内容が近い（距離は目安）"

    # 図1 論文の地図
    fig, ax = plt.subplots(figsize=(10, 8.2), dpi=150)
    a = [d for d in D if d["has_abstract"]]; t = [d for d in D if not d["has_abstract"]]
    ax.scatter([d["x"] for d in a], [d["y"] for d in a], s=16, c=BLUE, alpha=.75, linewidths=0, label=f"要旨あり（{n_abs}本）")
    ax.scatter([d["x"] for d in t], [d["y"] for d in t], s=16, facecolors="none", edgecolors=BLUE, linewidths=.9, alpha=.75, label=f"題名のみ（要旨を取得できず、{len(t)}本）")
    base(ax, "SDS の論文の分布", sub)
    ax.legend(loc="lower left", frameon=False, fontsize=10)
    fig.tight_layout()
    cluster_labels(ax, M, names, fontsize=11.5, color=INK, path_effects=HALO)
    fig.savefig(out / f"{var}_fig1_map.png"); plt.close(fig)

    # 図2 先生の位置（論文の重心）
    fig, ax = plt.subplots(figsize=(10, 8.2), dpi=150)
    ax.scatter([d["x"] for d in D], [d["y"] for d in D], s=10, c=GRAY, linewidths=0)
    F = M["faculty"]
    ax.scatter([f["x"] for f in F], [f["y"] for f in F], s=70, c=BLUE, edgecolors="white", linewidths=1.5, zorder=3)
    for f in F:
        ax.annotate(DISPLAY.get(f["name"], f["name"]).replace(" ", ""), (f["x"], f["y"]), xytext=(6, 5), textcoords="offset points", fontsize=10.5,
                    color=INK, path_effects=HALO, zorder=4)
    base(ax, "先生たちの位置", "青い点 = 先生ごとの論文の重心（2本以上ある先生）。灰色 = 論文")
    fig.tight_layout(); fig.savefig(out / f"{var}_fig2_faculty.png"); plt.close(fig)

    # 図3 修論の位置
    fig, ax = plt.subplots(figsize=(10, 8.2), dpi=150)
    ax.scatter([d["x"] for d in D], [d["y"] for d in D], s=10, c=GRAY, linewidths=0, label="教員の論文")
    T = M["theses"]
    ax.scatter([t["xy"][0] for t in T], [t["xy"][1] for t in T], s=60, marker="D", c=ORANGE, edgecolors="white", linewidths=1.2,
               zorder=3, label=f"修士論文の題目（{len(T)}本）")
    base(ax, "先輩の修論はどこに落ちるか", "修論は題目だけを同じ埋め込みで置いた（2024・2025年度）")
    ax.legend(loc="lower left", frameon=False, fontsize=10)
    fig.tight_layout()
    cluster_labels(ax, M, names, fontsize=9.5, color=INK2, path_effects=HALO)
    fig.savefig(out / f"{var}_fig3_theses.png"); plt.close(fig)
    faculty_grid(M, names, var, out)
    cluster_colored(M, names, var, out, sub)
    print("figs written:", sorted(p.name for p in out.glob("*.png")))


# 塊ごとの色（dataviz の既定パレットの8色を決まった順に使う。検査済み）。並びは記事の表の順。
# 9個目の「天文」は8色を使い切るので灰色にする（ほかの塊から離れていて、名前も直接書くので見分けられる）。
SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TABLE_ORDER = ["CT・画像・3次元モデル", "計量経済・統計モデル", "不動産・住宅価格", "認知・意思決定・行動", "言語の意味・評価",
               "日本語データセット・LLMの検証", "社会・経済のテキストとLLM", "AI・データの法と規制"]
SHORT = {"CT・画像・3次元モデル": "CT・画像", "計量経済・統計モデル": "計量経済・統計", "不動産・住宅価格": "不動産", "認知・意思決定・行動": "認知・行動",
         "言語の意味・評価": "言語の意味", "日本語データセット・LLMの検証": "データセット・LLM", "社会・経済のテキストとLLM": "社会経済テキスト",
         "AI・データの法と規制": "AI・データの法", "天文": "天文"}
OTHER = "#6b6b6b"  # 天文。図4の背景の灰色（#c9c9c9）と見分けがつく濃さ


def cluster_colored(M, names, var, out, sub):
    """図5 塊ごとに色を分けた論文の分布。色だけに頼らないよう、塊の名前を図に直接書き、凡例も付ける。"""
    D = M["docs"]
    color = {}
    for c in M["clusters"]:
        nm = names.get(str(c["id"]), f"C{c['id']}")
        color[c["id"]] = SLOTS[TABLE_ORDER.index(nm)] if nm in TABLE_ORDER else OTHER
    order = sorted(M["clusters"], key=lambda c: TABLE_ORDER.index(names.get(str(c["id"]), "")) if names.get(str(c["id"])) in TABLE_ORDER else 99)
    fig, ax = plt.subplots(figsize=(10, 8.2), dpi=150)
    for c in order:
        ds = [d for d in D if d["cluster"] == c["id"]]
        ax.scatter([d["x"] for d in ds], [d["y"] for d in ds], s=18, c=color[c["id"]], edgecolors="white", linewidths=0.4,
                   label=f"{names.get(str(c['id']), c['id'])}（{len(ds)}本）")
    base(ax, "SDS の論文の分布（塊ごと）", sub)
    ax.legend(loc="lower left", frameon=False, fontsize=9, markerscale=1.3, handletextpad=0.3, labelspacing=0.35)
    fig.tight_layout()
    cluster_labels(ax, M, names, fontsize=11.5, color=INK, path_effects=HALO)
    fig.savefig(out / f"{var}_fig5_clusters.png"); plt.close(fig)


def faculty_grid(M, names, var, out):
    """図4 先生ごとの小さな地図を並べる。20人を20色で塗ると見分けられないので、1枚に1人だけ青で塗る。
    並びは「その先生の論文が一番多い塊」ごとにまとめ、塊は地図の上から下の順。最初の1枚は塊の名前を書いた見本。"""
    import math
    from collections import Counter, defaultdict
    D = M["docs"]
    by_fac = defaultdict(list)
    for d in D:
        for f in d["faculty"]:
            by_fac[f].append(d)
    cl_xy = {c["id"]: c["xy"] for c in M["clusters"]}
    cl_order = {cid: k for k, cid in enumerate(sorted(cl_xy, key=lambda c: (-cl_xy[c][1], cl_xy[c][0])))}
    main = {f: Counter(d["cluster"] for d in ds).most_common(1)[0][0] for f, ds in by_fac.items()}
    facs = sorted(by_fac, key=lambda f: (cl_order[main[f]], f))  # 塊の中は名前順（本数の順にはしない）
    # 見出しの塊名は、その先生の論文の半分以上かつ3本以上がその塊に入るときだけ出す（論文が少ない・散らばる先生に誤った分野名を付けないため）
    label = {f: (lambda n: n * 2 >= len(ds) and n >= 3)(sum(d["cluster"] == main[f] for d in ds)) for f, ds in by_fac.items()}
    cols = 4  # Zenn の本文幅（700px 前後）に縮めても見出しが読めるよう、列を減らして文字を大きくする
    rows = math.ceil((len(facs) + 1) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(10, 2.75 * rows + 1.0), dpi=150)
    axes = axes.ravel()
    X = [d["x"] for d in D]; Y = [d["y"] for d in D]
    pad = lambda v: ((max(v) - min(v)) * 0.05)
    lim = (min(X) - pad(X), max(X) + pad(X)), (min(Y) - pad(Y), max(Y) + pad(Y))
    for ax in axes:
        ax.set_xticks([]); ax.set_yticks([]); ax.set_xlim(*lim[0]); ax.set_ylim(*lim[1])
        for s in ax.spines.values():
            s.set_visible(False)
    # 見本：塊の名前
    ax = axes[0]
    ax.scatter(X, Y, s=3, c=GRAY, linewidths=0)
    ax.set_title("見方（塊の名前）", loc="left", fontsize=13, color=INK2)
    for ax, f in zip(axes[1:], facs):
        ds = by_fac[f]
        ax.scatter(X, Y, s=3, c=GRAY, linewidths=0)
        ax.scatter([d["x"] for d in ds], [d["y"] for d in ds], s=14, c=BLUE, edgecolors="white", linewidths=0.5, zorder=3)
        ax.set_title(DISPLAY.get(f, f).replace(" ", ""), loc="left", fontsize=14, color=INK, pad=19)
        ax.text(0, 1.015, f"{len(ds)}本" + (f"・主に{names.get(str(main[f]), str(main[f]))}" if label[f] else ""), transform=ax.transAxes, fontsize=10.5, color=INK2, va="bottom")
    for ax in axes[len(facs) + 1:]:
        ax.set_visible(False)
    what = "SDS着任後に出た論文" if var.endswith("_tenure") else "論文"
    fig.suptitle("先生ごとの論文の位置", x=0.01, ha="left", fontsize=17, color=INK, y=0.997)
    fig.text(0.01, 0.982, f"青 = その先生の{what}（共著の論文は両方の先生に出る）。灰色 = 全員の論文。\n並びは論文が一番多い塊ごと、その中は名前順。塊名は論文の半分以上（3本以上）が入る塊のときだけ",
             fontsize=11.5, color=INK2, ha="left", va="top", linespacing=1.5)
    fig.tight_layout(rect=(0, 0, 1, 0.962), h_pad=2.0)
    # 見本のコマは小さいので短い名前にする（記事の表の名前と対応が分かる語を残す）
    short = {k: SHORT.get(v, v) for k, v in names.items()}
    cluster_labels(axes[0], M, short, fontsize=10, color=INK, path_effects=[pe.withStroke(linewidth=2.2, foreground="white")])
    fig.savefig(out / f"{var}_fig4_by_faculty.png"); plt.close(fig)


if __name__ == "__main__":
    main()
