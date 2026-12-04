"""埋め込みから地図と集計を作る。

- UMAP で2次元へ（cosine）。修論題目と先生の重心は同じ写像で後から置く（transform）
- 合意クラスタリング（k-means を300回）で塊に分け、塊ごとに特徴語（英語の文章で c-TF-IDF）・主な先生・代表的な題名を出す
- 先生ごとの重心（論文の埋め込みの平均）と、研究が近い先生の組
- 修論題目ごとに、近い先生の順位と、指導教員が何位か
- 言語の偏りの確認：題名だけの日本語論文が特定の塊に寄っていないか
引数: K（塊の数。記事は 9）, 版（06_embed.py の orig/en/en_title）, 対象（all = 全部、tenure = SDS 着任中に出た論文だけ。05c_tenure.py の判定）
出力: data/clean/map_{版}[_tenure].json, notes/analysis_{版}[_tenure].md
"""
import csv, json, re, sys
from collections import Counter, defaultdict
import numpy as np
from common import CLEAN, ROOT

K = int(sys.argv[1]) if len(sys.argv) > 1 else 10
VAR = sys.argv[2] if len(sys.argv) > 2 else "en"   # 06_embed.py の版
SUBSET = sys.argv[3] if len(sys.argv) > 3 else "all"
TAG = VAR if SUBSET == "all" else f"{VAR}_{SUBSET}"
SEED = 42
RUNS = 300  # 合意クラスタリングで k-means を回す回数


def ctfidf(groups, docs, top=8):
    from sklearn.feature_extraction.text import CountVectorizer
    extra = {"study", "paper", "propose", "proposed", "results", "method", "methods", "using", "based", "data", "model", "models",
             "approach", "analysis", "use", "used", "show", "new", "also", "findings", "however", "research", "japan", "japanese"}
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    cv = CountVectorizer(stop_words=list(ENGLISH_STOP_WORDS | extra), ngram_range=(1, 2), min_df=2, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z\-]{2,}\b")
    cls = sorted(groups)
    joined = [" ".join(docs[i]["text_for_terms"] for i in groups[c] if docs[i]["text_for_terms"]) or "x" for c in cls]
    X = cv.fit_transform(joined).toarray().astype(float)
    tf = X / np.maximum(X.sum(1, keepdims=True), 1)
    idf = np.log(1 + X.sum() / np.maximum(X.sum(0), 1))
    S = tf * idf
    V = cv.get_feature_names_out()
    return {c: [V[j] for j in S[i].argsort()[::-1][:top]] for i, c in enumerate(cls)}


def consensus(E, k, seeds):
    """合意クラスタリング。k-means（初期値1つ）を乱数を変えて何度も回し、2本の論文が同じ塊に入った割合を似ている度合いとして、
    スペクトラルクラスタリングで k 個にまとめる。k-means 1回の結果は初期値で大きく変わる（乱数を変えた結果どうしの ARI が 0.5 前後）ため。"""
    from sklearn.cluster import KMeans, SpectralClustering
    A = np.zeros((len(E), len(E)))
    for s in seeds:
        l = KMeans(k, n_init=1, random_state=s).fit_predict(E)
        A += l[:, None] == l[None, :]
    A /= len(seeds)
    return SpectralClustering(k, affinity="precomputed", random_state=0, assign_labels="cluster_qr").fit_predict(A)


def main():
    import umap
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score, adjusted_rand_score
    docs = [json.loads(l) for l in open(CLEAN / "corpus.jsonl", encoding="utf-8")]
    roster = {r["hri_id"]: r for r in csv.DictReader(open(CLEAN / "roster.csv", encoding="utf-8"))}
    theses = list(csv.DictReader(open(CLEAN / "master_theses.csv", encoding="utf-8")))
    E = np.load(CLEAN / f"emb_docs_{VAR}.npy"); T = np.load(CLEAN / f"emb_theses_{VAR}.npy")
    import importlib
    dt, _ = importlib.import_module("06_embed").texts_for(VAR, docs, theses)
    for d, t in zip(docs, dt):
        d["text_for_terms"] = t if (VAR != "orig" or d["lang"] == "en") else ""
    if SUBSET == "tenure":  # 着任中の論文だけ残し、論文の先生も着任中の人だけにする
        flags = json.loads((CLEAN / "tenure_flags.json").read_text(encoding="utf-8"))
        keep = [i for i, d in enumerate(docs) if flags[d["doc_id"]]["status"] == "in"]
        docs = [{**docs[i], "faculty": flags[docs[i]["doc_id"]]["faculty_in"]} for i in keep]
        E = E[keep]

    # 先生の重心（論文1本を同じ重さで）
    fac_docs = defaultdict(list)
    for i, d in enumerate(docs):
        for h in d["faculty"]:
            fac_docs[h].append(i)
    fac = sorted(h for h in fac_docs if len(fac_docs[h]) >= 2)
    C = np.stack([E[fac_docs[h]].mean(0) for h in fac]); C /= np.linalg.norm(C, axis=1, keepdims=True)

    # 2次元
    red = umap.UMAP(n_neighbors=15, min_dist=0.08, metric="cosine", random_state=SEED).fit(E)
    XY, TXY, CXY = red.embedding_, red.transform(T), red.transform(C)

    # 塊
    sil = {k: silhouette_score(E, KMeans(k, n_init=10, random_state=SEED).fit_predict(E), metric="cosine") for k in range(6, 17, 2)}
    lab = consensus(E, K, range(0, RUNS))
    stab = adjusted_rand_score(lab, consensus(E, K, range(RUNS, 2 * RUNS)))  # 別の乱数で作り直しても同じ分け方になるか
    groups = {c: list(np.where(lab == c)[0]) for c in range(K)}
    terms = ctfidf(groups, docs)

    lines = [f"# 分析メモ [{TAG}]（論文 {len(docs)} 本、要旨あり {sum(d['has_abstract'] for d in docs)}、修論 {len(theses)} 本、k={K}）", "",
             "シルエット係数（cosine、k-means 1回）: " + ", ".join(f"k={k}: {v:.3f}" for k, v in sil.items()), "",
             f"合意クラスタリング（k-means {RUNS} 回）の安定性：別の {RUNS} 回で作り直した結果との ARI {stab:.2f}", "", "## 塊", ""]
    clusters = []
    for c in range(K):
        idx = groups[c]
        who = Counter(roster[h]["name"] for i in idx for h in docs[i]["faculty"]).most_common(4)
        ja_title_only = sum(1 for i in idx if not docs[i]["has_abstract"] and docs[i]["lang"] == "ja")
        cen = E[idx].mean(0)
        rep = [docs[i]["title"] for i in sorted(idx, key=lambda i: -float(E[i] @ cen))[:5]]
        top_share = who[0][1] / max(1, sum(n for _, n in Counter(h for i in idx for h in docs[i]["faculty"]).items()))
        clusters.append({"id": c, "n": len(idx), "terms": terms[c], "faculty": who, "ja_title_only": ja_title_only,
                         "top_faculty_share": round(top_share, 2), "examples": rep, "xy": XY[idx].mean(0).tolist()})
        lines += [f"### C{c}（{len(idx)} 本、題名だけの日本語 {ja_title_only}、最多の先生の割合 {top_share:.0%}）",
                  "- 特徴語: " + ", ".join(terms[c]), "- 先生: " + ", ".join(f"{n}({k})" for n, k in who),
                  "- 代表: " + " / ".join(t[:70] for t in rep), ""]

    # 先生どうしの近さ
    S = C @ C.T
    pairs = sorted(((S[i, j], fac[i], fac[j]) for i in range(len(fac)) for j in range(i + 1, len(fac))), reverse=True)
    lines += ["## 研究が近い先生の組（重心の cosine、上位12）", ""] + \
             [f"- {roster[a]['name']} × {roster[b]['name']}: {s:.3f}" for s, a, b in pairs[:12]] + [""]

    # 修論 → 近い先生
    TS = T @ C.T
    th_out, ranks = [], []
    for t, row, xy in zip(theses, TS, TXY):
        order = [fac[j] for j in row.argsort()[::-1]]
        rank = order.index(t["advisor_hri"]) + 1 if t["advisor_hri"] in order else None
        ranks.append(rank)
        th_out.append({**t, "xy": xy.tolist(), "nearest": [roster[h]["name"] for h in order[:3]], "advisor_rank": rank})
    valid = [r for r in ranks if r]
    hub = Counter(n for t in th_out for n in t["nearest"])
    n_fac = len(fac)
    lines += [f"## 修論題目と指導教員（先生 {n_fac} 人のうち何番目に近いか）", "",
              f"- 1位 {sum(r == 1 for r in valid)} / 3位以内 {sum(r <= 3 for r in valid)} / 対象 {len(valid)} 本（無作為なら1位は約 {len(valid)/n_fac:.1f} 本、3位以内は約 {3*len(valid)/n_fac:.1f} 本）",
              "- 近い先生の上位3人に入った回数（多すぎる先生は言語や形式で引き寄せている疑い）: " + ", ".join(f"{n}({k})" for n, k in hub.most_common(6)),
              f"- 日本語の題目に限ると 3位以内 {sum(1 for r, t in zip(ranks, theses) if r and r <= 3 and t['lang']=='ja')} / {sum(1 for r, t in zip(ranks, theses) if r and t['lang']=='ja')}", ""]
    for t in th_out:
        lines.append(f"- [{t['advisor_rank']}位] {t['title'][:60]}（指導 {t['advisor']}／近い順 {', '.join(t['nearest'])}）")

    # 言語の偏り
    ja_idx = [i for i, d in enumerate(docs) if d["lang"] == "ja"]
    lines += ["", "## 言語の偏りの確認", "",
              f"- 日本語の文書 {len(ja_idx)} 本の塊の分布: {dict(Counter(int(lab[i]) for i in ja_idx))}"]
    same = tot = 0
    for h, idx in fac_docs.items():
        en_c = Counter(int(lab[i]) for i in idx if docs[i]["lang"] == "en")
        if not en_c:
            continue
        main_c = en_c.most_common(1)[0][0]
        for i in idx:
            if docs[i]["lang"] == "ja":
                tot += 1; same += int(lab[i]) == main_c
    lines.append(f"- 日英両方の論文がある先生で、日本語の論文がその先生の英語論文の主な塊に入った割合: {same}/{tot}")

    json.dump({
        "docs": [{"doc_id": d["doc_id"], "title": d["title"], "year": d["year"], "faculty": [roster[h]["name"] for h in d["faculty"]],
                  "has_abstract": d["has_abstract"], "lang": d["lang"], "doi": d["doi"], "cluster": int(l), "x": float(x), "y": float(y)}
                 for d, l, (x, y) in zip(docs, lab, XY)],
        "clusters": clusters,
        "faculty": [{"hri_id": h, "name": roster[h]["name"], "name_en": roster[h]["name_en"], "n": len(fac_docs[h]),
                     "x": float(x), "y": float(y)} for h, (x, y) in zip(fac, CXY)],
        "theses": th_out,
    }, open(CLEAN / f"map_{TAG}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else int(o))
    (ROOT / f"notes/analysis_{TAG}.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))


if __name__ == "__main__":
    main()
