# SDS の論文の分布

一橋大学ソーシャル・データサイエンス学部・研究科（SDS）の先生方が、2023年以降、SDS に着任してから出した論文を、内容が近いものほど近くに置いた図にするコードです。
操作できるページ：https://erieriya.github.io/sds-research-map/ （`docs/`）
[一橋大学 ソーシャル・データサイエンス学部 Advent Calendar 2026](https://qiita.com/advent-calendar/2026/sds) の記事のために作りました。

![SDS の論文の分布](figs/en_tenure_fig1_map.png)

## 手順

| スクリプト | すること | 動かす場所 |
|---|---|---|
| `01_parse_hri.py` | 一橋大学研究者情報の「研究活動」ページから、SDS 教員の名簿と論文一覧（2023年以降）を読む | 手元 |
| `02_match_hri.py` | 論文に要旨を付ける（OpenAlex → Crossref → Semantic Scholar） | 手元 |
| `03_parse_theses.py` | 修士論文の題目一覧を読む | 手元 |
| `04_expand_openalex.py` | 一覧に漏れた論文を OpenAlex から足す（その先生の著者欄に一橋大学の所属があるものだけ） | 手元 |
| `05_build_corpus.py` | 図に載せる論文の集合を作る | 手元 |
| `05b_translate.py` | 日本語の題名・要旨を PLaMo 3 Translate で英訳する | GPU |
| `05c_tenure.py` | 論文が SDS に着任してから出たものかを判定し、著者欄から共著の先生を足し、同じ論文の重複をまとめる（着任期間は `data/clean/tenure.csv`） | 手元 |
| `06_embed.py` | BAAI/bge-m3 で埋め込む | GPU |
| `07_analyze.py` | UMAP で2次元にし、合意クラスタリング（k-means を300回）で塊に分ける | 手元 |
| `08_plot.py` | 記事用の図を描く | 手元 |
| `09_language_check.py` | 英訳の効果を確かめる | 手元 |
| `10_web.py` | 操作できるページ（`docs/index.html`）が読むデータ `docs/data.js` を書き出す（題名・年・先生・DOI・塊・位置。要旨と英訳は入れない） | 手元 |
| `11_shots.py` | 操作できるページの画面を撮って記事用の画像にする（playwright） | 手元 |

実行例：`python scripts/07_analyze.py 9 en tenure`、`python scripts/08_plot.py en_tenure`、`python scripts/10_web.py en_tenure`

研究者情報と SDS サイトのページは、あらかじめ `data/raw/` に保存してから読んでいます。OpenAlex の API キーを使うときは、環境変数 `OPENALEX_API_KEY` か、`.openalex_key`（git には入れない）に書きます。

主な環境：Python 3.12、numpy、scikit-learn、umap-learn、matplotlib、sentence-transformers（埋め込み）、vLLM 0.31（英訳）。

## このリポジトリに入れていないもの

- 取得した生データ（`data/raw/`）と、要旨を含む中間データ（`data/clean/` の大半）。要旨には出版社の著作権があるためです。
- 英訳の結果。

## 英訳について

Built with PLaMo

日本語の題名・要旨は PLaMo 3 Translate 8B（`pfnet/plamo-3-translate-8b`）で英訳しました。図に使った英訳は PLaMo 3 Translate の出力です（PLaMo Community License）。
