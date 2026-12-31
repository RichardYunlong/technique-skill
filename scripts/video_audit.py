#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
视频逐帧统计 + 抽帧叠底 —— 绿幕成片 / 抠像结果的验收工具。

用法（Windows PowerShell）:
  python video_audit.py --video "成片.mp4" [选项]

选项:
  --mask-dir <目录>   逐帧人物遮罩（video_matte.py 产出，m000.png…）。给了才能自动判定
                      「底边地面线残留」与「人物被抠掉」。
  --raw <原始渲染.mp4> 原始渲染（模型直出）。给了才能自动判定「原始渲染里亮的内容
                      在成片里被抠成纯绿」。
  --outdir <目录>     抽帧与叠底图输出目录
  --json <路径>       逐帧统计 JSON
  --sample 24         抽帧数量
  --crop "x0,y0,x1,y1" 抽帧放大裁剪框
  --bgs white,gray,blue 叠底底色列表

覆盖全部帧统计（不是抽十几帧就报通过）:
  - pure_pct           严格纯绿 (r<=10, g>=244, b<=10) 占比
  - green_not_pure_pct 绿调但不纯的像素占比 -> 暗场/渐变绿没压平
  - bottom_span_pct    底边非绿像素的最大横向连续跨度 / 画面宽度
  - corners            四角 64x64 纯绿占比 + 是否被主体占用
  - ground_span_pct    （需遮罩）底边遮罩外非绿像素的横向跨度 -> 真正的地面线
  - subject_erased_px  （需遮罩）遮罩内却变成纯绿的像素 -> 头发/头饰/暗部被抠掉
  - raw_erased_px      （需原始渲染）原始渲染的亮内容在成片里被抠成纯绿的像素
  - open_field_not_pure_pct （需遮罩）距主体 >16px 的开阔绿场里「绿调但不纯」的占比。
      本机实测：交付版 max 2.45%、已知失败版 max 0.80%、原始渲染 39%–100%。
      该指标会把特效柔边算进来，所以不是"越接近 0 越好"，超过 5% 判不通过。
  - fx_hole_px         （需遮罩+原始渲染）特效内部被抠成纯绿的像素

判据:
  - ground_span_pct >= 60%         => 底边有贯穿画面的地面线/地平线残留，不通过
  - subject_erased_px / 遮罩像素 > 1% => 人物有部分被抠成纯绿，不通过
  - raw_erased_px > 画面 0.05%     => 原始渲染里的亮内容被抹掉，不通过
  - 没有遮罩时，bottom_span_pct 只作参考：宽结构可能是人物裙摆/披风/兵器，
    也可能是地面线，必须抽帧放大目视判定归属，不能只凭数字判不通过。
  - 统计通过后仍必须抽帧叠中灰底/深蓝底放大目视。
  - 叠底图里必须有真实画面：有遮罩时叠的是「遮罩抠像合成结果」，
    无遮罩时叠的是「原始帧」。空白底色图不能当成看过画面的证据。

依赖: numpy, Pillow; 需要 PATH 里有 ffmpeg / ffprobe
"""
import argparse, json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    from scipy import ndimage
    HAVE_SCIPY = True
except Exception:
    HAVE_SCIPY = False

BGS = {"white": (255, 255, 255), "gray": (128, 128, 128), "blue": (20, 60, 110)}
GROUND_SPAN_LIMIT = 60.0     # 底边遮罩外非绿跨度超过此百分比判为地面线
SUBJECT_ERASED_LIMIT = 0.01   # 遮罩内被抠成纯绿的比例上限
RAW_ERASED_LIMIT = 0.0005     # 原始渲染亮内容被抹掉的比例上限
# 开阔绿场里非纯绿像素的占比上限（百分比）。
# 本机实测基线：交付版 max 2.45% / 已知失败版 max 0.80% / 原始渲染 39%–100%。
# 注意该指标会把"特效柔边"算进来（特效不在人物遮罩内），所以阈值不能定成 0；
# 纯背景是否压平要看有没有大片非纯绿区，而不是要求整帧归零。
OPEN_FIELD_LIMIT = 5.0
FX_HOLE_LIMIT = 0              # 特效内部绿洞像素上限（历史合格值 0）


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json",
                        "-show_streams", "-show_format", path],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffprobe 失败: " + r.stderr[-500:])
    return json.loads(r.stdout)


def iter_frames(path, w, h):
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    fb = w * h * 3
    i = 0
    while True:
        buf = dec.stdout.read(fb)
        if len(buf) < fb:
            break
        yield i, np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 3)
        i += 1
    dec.wait()


def longest_run(row):
    best = 0
    cur = 0
    for v in row:
        cur = cur + 1 if v else 0
        if cur > best:
            best = cur
    return best


def mask_naming(mask_dir):
    """决定遮罩文件的编号方式。

    video_matte.py 产出的遮罩按【真实帧号】命名（--stride 4 时是 m000/m004/m008…），
    并把 stride 写进同目录的 masks.json；连续编号的遮罩（m000/m001/…，第 N 张对应
    第 N*stride 帧）则没有 masks.json。两种编号方式同时存在时以 masks.json 为准，
    否则遮罩会被错配到别的帧上——错配不会报错，只会让指标静默失效。
    """
    if not mask_dir:
        return "none", 1
    p = os.path.join(mask_dir, "masks.json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                j = json.load(f)
            return "index", int(j.get("stride", 1) or 1)
        except Exception:
            pass
    return "seq", 1


def load_mask(mask_dir, idx, stride=1, mode="seq"):
    """取第 idx 帧对应的遮罩。

    mode="index"：遮罩按真实帧号命名（video_matte.py --stride 4 时只有
    m000/m004/m008…），所以要向下取到最近的一个已算帧，否则四分之三的帧
    会找不到遮罩 —— 那样这些帧的地面线/人物被抠绿/开阔绿场指标会静默缺失。
    mode="seq"：遮罩连续编号，第 N 张对应第 N*stride 帧。
    """
    if not mask_dir:
        return None
    if mode == "index":
        st = max(1, stride)
        cands = [idx - (idx % st), idx]
    else:
        cands = [idx // max(1, stride)]
    for c in cands:
        for pat in ("m%03d.png", "f%03d.png", "%03d.png", "%04d.png"):
            p = os.path.join(mask_dir, pat % c)
            if os.path.exists(p):
                return np.array(Image.open(p).convert("L"))
    return None


def font(size):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True, help="成片/绿幕板")
    ap.add_argument("--raw", default=None, help="原始渲染（模型直出），用于查被抹掉的内容")
    ap.add_argument("--mask-dir", default=None, help="逐帧人物遮罩目录")
    ap.add_argument("--outdir", default=None, help="抽帧与叠底图输出目录")
    ap.add_argument("--json", default=None, help="逐帧统计 JSON 输出路径")
    ap.add_argument("--sample", type=int, default=24, help="抽帧数量")
    ap.add_argument("--crop", default=None, help="抽帧放大裁剪框 x0,y0,x1,y1")
    ap.add_argument("--bottom-rows", type=int, default=12, help="底边检查行数")
    ap.add_argument("--mask-stride", type=int, default=1, help="遮罩是按每 N 帧算一次时的步长")
    ap.add_argument("--bgs", default="white,gray,blue",
                    help="叠底底色列表，逗号分隔，可用 " + ",".join(BGS))
    args = ap.parse_args()

    bg_names = [b.strip() for b in args.bgs.split(",") if b.strip() in BGS]
    if not bg_names:
        print("ERROR: --bgs 无有效底色，可用: " + ",".join(BGS), file=sys.stderr)
        return 2

    info = probe(args.video)
    v = [s for s in info["streams"] if s.get("codec_type") == "video"][0]
    w, h = int(v["width"]), int(v["height"])
    num, den = (v.get("r_frame_rate") or "24/1").split("/")
    fps = float(num) / float(den) if float(den) else 24.0
    dur = float(v.get("duration") or info["format"].get("duration") or 0)

    raw_iter = iter_frames(args.raw, w, h) if args.raw else None
    raw_frame = next(raw_iter) if raw_iter else None

    mask_mode, mask_stride = mask_naming(args.mask_dir)
    # index 模式的步长由 masks.json 说了算；seq 模式用命令行传的 --mask-stride。
    mask_stride = max(1, mask_stride if mask_mode == "index" else args.mask_stride)
    rows = []
    for idx, f in iter_frames(args.video, w, h):
        a = f.astype(np.int16)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        pure = (r <= 10) & (g >= 244) & (b <= 10)
        greenish = (g > r + 18) & (g > b + 18)
        tot = float(f.shape[0] * f.shape[1])
        nonbg = ~pure
        ys, xs = np.nonzero(nonbg)
        bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if xs.size else None

        span = 0
        for y in range(max(0, h - args.bottom_rows), h):
            span = max(span, longest_run(nonbg[y]))

        corners = {}
        for nm, (x0, y0) in {"TL": (0, 0), "TR": (w - 64, 0),
                             "BL": (0, h - 64), "BR": (w - 64, h - 64)}.items():
            val = round(float(pure[y0:y0 + 64, x0:x0 + 64].mean() * 100), 2)
            occupied = bool(bbox and not (bbox[2] < x0 or bbox[0] > x0 + 63
                                          or bbox[3] < y0 or bbox[1] > y0 + 63))
            corners[nm] = {"pure_pct": val, "subject_may_cover": occupied}

        row = {
            "frame": idx,
            "t": round(idx / fps, 3),
            "pure_pct": round(float(pure.mean() * 100), 3),
            "green_not_pure_pct": round(float((greenish & ~pure).sum() / tot * 100), 4),
            "bottom_span_pct": round(100.0 * span / w, 2),
            "bottom10_pure_pct": round(float(pure[-10:, :].mean() * 100), 2),
            "corners": corners,
            "subject_pct": round(float(nonbg.mean() * 100), 3),
            "subject_bbox": bbox,
        }

        outside_mask = None
        mask = load_mask(args.mask_dir, idx, mask_stride, mask_mode)
        if mask is not None and mask.shape == (h, w):
            m = mask >= 128
            outside_nonbg = nonbg & (~m)
            gspan = 0
            for y in range(max(0, h - args.bottom_rows), h):
                gspan = max(gspan, longest_run(outside_nonbg[y]))
            erased = int((m & pure).sum())
            row["ground_span_pct"] = round(100.0 * gspan / w, 2)
            row["subject_erased_px"] = erased
            row["subject_erased_ratio"] = round(erased / max(1, int(m.sum())), 5)
            row["mask_px"] = int(m.sum())
            # 开阔绿场（距主体 >16px）里「绿调但不纯 #00FF00」的像素 -> 背景没压平
            if HAVE_SCIPY:
                dist = ndimage.distance_transform_edt(~m)
                openf = dist > 16
                bad_open = int((openf & greenish & ~pure).sum())
                row["open_field_not_pure_px"] = bad_open
                row["open_field_px"] = int(openf.sum())
                row["open_field_not_pure_pct"] = round(
                    100.0 * bad_open / max(1, int(openf.sum())), 5)
                outside_mask = (~m)

        if raw_iter is not None:
            ri, rf = raw_frame
            raw_frame = next(raw_iter, None)
            if rf is not None and rf.shape == f.shape:
                rv = rf.astype(np.int16).max(axis=2)
                lost = (rv > 140) & pure
                row["raw_erased_px"] = int(lost.sum())
                row["raw_erased_ratio"] = round(float(lost.sum()) / tot, 5)
                # 特效内部绿洞：原始渲染的亮内容（在人物遮罩之外）被抠成纯绿
                if outside_mask is not None:
                    row["fx_hole_px"] = int((lost & outside_mask).sum())

        rows.append(row)

    fails = []
    ground_hits = [x for x in rows if x.get("ground_span_pct", 0) >= GROUND_SPAN_LIMIT]
    if ground_hits:
        fails.append("底边贯穿地面线 %d 帧" % len(ground_hits))
    erased_hits = [x for x in rows if x.get("subject_erased_ratio", 0) > SUBJECT_ERASED_LIMIT]
    if erased_hits:
        fails.append("人物被抠成纯绿 %d 帧" % len(erased_hits))
    raw_hits = [x for x in rows if x.get("raw_erased_ratio", 0) > RAW_ERASED_LIMIT]
    if raw_hits:
        fails.append("原始渲染亮内容被抹掉 %d 帧" % len(raw_hits))
    open_hits = [x for x in rows
                 if x.get("open_field_not_pure_pct", 0) > OPEN_FIELD_LIMIT]
    if open_hits:
        fails.append("开阔绿场不纯 %d 帧" % len(open_hits))
    fx_hits = [x for x in rows if x.get("fx_hole_px", 0) > FX_HOLE_LIMIT]
    if fx_hits:
        fails.append("特效内部绿洞 %d 帧" % len(fx_hits))
    dirty_corner = []
    for x in rows:
        for nm, c in x["corners"].items():
            if c["pure_pct"] < 99.0 and not c["subject_may_cover"]:
                dirty_corner.append({"frame": x["frame"], "t": x["t"], "corner": nm,
                                     "pure_pct": c["pure_pct"]})
                break
    if dirty_corner:
        fails.append("干净角落不干净 %d 帧" % len(dirty_corner))

    report = {
        "video": os.path.abspath(args.video),
        "raw": os.path.abspath(args.raw) if args.raw else None,
        "mask_dir": os.path.abspath(args.mask_dir) if args.mask_dir else None,
        "spec": {
            "width": w, "height": h, "fps": round(fps, 3),
            "duration_s": round(dur, 3),
            "codec": v.get("codec_name"), "pix_fmt": v.get("pix_fmt"),
            "nb_frames": v.get("nb_frames"),
            "audio_streams": len([s for s in info["streams"] if s.get("codec_type") == "audio"]),
        },
        "frames_checked": len(rows),
        "limits": {"ground_span_pct": GROUND_SPAN_LIMIT,
                   "subject_erased_ratio": SUBJECT_ERASED_LIMIT,
                   "raw_erased_ratio": RAW_ERASED_LIMIT,
                   "open_field_not_pure_pct": OPEN_FIELD_LIMIT,
                   "fx_hole_px": FX_HOLE_LIMIT},
        "worst_bottom_span_pct": max((x["bottom_span_pct"] for x in rows), default=None),
        "frames_with_ground_line": len(ground_hits),
        "frames_with_subject_erased": len(erased_hits),
        "frames_with_raw_erased": len(raw_hits),
        "frames_with_open_field_not_pure": len(open_hits),
        "frames_with_fx_hole": len(fx_hits),
        "frames_with_dirty_clean_corner": len(dirty_corner),
        "sample_ground_line_frames": ground_hits[:20],
        "sample_subject_erased_frames": erased_hits[:20],
        "sample_raw_erased_frames": raw_hits[:20],
        "sample_open_field_frames": open_hits[:20],
        "sample_fx_hole_frames": fx_hits[:20],
        "sample_dirty_corner_frames": dirty_corner[:20],
        "verdict": ("不通过: " + "; ".join(fails)) if fails else
                   ("统计通过（仍需抽帧叠底放大目视：头发、头饰、飘带、暗部缺口、过曝白影）"
                    if args.mask_dir else
                    "统计通过但缺遮罩，底边宽结构归属无法自动判定，必须抽帧放大目视"),
        "frames": rows,
    }

    if args.outdir:
        os.makedirs(args.outdir, exist_ok=True)
        n = max(1, args.sample)
        picks = sorted(set(int(i * (len(rows) - 1) / max(1, n - 1)) for i in range(n))) if len(rows) else []
        F = font(20)
        for i in picks:
            row = rows[i]
            raw = os.path.join(args.outdir, "f%03d_%05.2fs.png" % (row["frame"], row["t"]))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(row["t"]),
                            "-i", args.video, "-frames:v", "1", raw], capture_output=True)
            if not os.path.exists(raw):
                continue
            im = Image.open(raw).convert("RGB")
            # 叠底图必须真的有画面：
            #   有遮罩 -> 用遮罩把人物从绿幕里抠出来合成到底色上（抠像合成结果），
            #             主体四周的底色可见，才能看出白色残留、透明洞、暗部缺口；
            #   无遮罩 -> 直接叠原始帧（原始渲染帧），底色以留边形式露出，方便分辨面板。
            # 早先的版本只画了纯色面板、没叠帧内容，出来的"三底图"是空白底色，
            # 会被误当成已经看过画面——这类空图不能作为验收证据。
            subj = None
            mk = load_mask(args.mask_dir, row["frame"], mask_stride, mask_mode)
            if mk is not None and mk.shape == (h, w):
                subj = im.convert("RGBA")
                subj.putalpha(Image.fromarray(mk.astype(np.uint8)))
            box = None
            if args.crop:
                box = tuple(int(vv) for vv in args.crop.split(","))
            panels = []
            for nm in bg_names:
                p = im
                if box:
                    p = p.crop(box)
                if subj is not None:
                    s = subj.crop(box) if box else subj
                    base = Image.new("RGB", s.size, BGS[nm])
                    base.paste(s, (0, 0), s)
                    p = base
                else:
                    base = Image.new("RGB", (p.width + 16, p.height + 16), BGS[nm])
                    base.paste(p, (8, 8))
                    p = base
                panels.append((p, nm))
            tw = max(p.width for p, _ in panels)
            th = max(p.height for p, _ in panels)
            strip = Image.new("RGB", (tw * len(panels), th + 26), (110, 110, 110))
            d = ImageDraw.Draw(strip)
            tag = "遮罩合成" if subj is not None else "原始帧"
            for k, (p, nm) in enumerate(panels):
                strip.paste(p, (k * tw, 26))
                d.text((k * tw + 6, 4), "f%d %.2fs %s @%s" % (row["frame"], row["t"], tag, nm),
                       fill=(255, 255, 255), font=F)
            strip.save(os.path.join(args.outdir, "f%03d_三底.png" % row["frame"]))
        report["frames_dir"] = args.outdir

    text = json.dumps(report, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
