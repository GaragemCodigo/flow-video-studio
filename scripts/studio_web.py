#!/usr/bin/env python3
"""Flow Video Studio — Interface Web Local (zero dependencias extras).

Uso:
    python3 scripts/studio_web.py [--port 4173] [--no-open]
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

STUDIO_DIR = Path(__file__).resolve().parent.parent
UI_DIR = STUDIO_DIR / "studio-ui"
EPISODIOS_DIR = STUDIO_DIR / "episodios"
EXAMPLES_DIR = STUDIO_DIR / "examples"
ENV_PATH = STUDIO_DIR / ".env"

REF_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
mimetypes.add_type("image/webp", ".webp")

JOB_LOCK = threading.Lock()
JOB_STATE: dict = {
    "running": False,
    "name": "",
    "started_at": None,
    "finished_at": None,
    "rc": None,
    "logs": [],
}


def read_env() -> dict[str, str]:
    data: dict[str, str] = {
        "AUTHUSER": "0",
        "PROJECT_ID": "",
        "CUSTO_CENA": "24",
        "FLOW_DAEMON_NAME": "agente-flow",
        "ACCENT_COLOR": "#C89B3C",
        "DRY_RUN": "1",
    }
    if ENV_PATH.is_file():
        for raw in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def write_env(updates: dict[str, str]) -> dict[str, str]:
    current = read_env()
    for k, v in updates.items():
        if re.fullmatch(r"[A-Z0-9_]+", k):
            current[k] = str(v).strip()
    lines = [f"{k}={v}" for k, v in current.items()]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return current


def list_episodes() -> list[dict]:
    EPISODIOS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for d in sorted(EPISODIOS_DIR.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        assets = d / "assets"
        cenas_f = assets / "cenas.json"
        ledger_f = assets / "gerados.json"
        clips_dir = assets / "clipes-cena"
        out_dir = d / "output"
        cenas_count = 0
        if cenas_f.is_file():
            try:
                cenas_count = len(json.loads(cenas_f.read_text(encoding="utf-8")))
            except Exception:
                pass
        clips = sorted(clips_dir.glob("scene_*.mp4")) if clips_dir.is_dir() else []
        ready_count = len(clips)
        outputs = sorted(p.name for p in out_dir.glob("*.mp4")) if out_dir.is_dir() else []
        cover = ""
        if outputs:
            cover = f"episodios/{d.name}/output/{outputs[0]}"
        elif clips:
            cover = f"episodios/{d.name}/assets/clipes-cena/{clips[0].name}"
        items.append({
            "slug": d.name,
            "cenas_count": cenas_count,
            "ready_count": ready_count,
            "has_ledger": ledger_f.is_file(),
            "outputs": outputs,
            "cover": cover,
            "updated": int(max((p.stat().st_mtime for p in d.rglob("*")), default=d.stat().st_mtime)),
        })
    items.sort(key=lambda x: x["updated"], reverse=True)
    return items


def _safe_ep_dir(slug: str) -> Path:
    ep_dir = (EPISODIOS_DIR / slug).resolve()
    if not str(ep_dir).startswith(str(EPISODIOS_DIR.resolve()) + os.sep) or not ep_dir.is_dir():
        raise FileNotFoundError(f"Video nao encontrado: {slug}")
    return ep_dir


def _list_referencias(ep_dir: Path) -> list[str]:
    refs_dir = ep_dir / "referencias"
    if not refs_dir.is_dir():
        return []
    return sorted(
        p.name
        for p in refs_dir.iterdir()
        if p.is_file() and p.suffix.lower() in REF_IMAGE_EXTS
    )


def clone_episode(slug: str, new_slug: str = "") -> dict:
    """Duplica roteiro, cenas, legendas, referencias e copys (sem clipes gerados) para um novo video."""
    src = _safe_ep_dir(slug)
    base = re.sub(r"[^a-z0-9-]+", "-", (new_slug or f"{slug}-copia").lower()).strip("-") or f"{slug}-copia"
    clean, n = base, 2
    while (EPISODIOS_DIR / clean).exists():
        clean, n = f"{base}-{n}", n + 1
    dst = EPISODIOS_DIR / clean
    (dst / "assets" / "clipes-cena").mkdir(parents=True, exist_ok=True)
    (dst / "output").mkdir(parents=True, exist_ok=True)
    for rel in ("roteiro.md", "copy-redes-sociais.md", "briefing.json", "assets/cenas.json", "assets/legendas.json", "assets/refs.json"):
        if (src / rel).is_file():
            shutil.copy2(src / rel, dst / rel)
    if (src / "referencias").is_dir():
        shutil.copytree(src / "referencias", dst / "referencias", dirs_exist_ok=True)
    return load_episode(clean)


def trash_episode(slug: str) -> None:
    """Move o video para episodios/.lixeira (recuperavel), nunca apaga de vez."""
    src = _safe_ep_dir(slug)
    trash = EPISODIOS_DIR / ".lixeira"
    trash.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(trash / f"{slug}-{time.strftime('%Y%m%d-%H%M%S')}"))


def load_episode(slug: str) -> dict:
    ep_dir = (EPISODIOS_DIR / slug).resolve()
    if not str(ep_dir).startswith(str(EPISODIOS_DIR.resolve())) or not ep_dir.is_dir():
        raise FileNotFoundError(f"Episodio nao encontrado: {slug}")
    assets = ep_dir / "assets"
    cenas_f = assets / "cenas.json"
    legendas_f = assets / "legendas.json"
    ledger_f = assets / "gerados.json"
    aprovadas_f = assets / "aprovadas.json"
    refs_f = assets / "refs.json"
    briefing_f = ep_dir / "briefing.json"
    roteiro_f = ep_dir / "roteiro.md"
    copy_f = ep_dir / "copy-redes-sociais.md"
    clips_dir = assets / "clipes-cena"
    out_dir = ep_dir / "output"

    cenas = json.loads(cenas_f.read_text(encoding="utf-8")) if cenas_f.is_file() else []
    legendas = json.loads(legendas_f.read_text(encoding="utf-8")) if legendas_f.is_file() else {}
    ledger = json.loads(ledger_f.read_text(encoding="utf-8")) if ledger_f.is_file() else {}
    approved = json.loads(aprovadas_f.read_text(encoding="utf-8")) if aprovadas_f.is_file() else []
    refs = json.loads(refs_f.read_text(encoding="utf-8")) if refs_f.is_file() else {}
    briefing = json.loads(briefing_f.read_text(encoding="utf-8")) if briefing_f.is_file() else {}
    roteiro = roteiro_f.read_text(encoding="utf-8") if roteiro_f.is_file() else ""
    copy_social = copy_f.read_text(encoding="utf-8") if copy_f.is_file() else ""
    clips = sorted(p.name for p in clips_dir.glob("scene_*.mp4")) if clips_dir.is_dir() else []
    outputs = sorted(p.name for p in out_dir.glob("*.mp4")) if out_dir.is_dir() else []
    referencias = _list_referencias(ep_dir)

    reviews = {}
    for rev_f in sorted(assets.glob("revisao_*.json")):
        try:
            reviews[rev_f.stem] = json.loads(rev_f.read_text(encoding="utf-8"))
        except Exception:
            pass

    return {
        "slug": slug,
        "roteiro": roteiro,
        "copy_social": copy_social,
        "cenas": cenas,
        "legendas": legendas,
        "ledger": ledger,
        "approved": approved if isinstance(approved, list) else [],
        "briefing": briefing if isinstance(briefing, dict) else {},
        "referencias": referencias,
        "refs": refs if isinstance(refs, dict) else {},
        "clips": clips,
        "outputs": outputs,
        "reviews": reviews,
    }


def upload_episode_references(slug: str, body: dict) -> dict:
    ep_dir = _safe_ep_dir(slug)
    refs_dir = ep_dir / "referencias"
    refs_dir.mkdir(parents=True, exist_ok=True)
    refs_root = refs_dir.resolve()

    raw_files = body.get("files")
    if isinstance(raw_files, list):
        items = raw_files
    elif body.get("filename") and body.get("data_url"):
        items = [{"filename": body["filename"], "data_url": body["data_url"]}]
    else:
        raise ValueError("Nenhuma imagem enviada.")

    if not items:
        raise ValueError("Nenhuma imagem enviada.")

    for item in items:
        if not isinstance(item, dict):
            continue
        raw_name = Path(str(item.get("filename") or "")).name
        data_url = str(item.get("data_url") or "")
        ext = Path(raw_name).suffix.lower()
        if ext not in REF_IMAGE_EXTS:
            raise ValueError(f"Formato nao suportado ({raw_name}). Use JPG, PNG ou WEBP.")
        stem = re.sub(r"[^a-z0-9._-]+", "-", Path(raw_name).stem.lower()).strip("._-") or "foto"
        clean_name = re.sub(r"[^a-z0-9._-]+", "-", f"{stem}{ext}".lower())
        target = (refs_dir / clean_name).resolve()
        if target.parent != refs_root:
            raise ValueError("Nome de arquivo invalido.")
        b64_part = data_url.split(",", 1)[1] if data_url.startswith("data:") and "," in data_url else data_url
        try:
            raw_bytes = base64.b64decode(b64_part, validate=True)
        except Exception as exc:
            raise ValueError(f"Imagem invalida ({clean_name}).") from exc
        if not raw_bytes:
            raise ValueError(f"Arquivo vazio ({clean_name}).")
        target.write_bytes(raw_bytes)

    return {"ok": True, "episode": load_episode(slug)}


def delete_episode_reference(slug: str, filename: str) -> dict:
    ep_dir = _safe_ep_dir(slug)
    refs_dir = ep_dir / "referencias"
    raw = str(filename or "")
    if not raw or "/" in raw or "\\" in raw or raw in (".", ".."):
        raise ValueError("Nome de arquivo invalido.")
    name = Path(raw).name
    target = (refs_dir / name).resolve()
    if target.parent != refs_dir.resolve():
        raise ValueError("Nome de arquivo invalido.")
    if target.is_file():
        target.unlink()

    refs_f = ep_dir / "assets" / "refs.json"
    if refs_f.is_file():
        try:
            refs_map = json.loads(refs_f.read_text(encoding="utf-8"))
        except Exception:
            refs_map = {}
        if isinstance(refs_map, dict):
            cleaned: dict[str, list[str]] = {}
            for k, v in refs_map.items():
                if isinstance(v, list):
                    kept = [x for x in v if x != name]
                    if kept:
                        cleaned[str(k)] = kept
            refs_f.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"ok": True, "episode": load_episode(slug)}


def _short_phrase(text: str, max_words: int, fallback: str) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip().strip('"\'.,;!?'))
    if not clean:
        return fallback
    words = clean.split()[:max_words]
    while len(words) > 2 and words[-1].lower() in {"de", "da", "do", "das", "dos", "em", "no", "na", "para", "com", "o", "a", "e"}:
        words.pop()
    return " ".join(words)


def _build_assistant_prompt(slug: str, briefing: dict, referencias: list[str] | None = None) -> str:
    apresentador = briefing.get("apresentador", "avatar")
    if apresentador == "avatar":
        sujeito = "Avatar @me (sempre usando camiseta lisa sem estampa e sem logotipos)"
    elif apresentador == "personagem":
        desc = briefing.get("personagem_desc") or "personagem brasileiro simpático e natural"
        sujeito = f"Personagem descrito como: {desc} (sempre com roupa lisa sem estampa e sem logotipos)"
    else:
        sujeito = "Sem apresentador em cena (foco em produto, mãos em ação ou ambiente real, sem marcas nem logotipos visíveis, com narração em off)"

    refs_list = [r for r in (referencias or []) if r]
    refs_brief_line = (
        f"- Fotos de referência já enviadas em `episodios/{slug}/referencias/`: {', '.join(refs_list)}\n"
        if refs_list
        else ""
    )
    refs_file_line = (
        f"- `episodios/{slug}/assets/refs.json` (objeto JSON mapeando o índice da cena \"0\", \"1\"... para a lista de fotos de referência usadas nela, dentre: {', '.join(refs_list)})\n"
        if refs_list
        else ""
    )
    files_count = 5 if refs_list else 4

    return (
        f"Crie ou refine o roteiro completo do vídeo `{slug}` no Flow Video Studio.\n\n"
        f"1. Leia primeiro o briefing salvo em `episodios/{slug}/briefing.json`:\n"
        f"- Tema: {briefing.get('tema') or '(não informado)'}\n"
        f"- Apresentador: {sujeito}\n"
        f"- Cenário: {briefing.get('cenario') or 'Escritório moderno iluminado'}\n"
        f"- Quantidade de cenas: {briefing.get('num_cenas', 6)} cenas de ~8 segundos cada\n"
        f"- Convite final (CTA): {briefing.get('cta') or 'Chama no WhatsApp pelo link da bio'}\n"
        f"{refs_brief_line}\n"
        f"2. Escreva ou atualize os {files_count} arquivos abaixo na pasta `episodios/{slug}/`:\n"
        f"- `episodios/{slug}/assets/cenas.json` (array JSON com exatamente {briefing.get('num_cenas', 6)} prompts)\n"
        f"- `episodios/{slug}/assets/legendas.json` (objeto JSON mapeando \"0\", \"1\"... para placas curtas de cada cena)\n"
        f"{refs_file_line}"
        f"- `episodios/{slug}/roteiro.md` (roteiro legível cena a cena)\n"
        f"- `episodios/{slug}/copy-redes-sociais.md` (copys prontas para Instagram Reels, LinkedIn e WhatsApp)\n\n"
        f"3. Regras obrigatórias do Google Flow (nunca quebre):\n"
        f"- Toda cena começa com `Vídeo vertical 9:16 de 8 segundos, enquadramento cinematográfico.` (OBRIGATÓRIO declarar `8 segundos` no prompt, senão o Flow gera 4s e corta a fala).\n"
        f"- Mantenha consistência visual ({sujeito}) e especifique roupa lisa sem estampa e sem logotipos.\n"
        f"- Cada fala entre aspas deve estar em português do Brasil natural e ter entre 15 e 18 palavras (tempo ideal para 8 segundos).\n"
        f"- Siga progressão visual e narrativa natural: Gancho -> Dor/Curiosidade -> Solução/Bastidores -> Benefício -> Convite Final com o CTA.\n"
        f"- Não inclua texto escrito dentro da imagem do vídeo (as legendas serão adicionadas na etapa final)."
    )


def compose_episode(slug: str, body: dict) -> dict:
    ep_dir = _safe_ep_dir(slug)
    assets = ep_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    tema = str(body.get("tema") or "").strip()
    apresentador = str(body.get("apresentador") or "avatar").strip().lower()
    if apresentador not in ("avatar", "personagem", "sem"):
        apresentador = "avatar"
    personagem_desc = str(body.get("personagem_desc") or "").strip()
    cenario = str(body.get("cenario") or "Escritório moderno iluminado").strip()
    try:
        num_cenas = int(body.get("num_cenas", 6))
    except (TypeError, ValueError):
        num_cenas = 6
    num_cenas = max(3, min(10, num_cenas))
    cta = str(body.get("cta") or "Chama no WhatsApp pelo link da bio").strip()
    only_prompt = bool(body.get("only_prompt", False))

    briefing = {
        "tema": tema,
        "apresentador": apresentador,
        "personagem_desc": personagem_desc,
        "cenario": cenario,
        "num_cenas": num_cenas,
        "cta": cta,
    }
    (ep_dir / "briefing.json").write_text(json.dumps(briefing, ensure_ascii=False, indent=2), encoding="utf-8")
    assistant_prompt = _build_assistant_prompt(slug, briefing, _list_referencias(ep_dir))

    if only_prompt:
        return {
            "ok": True,
            "episode": load_episode(slug),
            "assistant_prompt": assistant_prompt,
        }

    tema_curto = _short_phrase(tema, 5, "transformar sua ideia em resultados reais")
    cta_curto = _short_phrase(cta, 7, "chama no WhatsApp pelo link da bio")
    cta_inline = cta_curto[0].lower() + cta_curto[1:] if len(cta_curto) > 1 and cta_curto[1].islower() else cta_curto

    if apresentador == "avatar":
        sujeito_base = "Avatar @me (camiseta lisa sem estampa e sem logotipos)"
        fala_verb = "falando em português do Brasil"
    elif apresentador == "personagem":
        desc = personagem_desc or "Apresentador brasileiro simpático e natural"
        sujeito_base = f"{desc} (roupa lisa sem estampa e sem logotipos)"
        fala_verb = "falando em português do Brasil"
    else:
        sujeito_base = "Plano cinematográfico sem pessoas, destacando detalhes reais do produto e do ambiente (superfícies limpas sem estampa e sem logotipos)"
        fala_verb = "com narração natural em português do Brasil"

    beat_pool = [
        (
            "GANCHO",
            f"enquadramento médio bem iluminado em {cenario}, olhando direto para a câmera com expressão confiante",
            f"Você ainda perde tempo tentando resolver {tema_curto} do jeito difícil todos os dias?",
        ),
        (
            "DOR E CURIOSIDADE",
            f"plano fechado com leve movimento de câmera em {cenario}, expressão empática e gestos naturais",
            f"A maioria das pessoas trava exatamente no começo porque tenta fazer tudo sem um método claro.",
        ),
        (
            "VIRADA",
            f"ângulo lateral suave mostrando profundidade de {cenario}, iluminação quente e acolhedora",
            f"O segredo não é trabalhar o dobro, e sim organizar cada etapa de um jeito simples.",
        ),
        (
            "SOLUÇÃO NA PRÁTICA",
            f"enquadramento dinâmico em {cenario}, demonstrando confiança e clareza nos bastidores",
            f"Com um processo guiado para {tema_curto}, você sai do rascunho para a entrega muito mais rápido.",
        ),
        (
            "BASTIDORES",
            f"plano detalhe seguido de plano médio em {cenario}, luz natural destacando o ambiente real",
            f"Cada detalhe é pensado para economizar horas da sua semana sem abrir mão de qualidade profissional.",
        ),
        (
            "PROVA DE VALOR",
            f"enquadramento frontal equilibrado em {cenario}, sorriso leve e postura segura",
            f"Quem aplica esse passo a passo percebe a diferença logo nos primeiros dias de uso prático.",
        ),
        (
            "BENEFÍCIO DIRETO",
            f"movimento suave de câmera aproximando em {cenario}, clima inspirador e moderno",
            f"Você ganha previsibilidade, passa mais confiança para seus clientes e mantém consistência toda semana.",
        ),
        (
            "QUEBRA DE OBJEÇÃO",
            f"plano médio aberto em {cenario}, expressão tranquila e conversa próxima com quem assiste",
            f"E o melhor é que você não precisa ser especialista nem gastar fortunas para começar hoje.",
        ),
        (
            "RESUMO",
            f"enquadramento limpo e cinematográfico em {cenario}, luz suave realçando o primeiro plano",
            f"Menos complicação no dia a dia e muito mais resultado real no que realmente importa agora.",
        ),
    ]

    cta_beat = (
        "CONVITE FINAL",
        f"enquadramento próximo e acolhedor em {cenario}, sorriso aberto convidando o espectador para a ação",
        f"Quer dar o próximo passo com a gente hoje? Então {cta_inline} agora.",
    )

    selected_beats = [beat_pool[0]]
    middle_needed = max(0, num_cenas - 2)
    middle_candidates = beat_pool[1:]
    if middle_needed > 0:
        if middle_needed <= len(middle_candidates):
            step = len(middle_candidates) / middle_needed
            for i in range(middle_needed):
                selected_beats.append(middle_candidates[int(i * step)])
        else:
            for i in range(middle_needed):
                selected_beats.append(middle_candidates[i % len(middle_candidates)])
    selected_beats.append(cta_beat)

    cenas: list[str] = []
    legendas: dict[str, str] = {}
    roteiro_lines = [
        f"# {slug}",
        "",
        f"- **Tema:** {tema or tema_curto}",
        f"- **Apresentador:** {apresentador}" + (f" ({personagem_desc})" if apresentador == "personagem" and personagem_desc else ""),
        f"- **Cenário:** {cenario}",
        f"- **Convite final:** {cta}",
        "",
    ]

    for idx, (label, visual, quote) in enumerate(selected_beats):
        prompt = f'Vídeo vertical 9:16 de 8 segundos, enquadramento cinematográfico. {sujeito_base}, {visual}, {fala_verb}: "{quote}"'
        cenas.append(prompt)
        legendas[str(idx)] = f"CENA {idx} · {label}"
        roteiro_lines.append(f"## Cena {idx} — {label} (~8s)")
        roteiro_lines.append(f'> "{quote}"')
        roteiro_lines.append("")

    copy_social = (
        f"## Instagram Reels\n"
        f"{tema or tema_curto.capitalize()} de um jeito simples, direto e sem complicação.\n\n"
        f"Salve este vídeo para consultar depois e {cta}.\n\n"
        f"#video #produtividade #negocios #conteudo #dicas\n\n"
        f"## LinkedIn\n"
        f"Muita gente trava na hora de colocar em prática: {tema or tema_curto}.\n\n"
        f"Neste vídeo curto, mostro o caminho mais direto para sair do papel com consistência e qualidade.\n\n"
        f"Quer conversar sobre como aplicar no seu cenário? {cta}.\n\n"
        f"## WhatsApp\n"
        f"Oi! Acabei de preparar um vídeo rapidinho sobre {tema or tema_curto}. Dá uma olhada e me chama aqui se quiser saber mais: {cta}."
    )

    (assets / "cenas.json").write_text(json.dumps(cenas, ensure_ascii=False, indent=2), encoding="utf-8")
    (assets / "legendas.json").write_text(json.dumps(legendas, ensure_ascii=False, indent=2), encoding="utf-8")
    (assets / "aprovadas.json").write_text("[]\n", encoding="utf-8")
    (ep_dir / "roteiro.md").write_text("\n".join(roteiro_lines), encoding="utf-8")
    (ep_dir / "copy-redes-sociais.md").write_text(copy_social, encoding="utf-8")

    return {
        "ok": True,
        "episode": load_episode(slug),
        "assistant_prompt": assistant_prompt,
    }


def list_examples() -> list[dict]:
    out = []
    if not EXAMPLES_DIR.is_dir():
        return out
    for d in sorted(EXAMPLES_DIR.iterdir()):
        if not d.is_dir():
            continue
        cenas_f = d / "cenas.json"
        cenas_count = 0
        if cenas_f.is_file():
            try:
                cenas_count = len(json.loads(cenas_f.read_text(encoding="utf-8")))
            except Exception:
                pass
        out.append({"slug": d.name, "cenas_count": cenas_count})
    return out


def create_episode(slug: str, example: str = "") -> dict:
    clean = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    if not clean:
        raise ValueError("Informe um nome valido para o episodio (ex.: 01-meu-video).")
    ep_dir = EPISODIOS_DIR / clean
    assets = ep_dir / "assets"
    (assets / "clipes-cena").mkdir(parents=True, exist_ok=True)
    (ep_dir / "output").mkdir(parents=True, exist_ok=True)

    if example and (EXAMPLES_DIR / example).is_dir():
        ex = EXAMPLES_DIR / example
        if (ex / "roteiro.md").is_file():
            shutil.copy2(ex / "roteiro.md", ep_dir / "roteiro.md")
        if (ex / "cenas.json").is_file():
            shutil.copy2(ex / "cenas.json", assets / "cenas.json")
        if (ex / "legendas.json").is_file():
            shutil.copy2(ex / "legendas.json", assets / "legendas.json")
    else:
        if not (assets / "cenas.json").is_file():
            starter = [
                'Vídeo vertical 9:16 de 8 segundos, enquadramento cinematográfico. Avatar @me (camiseta lisa sem estampa e sem logotipos) olhando para a camera em um escritorio iluminado, falando em português do Brasil: "Este video foi criado sem camera e sem saber programar. Olha como funciona passo a passo."'
            ]
            (assets / "cenas.json").write_text(json.dumps(starter, ensure_ascii=False, indent=2), encoding="utf-8")
        if not (assets / "legendas.json").is_file():
            (assets / "legendas.json").write_text(json.dumps({"0": "CENA 0 · GANCHO"}, ensure_ascii=False, indent=2), encoding="utf-8")
        if not (ep_dir / "roteiro.md").is_file():
            (ep_dir / "roteiro.md").write_text(f"# {clean}\n\n## Cena 0 — Gancho\n", encoding="utf-8")

    return load_episode(clean)


def start_background_job(name: str, cmd: list[str], stdin_file: Path | None = None, env_extra: dict[str, str] | None = None) -> bool:
    with JOB_LOCK:
        if JOB_STATE["running"]:
            return False
        JOB_STATE.update({
            "running": True,
            "name": name,
            "started_at": time.strftime("%H:%M:%S"),
            "finished_at": None,
            "rc": None,
            "logs": [f"[{time.strftime('%H:%M:%S')}] Iniciando: {name}"],
        })

    def runner():
        env = os.environ.copy()
        env.update(read_env())
        env["STUDIO_DIR"] = str(STUDIO_DIR)
        if env_extra:
            env.update(env_extra)
        try:
            stdin_handle = open(stdin_file, "rb") if stdin_file else None
            proc = subprocess.Popen(
                cmd,
                cwd=str(STUDIO_DIR),
                env=env,
                stdin=stdin_handle,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                with JOB_LOCK:
                    JOB_STATE["logs"].append(line.rstrip())
                    JOB_STATE["logs"] = JOB_STATE["logs"][-200:]
            rc = proc.wait()
            if stdin_handle:
                stdin_handle.close()
        except Exception as exc:
            rc = 1
            with JOB_LOCK:
                JOB_STATE["logs"].append(f"ERRO: {exc}")
        with JOB_LOCK:
            JOB_STATE["running"] = False
            JOB_STATE["rc"] = rc
            JOB_STATE["finished_at"] = time.strftime("%H:%M:%S")
            JOB_STATE["logs"].append(f"[{JOB_STATE['finished_at']}] Finalizado (codigo {rc}).")

    threading.Thread(target=runner, daemon=True).start()
    return True


def flow_cmd() -> list[str]:
    if os.name == "nt":
        return ["browser-harness"]
    return ["bash", str(STUDIO_DIR / "scripts" / "chrome-flow.sh")]


def py_bin() -> str:
    venv_py = STUDIO_DIR / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return str(venv_py) if venv_py.is_file() else sys.executable


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def send_json(self, payload: dict | list, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            html = (UI_DIR / "index.html").read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if path == "/api/state":
            with JOB_LOCK:
                job = dict(JOB_STATE)
            out_file = Path(read_env().get("FLOW_OUT_JSON") or os.path.join(tempfile.gettempdir(), "flow_out.json"))
            last_flow = None
            if out_file.is_file():
                try:
                    last_flow = json.loads(out_file.read_text(encoding="utf-8"))
                except Exception:
                    pass
            self.send_json({
                "env": read_env(),
                "episodes": list_episodes(),
                "examples": list_examples(),
                "job": job,
                "last_flow": last_flow,
            })
            return

        if path.startswith("/api/episode/"):
            slug = path.split("/api/episode/", 1)[1].strip("/")
            try:
                self.send_json(load_episode(slug))
            except FileNotFoundError as exc:
                self.send_json({"error": str(exc)}, 404)
            return

        if path == "/api/media":
            qs = parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            target = (STUDIO_DIR / rel).resolve()
            if not str(target).startswith(str(EPISODIOS_DIR.resolve())) or not target.is_file():
                self.send_json({"error": "Arquivo nao encontrado"}, 404)
                return
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_json({"error": "Rota nao encontrada"}, 404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        body = self.read_json_body()

        if path == "/api/env":
            updated = write_env(body)
            self.send_json({"ok": True, "env": updated})
            return

        if path == "/api/episodes":
            try:
                ep = create_episode(body.get("slug", ""), body.get("example", ""))
                self.send_json({"ok": True, "episode": ep})
            except ValueError as exc:
                self.send_json({"ok": False, "error": str(exc)}, 400)
            return

        if path.startswith("/api/episode/") and path.endswith("/clone"):
            slug = path.split("/api/episode/", 1)[1].rsplit("/clone", 1)[0].strip("/")
            try:
                self.send_json({"ok": True, "episode": clone_episode(slug, body.get("slug", ""))})
            except FileNotFoundError as exc:
                self.send_json({"ok": False, "error": str(exc)}, 404)
            return

        if path.startswith("/api/episode/") and path.endswith("/references/upload"):
            slug = path.split("/api/episode/", 1)[1].rsplit("/references/upload", 1)[0].strip("/")
            try:
                self.send_json(upload_episode_references(slug, body))
            except FileNotFoundError as exc:
                self.send_json({"ok": False, "error": str(exc)}, 404)
            except ValueError as exc:
                self.send_json({"ok": False, "error": str(exc)}, 400)
            return

        if path.startswith("/api/episode/") and path.endswith("/references/delete"):
            slug = path.split("/api/episode/", 1)[1].rsplit("/references/delete", 1)[0].strip("/")
            try:
                self.send_json(delete_episode_reference(slug, body.get("filename", "")))
            except FileNotFoundError as exc:
                self.send_json({"ok": False, "error": str(exc)}, 404)
            except ValueError as exc:
                self.send_json({"ok": False, "error": str(exc)}, 400)
            return

        if path.startswith("/api/episode/") and path.endswith("/delete"):
            slug = path.split("/api/episode/", 1)[1].rsplit("/delete", 1)[0].strip("/")
            try:
                trash_episode(slug)
                self.send_json({"ok": True})
            except FileNotFoundError as exc:
                self.send_json({"ok": False, "error": str(exc)}, 404)
            return

        if path.startswith("/api/episode/") and path.endswith("/compose"):
            slug = path.split("/api/episode/", 1)[1].rsplit("/compose", 1)[0].strip("/")
            try:
                self.send_json(compose_episode(slug, body))
            except FileNotFoundError as exc:
                self.send_json({"ok": False, "error": str(exc)}, 404)
            return

        if path.startswith("/api/episode/") and path.endswith("/save"):
            slug = path.split("/api/episode/", 1)[1].rsplit("/save", 1)[0].strip("/")
            ep_dir = (EPISODIOS_DIR / slug).resolve()
            if not str(ep_dir).startswith(str(EPISODIOS_DIR.resolve())) or not ep_dir.is_dir():
                self.send_json({"ok": False, "error": "Episodio invalido"}, 404)
                return
            assets = ep_dir / "assets"
            assets.mkdir(parents=True, exist_ok=True)
            if "cenas" in body:
                (assets / "cenas.json").write_text(json.dumps(body["cenas"], ensure_ascii=False, indent=2), encoding="utf-8")
            if "legendas" in body:
                (assets / "legendas.json").write_text(json.dumps(body["legendas"], ensure_ascii=False, indent=2), encoding="utf-8")
            if "roteiro" in body:
                (ep_dir / "roteiro.md").write_text(body["roteiro"], encoding="utf-8")
            if "copy_social" in body:
                (ep_dir / "copy-redes-sociais.md").write_text(body["copy_social"], encoding="utf-8")
            if "briefing" in body and isinstance(body["briefing"], dict):
                (ep_dir / "briefing.json").write_text(json.dumps(body["briefing"], ensure_ascii=False, indent=2), encoding="utf-8")
            if "approved" in body and isinstance(body["approved"], list):
                (assets / "aprovadas.json").write_text(json.dumps(body["approved"], ensure_ascii=False, indent=2), encoding="utf-8")
            if "refs" in body and isinstance(body["refs"], dict):
                (assets / "refs.json").write_text(json.dumps(body["refs"], ensure_ascii=False, indent=2), encoding="utf-8")
            self.send_json({"ok": True, "episode": load_episode(slug)})
            return

        if path == "/api/action/connect":
            ok = start_background_job(
                "Conectar automaticamente ao Google Flow",
                flow_cmd(),
                stdin_file=STUDIO_DIR / "scripts" / "conectar_flow.py",
            )
            self.send_json({"ok": ok, "error": "" if ok else "Ja existe uma tarefa em execucao."})
            return

        if path == "/api/action/credits":
            env_now = read_env()
            script_name = "creditos_flow.py" if env_now.get("PROJECT_ID") else "conectar_flow.py"
            ok = start_background_job(
                "Consultar saldo do Google Flow",
                flow_cmd(),
                stdin_file=STUDIO_DIR / "scripts" / script_name,
            )
            self.send_json({"ok": ok, "error": "" if ok else "Ja existe uma tarefa em execucao."})
            return

        if path == "/api/action/generate":
            slug = body.get("slug", "")
            start_idx = int(body.get("start", 0))
            qty = int(body.get("qty", 1))
            ep_dir = EPISODIOS_DIR / slug
            ok = start_background_job(
                f"Gerar cenas ({slug}: inicio={start_idx}, qtd={qty})",
                flow_cmd(),
                stdin_file=STUDIO_DIR / "scripts" / "gerar_lote.py",
                env_extra={
                    "CENAS_FILE": str(ep_dir / "assets" / "cenas.json"),
                    "CLIPES_DIR": str(ep_dir / "assets" / "clipes-cena"),
                    "LEDGER": str(ep_dir / "assets" / "gerados.json"),
                    "SCENE_START": str(start_idx),
                    "SCENE_QTY": str(qty),
                },
            )
            self.send_json({"ok": ok, "error": "" if ok else "Ja existe uma tarefa em execucao."})
            return

        if path == "/api/action/audit":
            slug = body.get("slug", "")
            ok = start_background_job(
                f"Auditar creditos e clipes ({slug})",
                [py_bin(), str(STUDIO_DIR / "scripts" / "auditar_episodio.py"), str(EPISODIOS_DIR / slug)],
            )
            self.send_json({"ok": ok, "error": "" if ok else "Ja existe uma tarefa em execucao."})
            return

        if path == "/api/action/review":
            slug = body.get("slug", "")
            clip = body.get("clip", "scene_00.mp4")
            ep_dir = EPISODIOS_DIR / slug
            scene_stem = Path(clip).stem
            ok = start_background_job(
                f"Revisar clipe como Juiz ({slug}/{clip})",
                [
                    py_bin(),
                    str(STUDIO_DIR / "scripts" / "revisar_clipe.py"),
                    str(ep_dir / "assets" / "clipes-cena" / clip),
                    "--out",
                    str(ep_dir / "assets" / f"revisao_{scene_stem}.json"),
                ],
            )
            self.send_json({"ok": ok, "error": "" if ok else "Ja existe uma tarefa em execucao."})
            return

        if path == "/api/action/montar":
            slug = body.get("slug", "")
            ep_dir = EPISODIOS_DIR / slug
            ok = start_background_job(
                f"Montagem rapida ({slug})",
                [
                    py_bin(),
                    str(STUDIO_DIR / "scripts" / "montar.py"),
                    str(ep_dir / "assets" / "clipes-cena"),
                    str(ep_dir / "output" / "video-final-rapido.mp4"),
                    str(ep_dir / "assets" / "legendas.json"),
                ],
            )
            self.send_json({"ok": ok, "error": "" if ok else "Ja existe uma tarefa em execucao."})
            return

        if path == "/api/action/karaoke":
            slug = body.get("slug", "")
            cta = body.get("cta", "")
            ep_dir = EPISODIOS_DIR / slug
            hf_dir = ep_dir / "hf-karaoke"
            out_mp4 = ep_dir / "output" / "video-final-karaoke.mp4"
            cmd = [
                "bash", "-c",
                f'"{py_bin()}" "{STUDIO_DIR}/hyperframes-karaoke/gerar_karaoke.py" "{ep_dir}" --out-dir "{hf_dir}"'
                + (f' --cta-text "{cta}"' if cta else "")
                + f' && cd "{hf_dir}" && npx --yes hyperframes@0.8.147 render -q high -f 30 -o "{out_mp4}"',
            ]
            ok = start_background_job(f"HyperFrames Karaoke ({slug})", cmd)
            self.send_json({"ok": ok, "error": "" if ok else "Ja existe uma tarefa em execucao."})
            return

        self.send_json({"error": "Acao nao encontrada"}, 404)


def main() -> int:
    parser = argparse.ArgumentParser(description="Flow Video Studio — Interface Web Local")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4173)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()

    EPISODIOS_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), StudioHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"Flow Video Studio Web UI rodando em {url} (Ctrl+C para encerrar)", flush=True)
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando Flow Video Studio Web UI.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
