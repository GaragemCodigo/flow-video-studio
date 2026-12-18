#!/usr/bin/env python3
"""Gera projeto HyperFrames 1080x1920 com legendas estilo karaoke palavra por palavra.

Le os clipes scene_*.mp4 de <episodio_dir>/assets/clipes-cena/, normaliza cada
cena para 1080x1920 a 30fps com audio AAC 48kHz, extrai timestamps por palavra
com faster-whisper (pt-BR), agrupa em blocos de 3 a 4 palavras e gera index.html
com timeline GSAP baseada exclusivamente em tweens tl.to (compativel com seek).
"""

from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_ACCENT_COLOR = "#C89B3C"
DEFAULT_WHISPER_MODEL = "small"


def load_accent_color(episodio_dir: Path, cli_color: str | None) -> str:
    """Resolve ACCENT_COLOR a partir da CLI, .env ou valor padrao."""
    if cli_color:
        return cli_color.strip()

    for env_candidate in (episodio_dir / ".env", HERE.parent / ".env"):
        if env_candidate.is_file():
            for raw_line in env_candidate.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                if key.strip() == "ACCENT_COLOR" and val.strip():
                    return val.strip().strip('"').strip("'")

    return os.environ.get("ACCENT_COLOR", DEFAULT_ACCENT_COLOR).strip()


def run_cmd(cmd: list[str]) -> str:
    """Executa comando externo e retorna stdout, levantando erro claro em falha."""
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Falha ao executar {' '.join(cmd)} (codigo {proc.returncode}):\n{proc.stderr.strip()}"
        )
    return proc.stdout.strip()


def probe_duration(media_path: Path) -> float:
    """Retorna duracao exata do arquivo de midia em segundos via ffprobe."""
    out = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(media_path),
        ]
    )
    return float(out)


def has_audio_stream(media_path: Path) -> bool:
    """Verifica se o clipe possui trilha de audio."""
    out = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(media_path),
        ]
    )
    return bool(out.strip())


def normalize_scene(src_path: Path, dst_path: Path) -> float:
    """Normaliza clipe para 1080x1920, 30fps, H.264 yuv420p e audio AAC 48kHz."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,setsar=1,fps=30,format=yuv420p"
    )

    if has_audio_stream(src_path):
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(src_path),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(dst_path),
        ]
    else:
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(src_path),
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(dst_path),
        ]

    run_cmd(cmd)
    return probe_duration(dst_path)


def extract_words_from_scenes(
    scenes: list[dict[str, Any]],
    model_name: str,
) -> list[dict[str, Any]]:
    """Transcreve cada cena normalizada com word_timestamps=True em portugues."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper nao esta instalado. Execute: pip install faster-whisper"
        ) from exc

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    all_words: list[dict[str, Any]] = []
    word_idx = 0

    for scene in scenes:
        clip_path: Path = scene["path"]
        scene_start: float = scene["start"]
        scene_dur: float = scene["duration"]
        scene_end = scene_start + scene_dur

        segments, _ = model.transcribe(
            str(clip_path),
            language="pt",
            word_timestamps=True,
            vad_filter=True,
        )

        for segment in segments:
            seg_words = getattr(segment, "words", None) or []
            for w in seg_words:
                text = (w.word or "").strip()
                if not text:
                    continue
                abs_start = round(max(scene_start, float(w.start) + scene_start), 3)
                abs_end = round(min(scene_end, float(w.end) + scene_start), 3)
                if abs_end <= abs_start:
                    abs_end = round(min(scene_end, abs_start + 0.08), 3)
                if abs_end <= abs_start:
                    continue

                all_words.append(
                    {
                        "id": word_idx,
                        "text": text,
                        "start": abs_start,
                        "end": abs_end,
                    }
                )
                word_idx += 1

    return all_words


def group_words(
    words: list[dict[str, Any]],
    min_words: int = 3,
    max_words: int = 4,
) -> list[list[dict[str, Any]]]:
    """Agrupa palavras consecutivas em linhas de 3 a 4 palavras."""
    if not words:
        return []

    lines: list[list[dict[str, Any]]] = []
    n = len(words)
    i = 0

    while i < n:
        remaining = n - i
        if remaining <= max_words:
            lines.append(words[i:])
            break

        # Evita deixar apenas 1 palavra orfa na ultima linha (ex: 5 -> 3 + 2).
        if remaining == max_words + 1:
            take = min_words
        else:
            take = max_words
            # Quebra cedo na pontuacao final se ja atingiu o minimo da linha.
            for k in range(min_words, max_words):
                token = words[i + k - 1]["text"]
                if token.endswith((".", "!", "?", ";", ":")):
                    take = k
                    break

        lines.append(words[i : i + take])
        i += take

    return lines


def build_scenes_html(scenes: list[dict[str, Any]]) -> str:
    """Monta blocos <section class='clip'> com <video> para cada cena."""
    blocks: list[str] = []
    for idx, scene in enumerate(scenes):
        rel_src = f"assets/{scene['path'].name}"
        start_s = f"{scene['start']:.3f}"
        dur_s = f"{scene['duration']:.3f}"
        blocks.append(
            f'      <section\n'
            f'        id="scene_{idx:02d}"\n'
            f'        class="clip"\n'
            f'        data-start="{start_s}"\n'
            f'        data-duration="{dur_s}"\n'
            f'        data-track-index="0"\n'
            f'      >\n'
            f'        <video\n'
            f'          class="scene-video"\n'
            f'          src="{html.escape(rel_src)}"\n'
            f'          data-start="{start_s}"\n'
            f'          data-duration="{dur_s}"\n'
            f'          playsinline\n'
            f'          preload="auto"\n'
            f'        ></video>\n'
            f'      </section>'
        )
    return "\n".join(blocks)


def build_karaoke_html_and_tweens(
    lines: list[list[dict[str, Any]]],
    total_duration: float,
) -> tuple[str, str]:
    """Gera HTML das linhas .karaoke-line e tweens GSAP usando apenas tl.to."""
    if not lines:
        return "", ""

    line_html_parts: list[str] = []
    tween_parts: list[str] = []

    for line_idx, group in enumerate(lines):
        spans = "\n".join(
            f'          <span class="kw" id="w_{w["id"]}">{html.escape(w["text"])}</span>'
            for w in group
        )
        line_html_parts.append(
            f'        <div class="karaoke-line" id="line_{line_idx}">\n'
            f'{spans}\n'
            f'        </div>'
        )

        line_start = max(0.0, round(group[0]["start"] - 0.05, 3))
        raw_end = round(group[-1]["end"] + 0.15, 3)
        if line_idx + 1 < len(lines):
            next_start = max(0.0, round(lines[line_idx + 1][0]["start"] - 0.05, 3))
            line_end = min(raw_end, max(line_start + 0.12, round(next_start - 0.02, 3)))
        else:
            line_end = min(total_duration, raw_end)

        tween_parts.append(
            f'      tl.to("#line_{line_idx}", {{ opacity: 1, duration: 0.08 }}, {line_start:.3f});'
        )

        for w in group:
            w_start = max(0.0, round(w["start"], 3))
            w_end = min(total_duration, round(w["end"], 3))
            if w_end <= w_start:
                w_end = min(total_duration, round(w_start + 0.08, 3))
            tween_parts.append(
                f'      tl.to("#w_{w["id"]}", '
                f'{{ color: ACCENT_COLOR, scale: 1.14, duration: 0.08, ease: "power2.out" }}, '
                f'{w_start:.3f});'
            )
            tween_parts.append(
                f'      tl.to("#w_{w["id"]}", '
                f'{{ color: "#FFFFFF", scale: 1.0, duration: 0.08, ease: "power2.out" }}, '
                f'{w_end:.3f});'
            )

        tween_parts.append(
            f'      tl.to("#line_{line_idx}", {{ opacity: 0, duration: 0.08 }}, {line_end:.3f});'
        )

    return "\n".join(line_html_parts), "\n".join(tween_parts)


def replace_marked_block(
    content: str,
    begin_marker: str,
    end_marker: str,
    replacement: str,
) -> str:
    """Substitui o conteudo delimitado pelos marcadores begin/end no template."""
    pattern = re.compile(
        re.escape(begin_marker) + r".*?" + re.escape(end_marker),
        flags=re.DOTALL,
    )
    if not pattern.search(content):
        raise ValueError(f"Marcadores {begin_marker} / {end_marker} nao encontrados no template.")
    return pattern.sub(lambda _: replacement, content, count=1)


def render_index_html(
    template_path: Path,
    out_html_path: Path,
    scenes: list[dict[str, Any]],
    lines: list[list[dict[str, Any]]],
    total_duration: float,
    accent_color: str,
    ref_text: str,
    cta_text: str,
) -> None:
    """Preenche src/template.html e grava index.html pronto para renderizacao."""
    tpl = template_path.read_text(encoding="utf-8")

    scenes_html = build_scenes_html(scenes)
    karaoke_html, tweens_js = build_karaoke_html_and_tweens(lines, total_duration)

    tpl = replace_marked_block(tpl, "<!-- BEGIN_SCENES -->", "<!-- END_SCENES -->", scenes_html)
    tpl = replace_marked_block(
        tpl,
        "<!-- BEGIN_KARAOKE_LINES -->",
        "<!-- END_KARAOKE_LINES -->",
        karaoke_html,
    )
    tpl = replace_marked_block(
        tpl,
        "// BEGIN_TIMELINE_TWEENS",
        "// END_TIMELINE_TWEENS",
        tweens_js,
    )

    replacements = {
        "__TOTAL__": f"{total_duration:.3f}",
        "__ACCENT_COLOR__": html.escape(accent_color),
        "__REF_VISIBLE__": "true" if ref_text else "false",
        "__REF_TEXT__": html.escape(ref_text),
        "__CTA_VISIBLE__": "true" if cta_text else "false",
        "__CTA_TEXT__": html.escape(cta_text),
    }
    for placeholder, value in replacements.items():
        tpl = tpl.replace(placeholder, value)

    out_html_path.write_text(tpl, encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Define e faz parse dos argumentos de linha de comando."""
    parser = argparse.ArgumentParser(
        description="Gera composicao HyperFrames 1080x1920 com legendas estilo karaoke."
    )
    parser.add_argument(
        "episodio_dir",
        help="Diretorio do episodio contendo assets/clipes-cena/scene_*.mp4",
    )
    parser.add_argument(
        "--accent-color",
        default=None,
        help="Cor hex de destaque para a palavra ativa (padrao: ACCENT_COLOR ou #C89B3C)",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Diretorio destino para index.html e assets normalizados (padrao: <episodio_dir>/output/karaoke)",
    )
    parser.add_argument(
        "--whisper-model",
        default=os.environ.get("WHISPER_MODEL", DEFAULT_WHISPER_MODEL),
        help="Modelo do faster-whisper (padrao: small)",
    )
    parser.add_argument(
        "--ref-text",
        default="",
        help="Texto opcional do badge superior de referencia",
    )
    parser.add_argument(
        "--cta-text",
        default="",
        help="Texto opcional do badge inferior de CTA",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada principal da CLI."""
    args = parse_args(argv)

    episodio_dir = Path(args.episodio_dir).expanduser().resolve()
    clipes_dir = episodio_dir / "assets" / "clipes-cena"
    if not clipes_dir.is_dir():
        print(f"Erro: pasta de clipes nao encontrada: {clipes_dir}", file=sys.stderr)
        return 1

    raw_scenes = sorted(clipes_dir.glob("scene_*.mp4"))
    if not raw_scenes:
        print(f"Erro: nenhum arquivo scene_*.mp4 encontrado em {clipes_dir}", file=sys.stderr)
        return 1

    out_dir = (
        Path(args.out_dir).expanduser().resolve()
        if args.out_dir
        else episodio_dir / "output" / "karaoke"
    )
    norm_assets_dir = out_dir / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    norm_assets_dir.mkdir(parents=True, exist_ok=True)

    template_path = HERE / "src" / "template.html"
    if not template_path.is_file():
        print(f"Erro: template nao encontrado em {template_path}", file=sys.stderr)
        return 1

    accent_color = load_accent_color(episodio_dir, args.accent_color)

    scenes: list[dict[str, Any]] = []
    cursor = 0.0
    print(f"Normalizando {len(raw_scenes)} cena(s) para 1080x1920 30fps AAC 48kHz...")
    for src_clip in raw_scenes:
        dst_clip = norm_assets_dir / src_clip.name
        dur = normalize_scene(src_clip, dst_clip)
        scenes.append(
            {
                "path": dst_clip,
                "start": round(cursor, 3),
                "duration": round(dur, 3),
            }
        )
        cursor += dur

    total_duration = round(cursor, 3)
    print(f"Transcrevendo audio em portugues com faster-whisper ({args.whisper_model})...")
    words = extract_words_from_scenes(scenes, args.whisper_model)
    lines = group_words(words, min_words=3, max_words=4)
    print(f"Palavras detectadas: {len(words)} | Blocos karaoke: {len(lines)}")

    index_path = out_dir / "index.html"
    render_index_html(
        template_path=template_path,
        out_html_path=index_path,
        scenes=scenes,
        lines=lines,
        total_duration=total_duration,
        accent_color=accent_color,
        ref_text=args.ref_text.strip(),
        cta_text=args.cta_text.strip(),
    )

    pkg_src = HERE / "package.json"
    pkg_dst = out_dir / "package.json"
    if pkg_src.is_file() and not pkg_dst.exists():
        shutil.copy2(pkg_src, pkg_dst)

    print(f"Composicao gerada em: {index_path}")
    print(
        f"Para renderizar:\n"
        f"  cd {out_dir}\n"
        f"  npx --yes hyperframes@0.8.147 render -q high -f 30 -o video-final-karaoke.mp4"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
