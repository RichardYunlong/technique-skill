#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
叠底对比图生成 —— 抠图/修补交付前的目视检查工具。

用法（Windows PowerShell）:
  python composite_sheet.py --in "成品目录或文件" --outdir "对比图目录" [--crop "x0,y0,x1,y1"] [--zoom 4] [--bgs white,gray,blue]

产出:
  <name>_三底.png    同一张图叠在白底 / 中灰底 / 深蓝底上的横向对照
  <name>_放大_*.png  指定裁剪框放大后的三底对照（放大默认 4 倍）

为什么必须叠底放大:
  白色衣服在白底上会融进背景，深色笔触在深底上看不出来；背景残留常表现为一串白色小点，
  只看全览缩略图看不出来。中灰底(128,128,128)与深蓝底(20,60,110)一起用才能同时暴露两边的问题。

依赖: numpy, Pillow
"""
import argparse, os, sys
from PIL import Image, ImageDraw, ImageFont

BGS = {
    "white": (255, 255, 255),
    "gray": (128, 128, 128),
    "blue": (20, 60, 110),
    "dark": (30, 30, 36),
    "black": (0, 0, 0),
}
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")


def collect(paths):
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
            continue
        for root, _dirs, names in os.walk(p):
            for n in sorted(names):
                if n.lower().endswith(IMG_EXT):
                    files.append(os.path.join(root, n))
    return files


def font(size):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def on_bg(im, color):
    if im.mode != "RGBA":
        return im.convert("RGB")
    base = Image.new("RGBA", im.size, tuple(color) + (255,))
    return Image.alpha_composite(base, im).convert("RGB")


def build_panels(im, box, zoom, bg_names, F, title):
    tiles = []
    for name in bg_names:
        p = on_bg(im, BGS[name])
        if box:
            p = p.crop(box)
        if zoom and zoom > 1:
            p = p.resize((int(p.width * zoom), int(p.height * zoom)), Image.LANCZOS)
        tiles.append((p, name))
    tw = max(t[0].width for t in tiles)
    th = max(t[0].height for t in tiles)
    strip = Image.new("RGB", (tw * len(tiles) + 10 * (len(tiles) - 1), th + 26), (110, 110, 110))
    d = ImageDraw.Draw(strip)
    for i, (p, label) in enumerate(tiles):
        x = i * (tw + 10)
        strip.paste(p, (x, 26))
        d.text((x + 6, 6), "%s | %s" % (title, label), fill=(255, 255, 255), font=F)
    return strip


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="ins", nargs="+", required=True, help="成品目录或文件（可多个）")
    ap.add_argument("--outdir", required=True, help="对比图输出目录")
    ap.add_argument("--crop", default=None, help="裁剪框 x0,y0,x1,y1（留空则出全幅）")
    ap.add_argument("--zoom", type=float, default=0, help="放大倍数，0=不放大")
    ap.add_argument("--bgs", default="white,gray,blue", help="底色列表，逗号分隔，可用 " + ",".join(BGS))
    ap.add_argument("--prefix", default="", help="输出文件名前缀")
    args = ap.parse_args()

    bg_names = [b.strip() for b in args.bgs.split(",") if b.strip() in BGS]
    if not bg_names:
        print("ERROR: --bgs 无有效底色，可用: " + ",".join(BGS), file=sys.stderr)
        return 2

    files = collect(args.ins)
    if not files:
        print("ERROR: 没找到图片", file=sys.stderr)
        return 2
    os.makedirs(args.outdir, exist_ok=True)

    box = None
    if args.crop:
        box = tuple(int(v) for v in args.crop.split(","))
        if len(box) != 4:
            print("ERROR: --crop 需要 4 个整数 x0,y0,x1,y1", file=sys.stderr)
            return 2

    F = font(18)
    for p in files:
        im = Image.open(p)
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        stem = os.path.splitext(os.path.basename(p))[0]
        title = args.prefix + stem
        tag = "放大" if box else "全幅"
        out = os.path.join(args.outdir, "%s_%s_三底.png" % (stem, tag))
        build_panels(im, box, args.zoom, bg_names, F, title).save(out)
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
