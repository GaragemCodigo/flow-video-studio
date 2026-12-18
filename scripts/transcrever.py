"""Transcreve N arquivos de video (faster-whisper local, PT-BR) e imprime por arquivo.

Uso:
    python3 scripts/transcrever.py <arquivo.mp4> [arquivo2.mp4 ...]
    python3 scripts/transcrever.py episodios/<NN-slug>/assets/clipes-cena/*.mp4
"""
import json
import logging
import os
import subprocess
import sys
import tempfile
import warnings

warnings.filterwarnings("ignore")
logging.getLogger().setLevel(logging.ERROR)


def transcribe(path, model):
    """Extrai audio WAV 16kHz mono com ffmpeg e transcreve em portugues."""
    fd, wav = tempfile.mkstemp(prefix="_tr_", suffix=".wav")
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
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    from faster_whisper import WhisperModel

    model = WhisperModel("base", device="cpu", compute_type="int8")
    out = []
    for p in sys.argv[1:]:
        try:
            t = transcribe(p, model)
        except Exception as e:
            t = "ERRO " + str(e)
        print("%s :: %s" % (os.path.basename(p), t))
        out.append({"file": p, "texto": t})
    out_path = os.path.join(tempfile.gettempdir(), "transcrever_out.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
