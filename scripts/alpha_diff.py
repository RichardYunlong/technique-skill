#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
与基准版做 alpha 逐像素差分 —— 抠图/修补交付前的必做检查。

用法（Windows PowerShell）:
  python alpha_diff.py --base "基准版目录或文件" --new "新版目录或文件" --out "差分图输出目录"

输出:
  逐张 JSON 摘要 + <name>_diff.png 差分图（红=新版被削掉的像素，绿=新版新增的像素，灰=两者都有）

判据:
  - removed_px（被削像素）只允许是真正的背景。removed_inside_body_px > 0 表示削进了基准人物本体内部，直接判不通过。
  - added_px（新增像素）要逐个复核：新增的是模型补回的真实内容，还是把缝隙里的白底当主体填实。
"""
import argparse, json, os, sys
import numpy as np
from PIL import Image

IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
try:
    from scipy import ndimage
    HAVE_SCIPY = True
except Exception:
    HAVE_SCIPY = False


def collect(path, recursive=False):
    """默认只取目录第一层的图片（避免把对比图/子目录当成待检文件）。
    需要跨层比较时传 recursive=True。"""
    if os.path.isfile(path):
        return {os.path.splitext(os.path.basename(path))[0]: path}
    out = {}
    if recursive:
        for root, _dirs, files in os.walk(path):
            for f in sorted(files):
                if f.lower().endswith(IMG_EXT):
                    out[os.path.splitext(f)[0]] = os.path.join(root, f)
    else:
        for f in sorted(os.listdir(path)):
            p = os.path.join(path, f)
            if os.path.isfile(p) and f.lower().endswith(IMG_EXT):
                out[os.path.splitext(f)[0]] = p
    return out


def alpha_of(p):
    im = Image.open(p)
    if im.mode != "RGBA":
        im = im.convert("RGBA")
    return np.array(im)[..., 3]


def bbox(mask):
    ys, xs = np.nonzero(mask)
    if ys.size == 0:
        return None
    return {
        "x": [int(xs.min()), int(xs.max())],
        "y": [int(ys.min()), int(ys.max())],
        "w": int(xs.max() - xs.min() + 1),
        "h": int(ys.max() - ys.min() + 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="基准版（已确认版本）目录或文件")
    ap.add_argument("--new", required=True, help="新版（待交付）目录或文件")
    ap.add_argument("--out", default=None, help="差分图输出目录")
    ap.add_argument("--thresh", type=int, default=128, help="实心判定阈值（alpha>=thresh 视为实心）")
    ap.add_argument("--json", default=None, help="把摘要额外写成 JSON 文件")
    ap.add_argument("--recursive", action="store_true", help="递归遍历子目录（默认只看第一层）")
    args = ap.parse_args()

    base = collect(args.base, args.recursive)
    new = collect(args.new, args.recursive)
    if not base or not new:
        print("ERROR: 基准版或新版为空", file=sys.stderr)
        return 2
    if args.out:
        os.makedirs(args.out, exist_ok=True)

    rows = []
    for stem in sorted(new):
        if stem not in base:
            rows.append({"file": stem, "status": "基准版无同名文件，无法比较"})
            continue
        b = alpha_of(base[stem])
        a = alpha_of(new[stem])
        if b.shape != a.shape:
            rows.append({"file": stem, "status": "尺寸不一致 base=%s new=%s，跳过" % (b.shape, a.shape)})
            continue

        bsolid = b >= args.thresh
        asolid = a >= args.thresh
        removed = bsolid & ~asolid      # 基准有、新版没了 -> 被削
        added = asolid & ~bsolid        # 基准没有、新版有 -> 新增

        row = {
            "file": stem,
            "base_solid_px": int(bsolid.sum()),
            "new_solid_px": int(asolid.sum()),
            "removed_px": int(removed.sum()),
            "removed_bbox": bbox(removed),
            "added_px": int(added.sum()),
            "added_bbox": bbox(added),
            "alpha_changed_px": int((b != a).sum()),
        }

        if HAVE_SCIPY:
            inner = ndimage.binary_erosion(bsolid, iterations=3)
            row["removed_inside_body_px"] = int((removed & inner).sum())
            # 封闭缺口：被削像素里那些四周还是实心的 -> 人物身上被挖出洞
            filled = ndimage.binary_fill_holes(asolid)
            row["new_hole_px"] = int((filled & ~asolid).sum())
        else:
            row["removed_inside_body_px"] = None
            row["note"] = "未装 scipy，无法算体内被削像素；请 pip install scipy"

        if args.out and (removed.any() or added.any()):
            h, w = b.shape
            rgb = np.zeros((h, w, 3), np.uint8)
            rgb[bsolid & asolid] = (170, 170, 170)
            rgb[removed] = (255, 40, 40)
            rgb[added] = (40, 220, 60)
            p = os.path.join(args.out, "%s_diff.png" % stem)
            Image.fromarray(rgb).save(p)
            row["diff_png"] = p

        rows.append(row)

    text = json.dumps(rows, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
