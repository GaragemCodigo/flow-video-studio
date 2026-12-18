"""Monta o vídeo final: normaliza, concatena e aplica legendas de placa/versículo.

Uso:
    python3 montar.py <clipes_dir> <saida.mp4> [legendas.json]

legendas.json (opcional): {"0": "CENA 1", "5": "REFERÊNCIA", ...}
   a chave é o índice do clipe (0-based) na ordem final.
"""
import glob
import json
import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1280


def _load_dotenv():
    for base in [os.getcwd(), os.path.dirname(os.getcwd())]:
        env_path = os.path.join(base, ".env")
        if os.path.isfile(env_path):
            with open(env_path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k:
                        os.environ.setdefault(k, v)
            break


def load_font(size):
    candidates = [
        os.environ.get("FONT_PATH"),
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def run(cmd):
    subprocess.run(cmd, check=True)


def render_png(idx, text, path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    size = 44 if len(text) < 26 else 36
    f = load_font(size)
    bb = d.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x, y = (W - tw) // 2, H - 240
    pad = 16
    d.rounded_rectangle(
        [x - pad, y - pad, x + tw + pad, y + th + pad * 2],
        radius=14,
        fill=(0, 0, 0, 180),
    )
    d.text(
        (x, y),
        text,
        font=f,
        fill=(255, 255, 255, 255),
        stroke_width=2,
        stroke_fill=(0, 0, 0, 255),
    )
    img.save(path)


def main():
    _load_dotenv()

    if len(sys.argv) < 3:
        sys.exit("Uso: python3 montar.py <clipes_dir> <saida.mp4> [legendas.json]")

    clipes_dir = os.path.abspath(sys.argv[1])
    out_path = os.path.abspath(sys.argv[2])
    legendas_file = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else None

    textos = {}
    if legendas_file:
        with open(legendas_file, encoding="utf-8") as f:
            textos = {int(k): v for k, v in json.load(f).items() if str(k).isdigit()}

    clips = sorted(glob.glob(os.path.join(clipes_dir, "scene_*.mp4")))
    print("clipes:", len(clips), [os.path.basename(c) for c in clips])
    if not clips:
        sys.exit("nenhum clipe encontrado")

    txt_dir = os.path.join(clipes_dir, "_txt")
    os.makedirs(txt_dir, exist_ok=True)
    for idx, txt in textos.items():
        if txt and idx < len(clips):
            render_png(idx, txt, os.path.join(txt_dir, "t_%02d.png" % idx))

    # normaliza: mesmo formato em todos, evita descontinuidade no concat
    norm = []
    for i, c in enumerate(clips):
        dst = os.path.join(clipes_dir, "_norm_%02d.mp4" % i)
        run([
            "ffmpeg", "-y", "-v", "error", "-i", c,
            "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,"
                   "pad=720:1280:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24",
            "-c:v", "libx264", "-crf", "18", "-preset", "fast",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", dst,
        ])
        norm.append(dst)

    lst = os.path.join(clipes_dir, "_list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for c in norm:
            f.write("file '%s'\n" % c)
    concat_tmp = os.path.join(clipes_dir, "_concat.mp4")
    run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
        "-c", "copy", concat_tmp,
    ])

    # duracoes reais (para alinhar as legendas)
    durs = []
    for c in norm:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", c],
            capture_output=True, text=True,
        ).stdout.strip()
        durs.append(float(r))
    starts, acc = [], 0.0
    for d in durs:
        starts.append(acc)
        acc += d
    total = acc
    print("duracoes:", [round(d, 2) for d in durs])
    print("total: %.2fs (%.2f min)" % (total, total / 60))

    parts, cur, n = [], "0:v", 1
    inputs = ["-i", concat_tmp]
    for idx in sorted(textos):
        if not textos[idx] or idx >= len(clips):
            continue
        p = os.path.join(txt_dir, "t_%02d.png" % idx)
        if not os.path.exists(p):
            continue
        inputs += ["-i", p]
        s0, s1 = starts[idx], starts[idx] + durs[idx]
        parts.append("[%s][%d:v]overlay=0:0:enable='between(t\\,%.3f\\,%.3f)'[v%d]" % (cur, n, s0, s1, n))
        cur = "v%d" % n
        n += 1

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    if parts:
        cmd = ["ffmpeg", "-y", "-v", "error"] + inputs + [
            "-filter_complex", ";".join(parts), "-map", "[%s]" % cur, "-map", "0:a",
            "-c:v", "libx264", "-crf", "19", "-preset", "medium",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_path,
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", concat_tmp,
            "-c", "copy", "-movflags", "+faststart", out_path,
        ]
    run(cmd)

    info = subprocess.run(
        ["ffprobe", "-v", "error",
         "-show_entries", "format=duration,size",
         "-show_entries", "stream=codec_type,width,height",
         "-of", "json", out_path],
        capture_output=True, text=True,
    ).stdout
    print(info)
    print("OK ->", out_path)


if __name__ == "__main__":
    main()
