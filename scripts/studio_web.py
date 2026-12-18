#!/usr/bin/env python3
"""Flow Video Studio — Interface Web Local (zero dependencias extras).

Uso:
    python3 scripts/studio_web.py [--port 4173] [--no-open]
"""

from __future__ import annotations

import argparse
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
        ready_count = len(list(clips_dir.glob("scene_*.mp4"))) if clips_dir.is_dir() else 0
        outputs = sorted(p.name for p in out_dir.glob("*.mp4")) if out_dir.is_dir() else []
        items.append({
            "slug": d.name,
            "cenas_count": cenas_count,
            "ready_count": ready_count,
            "has_ledger": ledger_f.is_file(),
            "outputs": outputs,
        })
    return items


def load_episode(slug: str) -> dict:
    ep_dir = (EPISODIOS_DIR / slug).resolve()
    if not str(ep_dir).startswith(str(EPISODIOS_DIR.resolve())) or not ep_dir.is_dir():
        raise FileNotFoundError(f"Episodio nao encontrado: {slug}")
    assets = ep_dir / "assets"
    cenas_f = assets / "cenas.json"
    legendas_f = assets / "legendas.json"
    ledger_f = assets / "gerados.json"
    roteiro_f = ep_dir / "roteiro.md"
    copy_f = ep_dir / "copy-redes-sociais.md"
    clips_dir = assets / "clipes-cena"
    out_dir = ep_dir / "output"

    cenas = json.loads(cenas_f.read_text(encoding="utf-8")) if cenas_f.is_file() else []
    legendas = json.loads(legendas_f.read_text(encoding="utf-8")) if legendas_f.is_file() else {}
    ledger = json.loads(ledger_f.read_text(encoding="utf-8")) if ledger_f.is_file() else {}
    roteiro = roteiro_f.read_text(encoding="utf-8") if roteiro_f.is_file() else ""
    copy_social = copy_f.read_text(encoding="utf-8") if copy_f.is_file() else ""
    clips = sorted(p.name for p in clips_dir.glob("scene_*.mp4")) if clips_dir.is_dir() else []
    outputs = sorted(p.name for p in out_dir.glob("*.mp4")) if out_dir.is_dir() else []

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
        "clips": clips,
        "outputs": outputs,
        "reviews": reviews,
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
                'Cena vertical 9:16 cinematografica. Avatar @me (camiseta lisa sem estampa e sem logotipos) olhando para a camera em um escritorio iluminado, falando em português do Brasil: "Este video foi criado sem camera e sem saber programar. Olha como funciona passo a passo."'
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
            self.send_json({"ok": True, "episode": load_episode(slug)})
            return

        if path == "/api/action/connect":
            ok = start_background_job(
                "Conectar automaticamente ao Google Flow (0 creditos)",
                flow_cmd(),
                stdin_file=STUDIO_DIR / "scripts" / "conectar_flow.py",
            )
            self.send_json({"ok": ok, "error": "" if ok else "Ja existe uma tarefa em execucao."})
            return

        if path == "/api/action/credits":
            env_now = read_env()
            script_name = "creditos_flow.py" if env_now.get("PROJECT_ID") else "conectar_flow.py"
            ok = start_background_job(
                "Consultar saldo do Google Flow (0 creditos)",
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
