"""Ordena clipes por transcricao do audio (a grade do Flow nao e confiavel).

Uso:
    python3 scripts/ordenar_por_fala.py <clipes_dir> <assinaturas.json>

assinaturas.json: {"0": "voce ja parou para pensar", "1": "nessa segunda cena", ...}
   chave = indice da cena no roteiro; valor = assinatura do inicio da fala.
Saida: <clipes_dir>/ordem.json e copias ordenadas em <clipes_dir>/_ordenado/scene_NN.mp4.
"""
import glob
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import warnings

warnings.filterwarnings("ignore")
logging.getLogger().setLevel(logging.ERROR)


def norm(s):
    """Normaliza texto para comparacao (minusculas, sem acentos, alfanumerico)."""
    s = s.lower()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def transcribe(path, model):
    """Extrai audio WAV 16kHz mono e transcreve via faster-whisper."""
    fd, wav = tempfile.mkstemp(prefix="_ord_", suffix=".wav")
    os.close(fd)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", wav],
            check=True,
        )
        segs, _ = model.transcribe(wav, language="pt", beam_size=5, vad_filter=False)
        return " ".join(s.text.strip() for s in segs)
    finally:
        if os.path.exists(wav):
            os.remove(wav)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    clipes_dir = sys.argv[1]
    assin_file = sys.argv[2]
    with open(assin_file, encoding="utf-8") as f:
        assin = {int(k): v for k, v in json.load(f).items()}

    from faster_whisper import WhisperModel

    model = WhisperModel("base", device="cpu", compute_type="int8")

    clips = sorted(glob.glob(os.path.join(clipes_dir, "raw_*.mp4")))
    if not clips:
        clips = sorted(glob.glob(os.path.join(clipes_dir, "scene_*.mp4")))
    result = []
    for c in clips:
        try:
            txt = transcribe(c, model)
        except Exception as e:
            txt = "ERRO " + str(e)
        n = norm(txt)
        found, best = None, 0.0
        for idx, sig in assin.items():
            ns = norm(sig)
            probe = ns[:22]
            if probe and probe in n:
                found = idx
                best = 1.0
                break
            # Fallback por interseccao de tokens.
            te = set(ns.split())
            ta = set(n.split())
            if te:
                r = len(te & ta) / len(te)
                if r > best:
                    best, found = r, idx
        result.append({
            "file": os.path.basename(c),
            "cena": found,
            "score": round(best, 3),
            "texto": txt[:110],
        })
        print(result[-1])

    # Ordena e copia para _ordenado/scene_NN.mp4.
    outdir = os.path.join(clipes_dir, "_ordenado")
    os.makedirs(outdir, exist_ok=True)
    for f in glob.glob(os.path.join(outdir, "scene_*.mp4")):
        os.remove(f)
    usados = set()
    for r in sorted(result, key=lambda x: (x["cena"] is None, x["cena"])):
        if r["cena"] is None or r["cena"] in usados:
            continue
        usados.add(r["cena"])
        src = os.path.join(clipes_dir, r["file"])
        dst = os.path.join(outdir, "scene_%02d.mp4" % r["cena"])
        shutil.copyfile(src, dst)

    with open(os.path.join(clipes_dir, "ordem.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("\ncenas mapeadas:", sorted(usados))
    print("faltando:", sorted(set(assin) - usados))
    print("saida:", outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
