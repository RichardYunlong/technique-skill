#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""
逐帧人物遮罩（BiRefNet-general-lite）—— 为视频验收提供「谁是主体」的基准。

用法（Windows PowerShell）:
  python video_matte.py --video "成片.mp4" --outdir "遮罩目录" [--stride 1] [--model <onnx 路径>]

产出:
  <outdir>/m000.png ... 灰度遮罩（255=人物，0=背景），与视频帧一一对应

为什么需要:
  只看颜色无法区分「底边贯穿的宽结构」是人物裙摆还是背景地面线。
  有了逐帧遮罩才能判定：
    - 遮罩之外仍有大片非绿 = 地面线/投影残留
    - 遮罩之内变成纯绿 = 头发、头饰、飘带、暗部被抠掉

依赖: numpy, Pillow, onnxruntime；需要 PATH 里有 ffmpeg
默认模型: C:\Users\Administrator\.rembg\models\birefnet-general-lite\birefnet-general-lite.onnx
"""
import argparse, json, os, subprocess, sys
import numpy as np
from PIL import Image

try:
    import onnxruntime as ort
except Exception:
    print("ERROR: 需要 onnxruntime（pip install onnxruntime）", file=sys.stderr)
    sys.exit(2)

DEFAULT_MODEL = os.path.join(os.path.expanduser("~"), ".rembg", "models",
                             "birefnet-general-lite", "birefnet-general-lite.onnx")


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json",
                        "-show_streams", "-show_format", path],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffprobe 失败: " + r.stderr[-500:])
    return json.loads(r.stdout)


def make_session(path):
    so = ort.SessionOptions()
    so.log_severity_level = 3
    so.intra_op_num_threads = 8
    so.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])


def prep(img):
    h, w = img.shape[:2]
    s = 1024.0 / max(h, w)
    nh, nw = int(round(h * s)), int(round(w * s))
    r = np.array(Image.fromarray(img).resize((nw, nh), Image.LANCZOS)).astype(np.float32)
    canvas = np.full((1024, 1024, 3), 255.0, np.float32)
    y0, x0 = (1024 - nh) // 2, (1024 - nw) // 2
    canvas[y0:y0 + nh, x0:x0 + nw] = r
    x = (canvas / 255.0 - 0.5) / 0.5
    return x.transpose(2, 0, 1)[None].astype(np.float32), (y0, y0 + nh, x0, x0 + nw)


def alpha_of(sess, rgb_u8):
    x, (y0, y1, x0, x1) = prep(rgb_u8)
    y = sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0]
    if y.min() < 0 or y.max() > 1.0001:
        y = 1.0 / (1.0 + np.exp(-np.clip(y, -30, 30)))
    y = np.clip(y, 0.0, 1.0)
    crop = y[y0:y1, x0:x1]
    a = np.array(Image.fromarray((crop * 255).astype(np.uint8))
                 .resize((rgb_u8.shape[1], rgb_u8.shape[0]), Image.BICUBIC)).astype(np.float32) / 255.0
    return np.clip(a, 0.0, 1.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--stride", type=int, default=1, help="每 N 帧算一次遮罩（默认每帧）")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    if not os.path.exists(args.model):
        print("ERROR: 找不到模型 %s；请用 --model 指定 birefnet-general-lite.onnx 的实际路径" % args.model,
              file=sys.stderr)
        return 2

    info = probe(args.video)
    v = [s for s in info["streams"] if s.get("codec_type") == "video"][0]
    W, H = int(v["width"]), int(v["height"])
    os.makedirs(args.outdir, exist_ok=True)

    sess = make_session(args.model)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", args.video, "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    fb = W * H * 3
    i = 0
    made = 0
    while True:
        buf = dec.stdout.read(fb)
        if len(buf) < fb:
            break
        if i % max(1, args.stride) == 0:
            rgb = np.frombuffer(buf, dtype=np.uint8).reshape(H, W, 3)
            a = alpha_of(sess, rgb)
            Image.fromarray((a * 255).astype(np.uint8)).save(
                os.path.join(args.outdir, "m%03d.png" % i))
            made += 1
            if made % 20 == 0:
                print("masked %d frames" % made, flush=True)
        i += 1
    dec.wait()

    report = {"video": os.path.abspath(args.video), "outdir": os.path.abspath(args.outdir),
              "total_frames": i, "masks_written": made, "stride": args.stride,
              "mask_naming": "index", "model": args.model}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    print(text)
    # 同目录留一份 masks.json：video_audit.py 靠它确认遮罩按【真实帧号】命名。
    # 少了它，--mask-stride>1 时会按连续编号去找，把遮罩错配到别的帧上且不报错。
    with open(os.path.join(args.outdir, "masks.json"), "w", encoding="utf-8") as f:
        f.write(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
