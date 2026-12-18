"""Gera UMA cena no Google Flow com verificação por etapa (gate de custo).

Uso (stdin do browser-harness NAO aceita argv, use env):
    PROMPT_FILE=/caminho/prompt.txt DEST=/tmp/cena.mp4 \\
      browser-harness < scripts/gerar_cena.py
"""
import time, json, os

HERE = os.path.join(os.environ.get("STUDIO_DIR", os.getcwd()), "scripts")
exec(open(os.path.join(HERE, "flowlib.py")).read())
ensure_real_tab()

PROMPT_FILE = os.environ.get("PROMPT_FILE", "")
DEST = os.environ.get("DEST", "/tmp/scene_out.mp4")
OUT_JSON = os.environ.get("OUT_JSON", "/tmp/gerar_cena_out.json")
SCENE = open(PROMPT_FILE).read().strip()

log = []
out = {"log": log, "prompt_file": PROMPT_FILE, "dest": DEST}

# edit-id de referencia: para nao baixar o tile errado depois
js("location.href='" + PROJ_URL + "'")
time.sleep(7); wait_for_load(); time.sleep(4)
tiles_before = tile_count()
out["tiles_before"] = tiles_before

# --- 1) avatar (gate: sem chip, nao gera)
if not insert_avatar(log):
    out["erro"] = "chip de avatar NAO inserido -- nao gerou (economiza credito)"
    open(OUT_JSON, "w").write(json.dumps(out, ensure_ascii=False, indent=1))
    print("WROTE"); raise SystemExit(1)

# --- 2) fecha popover (senao o clique em gerar vai atras do overlay)
if not close_popover():
    log.append("AVISO: popover ainda aberto")

# --- 3) prompt
press_key("End")
type_text(" " + SCENE)
time.sleep(2.5)
out["chips_final"] = chip_count()
out["prompt_len"] = num("document.querySelector('flow-creative-agent-prompt-box .ProseMirror').innerText.length")

# --- 3b) VALIDA O TEXTO NO CHAT antes de gastar credito
ok_prompt, det = validate_prompt("Eu " + SCENE, log=log)
out["prompt_validado"] = ok_prompt
out["prompt_detalhe"] = det
if not ok_prompt:
    out["erro"] = "texto no chat diverge do arquivo -- nao gerou (economiza credito)"
    open(OUT_JSON, "w").write(json.dumps(out, ensure_ascii=False, indent=1))
    print("WROTE"); raise SystemExit(1)

# --- 4) gerar
gen = js("""(()=>{const b=document.querySelector('flow-generate-icon-button button, .generate-icon-button');
  if(!b) return null; const r=b.getBoundingClientRect(); if(r.width<=0) return null;
  return [r.x+r.width/2, r.y+r.height/2];})()""")
if not gen:
    log.append("FALHA: botao 'Iniciar geracao' nao encontrado")
else:
    click_at_xy(gen[0], gen[1]); time.sleep(9)
    log.append("geracao acionada")

approve_permission(log)

# --- 5) tile novo
out["tile_novo"] = wait_new_tile(tiles_before, tries=50, log=log)

# --- 6) baixa e valida
if out["tile_novo"]:
    res = download_first_tile(DEST, log=log)
    out["download"] = res

open(OUT_JSON, "w").write(json.dumps(out, ensure_ascii=False, indent=1))
print("WROTE")
