"""Revisa um clipe gerado: transcreve fala (faster-whisper) e extrai 3 frames PNG para revisao visual do agente.

Uso:
    python3 scripts/revisar_clipe.py <clipe.mp4> [--whisper-model base|medium] [--out revisao.json]

Extrai 3 frames PNG (25%, 50%, 75% da duracao) em:
    <pasta_do_clipe>/_frames/<nome_clipe>/f00.png..f02.png

Retorna JSON estruturado com transcricao palavra por palavra (word_timestamps=True)
e checklist_visual_agente para o agente do aluno (Claude Code, Codex ou Antigravity)
abrir os 3 PNGs e validar avatar, roupas e enquadramento contra o CLAUDE.md.
"""
import argparse
import json
import logging
import os
import subprocess
import sys
import tempfile
import warnings

warnings.filterwarnings("ignore")
logging.getLogger().setLevel(logging.ERROR)


def ffprobe_dur(path):
    """Retorna a duracao do clipe em segundos via ffprobe."""
    r = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(r.stdout.strip())


def extract_frames(clipe_path, duracao):
    """Extrai 3 frames PNG (25%, 50%, 75% da duracao) via ffmpeg."""
    clipe_abs = os.path.abspath(clipe_path)
    pasta_clipe = os.path.dirname(clipe_abs)
    nome_clipe = os.path.splitext(os.path.basename(clipe_abs))[0]
    frames_dir = os.path.join(pasta_clipe, "_frames", nome_clipe)
    os.makedirs(frames_dir, exist_ok=True)

    frame_paths = []
    for idx, frac in enumerate((0.25, 0.50, 0.75)):
        ts = max(0.0, duracao * frac)
        out_png = os.path.join(frames_dir, f"f{idx:02d}.png")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{ts:.3f}",
                "-i",
                clipe_abs,
                "-frames:v",
                "1",
                out_png,
            ],
            check=True,
        )
        frame_paths.append(os.path.abspath(out_png))
    return frame_paths


def transcribe_clip(clipe_path, whisper_model):
    """Extrai audio WAV 16kHz mono e transcreve em PT-BR com word_timestamps=True."""
    from faster_whisper import WhisperModel

    fd, wav_path = tempfile.mkstemp(prefix="_rev_", suffix=".wav")
    os.close(fd)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                clipe_path,
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                wav_path,
            ],
            check=True,
        )
        model = WhisperModel(whisper_model, device="cpu", compute_type="int8")
        segs, _ = model.transcribe(
            wav_path,
            language="pt",
            beam_size=5,
            vad_filter=False,
            word_timestamps=True,
        )
        segs = list(segs)
        fala = " ".join(s.text.strip() for s in segs if s.text.strip()).strip()
        palavras = []
        for seg in segs:
            for w in seg.words or []:
                word_txt = (w.word or "").strip()
                if word_txt:
                    palavras.append(
                        {
                            "word": word_txt,
                            "start": round(float(w.start), 2),
                            "end": round(float(w.end), 2),
                        }
                    )
        return fala, palavras
    finally:
        if os.path.exists(wav_path):
            os.remove(wav_path)


def build_checklist(frame_paths):
    """Monta instrucao visual para o agente do aluno validar os 3 frames PNG."""
    return {
        "instrucao": (
            "Agente (Claude Code, Codex ou Antigravity): abra os 3 frames PNG listados em "
            "'frames' (capturados em 25%, 50% e 75% do clipe) e confirme visualmente todos "
            "os itens abaixo antes de aprovar o clipe."
        ),
        "frames": frame_paths,
        "verificacoes": [
            "1. Confirmar que o avatar corresponde exatamente a descricao definida no CLAUDE.md.",
            "2. Confirmar que nao ha logos, marcas ou estampas indesejadas na roupa.",
            "3. Confirmar que o enquadramento corresponde ao roteiro da cena.",
        ],
    }


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Revisa um clipe MP4 com faster-whisper (PT-BR) e extracao de 3 frames PNG."
    )
    parser.add_argument("clipe", help="Caminho para o arquivo de video (.mp4)")
    parser.add_argument(
        "--whisper-model",
        choices=("base", "medium"),
        default="base",
        help="Modelo do faster-whisper (padrao: base)",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Caminho opcional para salvar o JSON de revisao",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    clipe_abs = os.path.abspath(args.clipe)
    if not os.path.isfile(clipe_abs):
        print(json.dumps({"erro": f"Arquivo nao encontrado: {clipe_abs}"}), file=sys.stderr)
        return 1

    duracao = ffprobe_dur(clipe_abs)
    frame_paths = extract_frames(clipe_abs, duracao)
    fala, palavras = transcribe_clip(clipe_abs, args.whisper_model)
    palavras_count = len(palavras) if palavras else len(fala.split())
    ok_fala = bool(fala) and palavras_count >= 4

    res = {
        "arquivo": clipe_abs,
        "duracao": round(duracao, 2),
        "fala": fala,
        "palavras": palavras,
        "palavras_count": palavras_count,
        "ok_fala": ok_fala,
        "frames": frame_paths,
        "checklist_visual_agente": build_checklist(frame_paths),
    }

    payload = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out:
        out_abs = os.path.abspath(args.out)
        os.makedirs(os.path.dirname(out_abs), exist_ok=True)
        with open(out_abs, "w", encoding="utf-8") as f:
            f.write(payload + "\n")
    print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
