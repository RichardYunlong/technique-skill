#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
抠图/修补成品的双向核对审计 —— 交付前必跑。

用法（Windows PowerShell）:
  python matte_audit.py --src "原图目录" --out "成品目录" [--ref "旧版目录"] [--json 报告.json]

检查项与判据（不通过就写「不通过」，不要写「基本通过」）:
  A 正向残留  原图 alpha<26 的位置，成品在深底上仍可见亮像素 -> 残留。含不透明白点、偏绿像素。
              不得把这类像素解释成「原渲染发丝 / 皮肤高光」。
  B 反向被削  原图 alpha>=26 的位置，成品 alpha<26 -> 被削。按原图亮度分三类：
              纯白>=245(可接受=背景) / 浅灰200-245(需复核) / 深色<200(不可接受=削到人物本体)。
  C 缝隙填实  旧版透明、新版变成不透明白块的像素。多模型取并集时最容易犯：
              手臂与身体之间、双腿之间、飘带之间、腋下。
  D 虫蛀洞    人物实心轮廓（fill_holes(alpha>127)）内部 alpha<77 的透明像素。
  E 边缘亮像素 轮廓内侧 2px 与半透明边缘带在深底上的可见亮度。

依赖: numpy, Pillow, scipy
"""
import argparse, json, os, sys
import numpy as np
from PIL import Image

try:
    from scipy import ndimage
except Exception:
    print("ERROR: 需要 scipy（pip install scipy）", file=sys.stderr)
    sys.exit(2)

IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
DARK = np.array([30, 30, 36], np.float32)   # 深底：白点在深底上才看得见


def collect(path, recursive=False):
    """默认只取目录第一层的图片，避免把对比图/子目录当成待检文件。"""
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
            fp = os.path.join(path, f)
            if os.path.isfile(fp) and f.lower().endswith(IMG_EXT):
                out[os.path.splitext(f)[0]] = fp
    return out


def load(p):
    im = Image.open(p)
    if im.mode != "RGBA":
        im = im.convert("RGBA")
    return np.array(im)


def bbox(mask):
    ys, xs = np.nonzero(mask)
    if ys.size == 0:
        return None
    return {"x": [int(xs.min()), int(xs.max())], "y": [int(ys.min()), int(ys.max())]}


def coords(mask, limit=40):
    ys, xs = np.nonzero(mask)
    out = []
    for i in range(min(limit, ys.size)):
        out.append({"x": int(xs[i]), "y": int(ys[i])})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="原图目录/文件（同名，用于双向核对）")
    ap.add_argument("--out", required=True, help="成品目录/文件")
    ap.add_argument("--ref", default=None, help="旧版目录/文件（用于查缝隙填实）")
    ap.add_argument("--json", default=None, help="报告输出路径")
    ap.add_argument("--alpha-src", type=int, default=26, help="原图透明判定（alpha<此值算背景）")
    ap.add_argument("--alpha-new", type=int, default=26, help="成品透明判定")
    ap.add_argument("--recursive", action="store_true", help="递归遍历子目录（默认只看第一层）")
    args = ap.parse_args()

    srcs = collect(args.src, args.recursive)
    outs = collect(args.out, args.recursive)
    refs = collect(args.ref, args.recursive) if args.ref else {}

    report = {"src": os.path.abspath(args.src), "out": os.path.abspath(args.out), "files": []}

    for stem in sorted(outs):
        if stem not in srcs:
            report["files"].append({"file": stem, "status": "原图目录无同名文件，跳过"})
            continue
        s = load(srcs[stem])
        o = load(outs[stem])
        if s.shape != o.shape:
            report["files"].append({"file": stem, "status": "尺寸不一致 %s vs %s，跳过" % (s.shape, o.shape)})
            continue

        sa = s[..., 3].astype(np.int16)
        oa = o[..., 3].astype(np.int16)
        srgb = s[..., :3].astype(np.int16)
        orgb = o[..., :3].astype(np.int16)
        af = o[..., 3:4].astype(np.float32) / 255.0
        comp = af * o[..., :3].astype(np.float32) + (1 - af) * DARK
        luma = comp.mean(axis=2)

        item = {"file": stem}

        # A 正向残留：原图透明处，成品在深底上可见的亮像素
        src_bg = sa < args.alpha_src
        vis = src_bg & (oa >= args.alpha_new) & (luma > DARK.mean() + 1)
        white_pts = vis & (oa >= 255) & (orgb.min(axis=2) >= 250)
        greenish = vis & ((orgb[..., 1].astype(np.int16) - orgb[..., 0].astype(np.int16)) > 8)
        item["A_residual_visible_px"] = int(vis.sum())
        item["A_residual_opaque_white_px"] = int(white_pts.sum())
        item["A_residual_greenish_px"] = int(greenish.sum())
        item["A_residual_bbox"] = bbox(vis)
        item["A_residual_coords_sample"] = coords(vis, 40)

        # B 反向被削：原图有内容处，成品被削掉
        rem = (sa >= args.alpha_src) & (oa < args.alpha_new)
        mn = srgb.min(axis=2)
        rem_white = rem & (mn >= 245)
        rem_gray = rem & (mn >= 200) & (mn < 245)
        rem_dark = rem & (mn < 200)
        item["B_removed_px"] = int(rem.sum())
        item["B_removed_bg_white_px"] = int(rem_white.sum())
        item["B_removed_light_gray_px"] = int(rem_gray.sum())
        item["B_removed_dark_px"] = int(rem_dark.sum())
        item["B_removed_dark_bbox"] = bbox(rem_dark)
        item["B_removed_dark_coords_sample"] = coords(rem_dark, 40)

        # C 缝隙填实：旧版透明 -> 新版不透明纯白
        if refs and stem in refs:
            r = load(refs[stem])
            if r.shape == o.shape:
                ra = r[..., 3].astype(np.int16)
                fill = (ra < args.alpha_src) & (oa >= 255) & (orgb.min(axis=2) >= 235)
                item["C_gap_filled_px"] = int(fill.sum())
                item["C_gap_filled_bbox"] = bbox(fill)
                item["C_gap_filled_coords"] = coords(fill, 60)
            else:
                item["C_status"] = "旧版尺寸不一致，跳过"
        else:
            item["C_status"] = "未提供 --ref，跳过缝隙填实检查"

        # D 虫蛀洞：人物实心轮廓内部被抠成透明
        core = ndimage.binary_fill_holes(oa > 127)
        holes = core & (oa < 77)
        item["D_hole_px"] = int(holes.sum())
        item["D_hole_bbox"] = bbox(holes)

        # E 边缘亮像素（深底上可见）
        solid = oa > 127
        inner = solid & ~ndimage.binary_dilation(solid, iterations=2)
        soft = (oa > 5) & (oa < 250)
        item["E_inner_edge_bright_px"] = int((inner & (luma > DARK.mean() + 25)).sum())
        item["E_soft_edge_bright_px"] = int((soft & (luma > DARK.mean() + 25)).sum())
        item["E_soft_edge_max_luma"] = float(luma[soft].max()) if soft.any() else 0.0

        fails = []
        if item["A_residual_visible_px"] > 0:
            fails.append("A 原图透明处仍有可见残留")
        if item["B_removed_dark_px"] > 0:
            fails.append("B 原图深色内容被削掉")
        if item.get("C_gap_filled_px", 0) > 0:
            fails.append("C 缝隙被填成不透明白块")
        if item["D_hole_px"] > 0:
            fails.append("D 人物实心轮廓内部有虫蛀洞")
        item["verdict"] = ("不通过: " + "; ".join(fails)) if fails else "通过（仍需三底叠底放大目视确认）"

        report["files"].append(item)

    text = json.dumps(report, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
