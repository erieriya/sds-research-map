"""SDS 研究科の修士論文の題目一覧（2024・2025年度）を読み取る。
取得元: https://www.sds.hit-u.ac.jp/research/theses/{2024,2025}/（中間証明書を補って取得: data/raw/ca_bundle_sds.pem）
出力: data/clean/master_theses.csv（年度, 題目, 指導教員, 指導教員の hri_id）
"""
import csv, html, re
from common import CLEAN, RAW, is_japanese

roster = list(csv.DictReader(open(CLEAN / "roster.csv", encoding="utf-8")))
key = {re.sub(r"\s+", "", r["name"]): r["hri_id"] for r in roster}
key["ウ・ユジン"] = key["WooYujin"]  # 研究者情報は英字表記
rows = []
for fy in (2024, 2025):
    s = (RAW / f"sds_research_theses_{fy}_.html").read_text(encoding="utf-8")
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S):
        tds = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", td))).strip() for td in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        if len(tds) >= 3 and tds[0].isdigit():
            adv = re.sub(r"[\s　]+", "", tds[2])
            rows.append({"fiscal_year": fy, "title": tds[1], "advisor": tds[2], "advisor_hri": key.get(adv, ""),
                         "lang": "ja" if is_japanese(tds[1]) else "en"})
with open(CLEAN / "master_theses.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
from collections import Counter
print(len(rows), Counter(r["fiscal_year"] for r in rows), Counter(r["lang"] for r in rows))
print("指導教員が名簿にない:", [r["advisor"] for r in rows if not r["advisor_hri"]])
print(Counter(r["advisor"] for r in rows).most_common())
