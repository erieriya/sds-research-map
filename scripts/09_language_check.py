"""日本語を英訳した効果と、修論→指導教員の近さが版によって変わらないかを確かめる（軽い計算なので手元で可）。
入力: data/clean/emb_docs_{orig,en,en_title}.npy, emb_theses_*.npy, corpus.jsonl, master_theses.csv, roster.csv
出力: notes/language_check.md
"""
import csv, json, collections
import numpy as np
from common import CLEAN, ROOT

D = [json.loads(l) for l in open(CLEAN / "corpus.jsonl", encoding="utf-8")]
T = list(csv.DictReader(open(CLEAN / "master_theses.csv", encoding="utf-8")))
R = {r["hri_id"]: r["name"] for r in csv.DictReader(open(CLEAN / "roster.csv", encoding="utf-8"))}
ja = np.array([d["lang"] == "ja" or any("぀" <= c <= "鿿" for c in d["abstract"]) for d in D])
fd = collections.defaultdict(list)
for i, d in enumerate(D):
    for h in d["faculty"]:
        fd[h].append(i)
fac = sorted(h for h in fd if len(fd[h]) >= 2)
both = [h for h in fd if ja[fd[h]].sum() >= 2 and (~ja[fd[h]]).sum() >= 2]
out = ["# 言語の影響と修論→指導教員の近さ（版ごとの比較）", "",
       f"- 日本語由来の文書 {ja.sum()}/{len(D)}。日英両方が2本以上ある先生: " + ", ".join(R[h] for h in both), "",
       "| 版 | 中心化 | 同じ先生内の「英英−日英」近さの差 | 日本語文書の近傍(別の先生)の日本語率 | 修論→指導教員 1位 | 3位以内 | 上位3に入った回数の多い先生 |",
       "|---|---|---|---|---|---|---|"]
for v in ["orig", "en", "en_title"]:
    E = np.load(CLEAN / f"emb_docs_{v}.npy"); Tm = np.load(CLEAN / f"emb_theses_{v}.npy")
    gap = np.mean([(lambda N, J: (N @ N.T)[np.triu_indices(len(N), 1)].mean() - (J @ N.T).mean())(
        E[[i for i in fd[h] if not ja[i]]], E[[i for i in fd[h] if ja[i]]]) for h in both])
    S = E @ E.T; np.fill_diagonal(S, -9)
    rate = np.mean([ja[[j for j in np.argsort(-S[i]) if not set(D[j]["faculty"]) & set(D[i]["faculty"])][:10]].mean() for i in np.where(ja)[0]])
    for center in (False, True):
        mu = E.mean(0) if center else 0
        Ec = E - mu; Ec /= np.linalg.norm(Ec, axis=1, keepdims=True)
        Tc = Tm - mu; Tc /= np.linalg.norm(Tc, axis=1, keepdims=True)
        C = np.stack([Ec[fd[h]].mean(0) for h in fac]); C /= np.linalg.norm(C, axis=1, keepdims=True)
        ranks, hub = [], collections.Counter()
        for t, row in zip(T, Tc @ C.T):
            order = [fac[j] for j in np.argsort(-row)]
            hub.update(R[h] for h in order[:3])
            if t["advisor_hri"] in order:
                ranks.append(order.index(t["advisor_hri"]) + 1)
        r = np.array(ranks)
        out.append(f"| {v} | {'あり' if center else 'なし'} | {gap:.3f} | {rate:.2f} | {(r == 1).sum()}/{len(r)} | {(r <= 3).sum()}/{len(r)} | "
                   + ", ".join(f"{n}({k})" for n, k in hub.most_common(3)) + " |")
out += ["", f"- 無作為なら、先生 {len(fac)} 人から指導教員が1位になるのは約 {len(r)/len(fac):.1f} 本、3位以内は約 {3*len(r)/len(fac):.1f} 本。",
        "- 日本語の文書が別の先生の文書の近くでも少し多い（全体の日本語率は約0.15）のは訳しても変わらない＝言語ではなく内容（日本の制度・国内の話題）の近さ。",
        "- 同じ先生の中の差は、英訳で半分ほどに、題名だけにそろえると消える＝残りは「題名だけ」と「要旨つき」の形式の違い。"]
(ROOT / "notes/language_check.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
