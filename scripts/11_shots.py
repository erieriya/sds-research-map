"""操作できるページ（docs/index.html）の画面を撮って、記事用の PNG にする。手元で動く。

前提: docs/ を http://127.0.0.1:8000/ で配信している（python -m http.server 8000 --bind 127.0.0.1、docs/ の中で）
      playwright と chromium（python -m playwright install chromium）
日本語のゴシック体が WSL にないときは、Windows のフォントを fontconfig で読ませる（下の FONTS）。
出力: figs/page_overview.png（全体）, figs/page_tooltip.png（吹き出しが出ている様子）, figs/page_filter.png（先生で絞り込んだ様子）
"""
import os, sys, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"
FONTS = "/mnt/c/Windows/Fonts"
TIP_TITLE = "通時的な類似度行列に基づく単語の意味変化の分析"  # 吹き出しを出す論文（題名の書き出し。右側の空いた所に吹き出しが出るもの）
FILTER = "本武陽一"  # 絞り込みの例（複数の塊にまたがる先生）


def fontconfig():
    if not Path(FONTS).exists():
        return
    conf = Path(tempfile.gettempdir()) / "sds_shots_fonts.conf"
    conf.write_text(f'<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>'
                    f'<include ignore_missing="yes">/etc/fonts/fonts.conf</include><dir>{FONTS}</dir></fontconfig>')
    os.environ["FONTCONFIG_FILE"] = str(conf)


def main():
    fontconfig()
    out = ROOT / "figs"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1200, "height": 1600}, device_scale_factor=2, color_scheme="light")
        pg.goto(URL); pg.wait_for_timeout(500)
        top = pg.locator("h1").bounding_box()["y"] - 16
        chart = pg.locator("#chart").bounding_box()
        clip = {"x": 0, "y": top, "width": 1200, "height": chart["y"] + chart["height"] + 4 - top}
        pg.screenshot(path=out / "page_overview.png", clip=clip)

        i = pg.evaluate("t => window.SDS_DATA.papers.findIndex(p => p.t.startsWith(t))", TIP_TITLE)
        pg.locator(f'circle[data-i="{i}"]').hover(); pg.wait_for_timeout(300)
        pg.screenshot(path=out / "page_tooltip.png", clip={"x": chart["x"], "y": chart["y"], "width": chart["width"], "height": chart["height"]})

        pg.mouse.move(5, 5); pg.wait_for_timeout(200)
        pg.select_option("#fac", label=f"{FILTER} 先生"); pg.wait_for_timeout(300)
        ctl = pg.locator(".controls").bounding_box()
        pg.screenshot(path=out / "page_filter.png", clip={"x": 0, "y": ctl["y"] - 12, "width": 1200, "height": chart["y"] + chart["height"] + 4 - ctl["y"] + 12})
        b.close()
    print("written:", [f"figs/{n}" for n in ("page_overview.png", "page_tooltip.png", "page_filter.png")])


if __name__ == "__main__":
    main()
