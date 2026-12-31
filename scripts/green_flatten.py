#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
本地绿幕转制：把模型原始渲染（常带地面、烟雾、暗场）压平成纯绿幕。

用法（Windows PowerShell）:
  python green_flatten.py --src "原始渲染.mp4" --dst "纯绿成片.mp4"

为什么需要这一步:
  MiniMax-H3 的提交接口没有绿幕/背景/透明通道参数，模型原始渲染通常带地面、烟雾和暗场黑底，
  不是纯绿幕。历史三次实战都是靠本地转制才拿到合格绿幕 —— 这一步是质量关键，不是可选项。

可调参数（历史实战值已作为默认）:
  --band-rows 52    底边强制归背景的行数
  --band-val 150    底边在此亮度以下视为暗场带
  --hole-max 400    小于此面积的封闭孔洞回填为前景（角色/特效内部的绿色麻点）
  --drop-size 900   小于此面积的绿色碎块剔除
  --sig-score 3.0   绿幕判定场的高斯模糊半径
  --sig-edge 1.2    边缘 alpha 的高斯模糊半径
  --fade-rows 46    底部淡出行数（末 6 行全透，避免横贯全宽的水平直线切断画面）
  --fade-full 6     底部完全透明的行数

注意：编码用 -t <源时长> + -fps_mode cfr，不要用 -shortest（实测 -shortest 会丢最后一帧）。
脚本结束时会打印 frames_processed / frames_in_output / frame_count_ok，帧数不一致要先查清。

依赖: numpy, scipy; 需要 PATH 里有 ffmpeg / ffprobe
"""
import argparse, json, os, subprocess, sys
import numpy as np

try:
    from scipy import ndimage
except Exception:
    print("ERROR: 需要 scipy（pip install scipy）", file=sys.stderr)
    sys.exit(2)

GREEN = np.float32([0, 255, 0])


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json",
                        "-show_streams", "-show_format", path],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffprobe 失败: " + r.stderr[-500:])
    return json.loads(r.stdout)


def rgb_to_hsv(a):
    rr = a[..., 0].astype(np.float32)
    gg = a[..., 1].astype(np.float32)
    bb = a[..., 2].astype(np.float32)
    mx = np.maximum(np.maximum(rr, gg), bb)
    mn = np.minimum(np.minimum(rr, gg), bb)
    d = mx - mn
    sat = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0.0)
    hue = np.zeros_like(mx)
    m = d > 1e-6
    i = (mx == rr) & m
    hue[i] = 60 * (((gg - bb)[i] / d[i]) % 6)
    i = (mx == gg) & m
    hue[i] = 60 * (((bb - rr)[i] / d[i]) + 2)
    i = (mx == bb) & m
    hue[i] = 60 * (((rr - gg)[i] / d[i]) + 4)
    return hue, sat, mx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--fps", type=float, default=None, help="默认沿用源视频帧率")
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--band-rows", type=int, default=52)
    ap.add_argument("--band-val", type=int, default=150)
    ap.add_argument("--hole-max", type=int, default=400)
    ap.add_argument("--drop-size", type=int, default=900)
    ap.add_argument("--sig-score", type=float, default=3.0)
    ap.add_argument("--sig-edge", type=float, default=1.2)
    ap.add_argument("--fade-rows", type=int, default=46,
                    help="底部淡出行数；0=不淡出（默认 46，末 6 行全透，避免横贯全宽的水平直线）")
    ap.add_argument("--fade-full", type=int, default=6,
                    help="底部完全透明的行数")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    info = probe(args.src)
    v = [s for s in info["streams"] if s.get("codec_type") == "video"][0]
    W = args.width or int(v["width"])
    H = args.height or int(v["height"])
    if args.fps:
        fps = args.fps
    else:
        num, den = (v.get("r_frame_rate") or "24/1").split("/")
        fps = float(num) / float(den) if float(den) else 24.0

    dur = float(v.get("duration") or info["format"].get("duration") or 0)
    # 注意：不要用 -shortest —— 实测它会丢掉最后一帧（24 帧进、23 帧出）。
    # 用 -t <源时长> + -fps_mode cfr 代替，帧数与源完全一致。
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-",
                            "-i", args.src, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264",
                            "-crf", "14", "-pix_fmt", "yuv420p", "-preset", "slow",
                            "-color_range", "tv", "-colorspace", "bt709",
                            "-color_primaries", "bt709", "-color_trc", "bt709",
                            "-c:a", "aac", "-b:a", "192k",
                            "-fps_mode", "cfr", "-t", str(dur), args.dst],
                           stdin=subprocess.PIPE)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", args.src, "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)

    fb = W * H * 3
    n = 0
    band = np.zeros((H, W), dtype=bool)
    band[H - args.band_rows:, :] = True
    per_frame = []

    while True:
        buf = dec.stdout.read(fb)
        if len(buf) < fb:
            break
        a8 = np.frombuffer(buf, dtype=np.uint8).reshape(H, W, 3)
        hue, sat, val = rgb_to_hsv(a8)

        dh = np.maximum(0.0, np.maximum(48.0 - hue, hue - 168.0))
        Hh = np.clip((12.0 - dh) / 12.0, 0.0, 1.0)
        Ss = np.clip((sat - 0.20) / 0.14, 0.0, 1.0)
        Vv = np.clip((val - 12.0) / 14.0, 0.0, 1.0)
        score = Hh * Ss * Vv
        score[band & (val < args.band_val)] = 1.0
        score = ndimage.gaussian_filter(score, args.sig_score)
        F = score < 0.5

        # 回填角色/特效内部的小封闭绿孔（绿麻点）
        bg = ~F
        seed = np.zeros_like(bg)
        seed[0, :] = bg[0, :]
        seed[-1, :] = bg[-1, :]
        seed[:, 0] |= bg[:, 0]
        seed[:, -1] |= bg[:, -1]
        outside = ndimage.binary_propagation(seed, mask=bg)
        holes = bg & ~outside
        if holes.any():
            lab, cnt = ndimage.label(holes)
            if cnt:
                sizes = ndimage.sum(holes, lab, range(1, cnt + 1))
                small = np.zeros(cnt + 1, dtype=bool)
                small[1:] = sizes <= args.hole_max
                F = F | small[lab]

        # 剔除孤立绿色碎块（保留真正的特效碎片，如红色火星）
        lab, cnt = ndimage.label(F)
        if cnt:
            sizes = ndimage.sum(F, lab, range(1, cnt + 1))
            ms = ndimage.mean(sat, lab, range(1, cnt + 1))
            mh = ndimage.mean(hue, lab, range(1, cnt + 1))
            drop = np.zeros(cnt + 1, dtype=bool)
            for k in range(cnt):
                drop[k + 1] = (sizes[k] <= args.drop_size) and (ms[k] >= 0.28) and (45.0 <= mh[k] <= 175.0)
            if drop.any():
                F = F & ~drop[lab]
        F = ndimage.binary_fill_holes(F)

        alpha = np.clip(ndimage.gaussian_filter(F.astype(np.float32), args.sig_edge), 0.0, 1.0)
        if args.fade_rows > 0:
            ys = np.arange(H, dtype=np.float32)
            fade = np.clip((H - 1.0 - ys - args.fade_full) / max(1.0, args.fade_rows), 0.0, 1.0)
            alpha = alpha * fade[:, None]

        # 边缘延伸：半透明过渡带取最近前景像素颜色，避免暗绿镶边
        dist, idx = ndimage.distance_transform_edt(~F, return_indices=True)
        near = a8[idx[0], idx[1]].astype(np.float32)
        rgb = a8.astype(np.float32)
        gmax = np.maximum(rgb[..., 0], rgb[..., 2])
        edge = (alpha > 0.03) & (alpha < 0.97)
        desp = rgb.copy()
        desp[..., 1] = np.where(edge & (rgb[..., 1] > gmax), np.minimum(rgb[..., 1], gmax), rgb[..., 1])
        col = np.where(edge[..., None], near, desp)
        out = col * alpha[..., None] + GREEN * (1.0 - alpha)[..., None]
        enc.stdin.write(np.clip(out, 0, 255).astype(np.uint8).tobytes())

        pure = (a8[..., 0] <= 10) & (a8[..., 1] >= 244) & (a8[..., 2] <= 10)
        per_frame.append({
            "frame": n,
            "fg_pct": round(float(F.mean() * 100), 3),
            "bottom10_pure_pct": round(float(pure[-10:, :].mean() * 100), 2),
        })
        n += 1

    enc.stdin.close()
    enc.wait()
    dec.wait()

    out_frames = None
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                            "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", args.dst],
                           capture_output=True, text=True)
        out_frames = int(r.stdout.strip().split(",")[0])
    except Exception:
        pass
    report = {
        "src": os.path.abspath(args.src),
        "dst": os.path.abspath(args.dst),
        "frames_processed": n,
        "frames_in_output": out_frames,
        "frame_count_ok": (out_frames == n) if out_frames is not None else None,
        "width": W, "height": H, "fps": fps, "duration_s": round(dur, 3),
        "size_bytes": os.path.getsize(args.dst) if os.path.exists(args.dst) else None,
    }
    text = json.dumps(report, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
