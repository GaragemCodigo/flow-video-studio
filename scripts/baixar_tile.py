"""Baixa o tile mais recente do projeto (sem gerar nada).

Uso:
    DEST=/tmp/cena.mp4 browser-harness < scripts/baixar_tile.py
"""
import time, json, os, glob, shutil, subprocess

HERE = os.path.join(os.environ.get("STUDIO_DIR", os.getcwd()), "scripts")
exec(open(os.path.join(HERE, "flowlib.py")).read())
ensure_real_tab()

DEST = os.environ.get("DEST", "/tmp/tile.mp4")
OUT_JSON = os.environ.get("OUT_JSON", "/tmp/baixar_tile_out.json")
log = []
out = {"log": log}

res = download_first_tile(DEST, log=log)
out["resultado"] = res
os.makedirs(os.path.dirname(OUT_JSON) or ".", exist_ok=True)
open(OUT_JSON, "w").write(json.dumps(out, ensure_ascii=False, indent=1))
print("WROTE")
