"""Gera um LOTE de cenas no Flow, uma por vez, com gate de custo e retry.

Uso:
    CENAS_FILE=cenas.json CLIPES_DIR=clipes LEDGER=ledger.json \
      browser-harness < scripts/gerar_lote.py

cenas.json: lista de strings (o prompt de cada cena, em portugues).
Regras:
  - so gera se o chip de avatar entrou E o texto no chat confere
  - NUNCA gera a mesma cena 2x: tile novo = edit-id do topo apos RELOAD (a contagem
    trava em 40); sem tile, o SALDO decide (caiu = cobrado = so esperar/baixar;
    intacto = falha silenciosa = retry seguro)
  - trava de orcamento: saldo caiu mais que CUSTO x cenas geradas -> para o lote
  - ledger 'solicitada' gravado no clique; reexecucao nao repete o pedido
  - para e salva assim que uma cena falhar duas vezes seguidas
"""
import time, json, os, sys, shutil, re

STUDIO_DIR = os.environ.get("STUDIO_DIR", os.getcwd())
HERE = os.path.join(STUDIO_DIR, "scripts")
exec(open(os.path.join(HERE, "flowlib.py")).read())

# browser-harness via stdin nao recebe argv de forma confiavel: use env vars
EPISODIO_DIR = os.environ.get("EPISODIO_DIR", "")
CENAS_FILE = (
    os.environ.get("CENAS_FILE")
    or (os.path.join(EPISODIO_DIR, "cenas.json") if EPISODIO_DIR else os.path.join(STUDIO_DIR, "cenas.json"))
)
START = int(os.environ.get("SCENE_START", "0"))
QTY = int(os.environ.get("SCENE_QTY", "99"))
OUTDIR = (
    os.environ.get("CLIPES_DIR")
    or (os.path.join(EPISODIO_DIR, "clipes") if EPISODIO_DIR else "/tmp/flow_clips/final_scenes")
)
MAX_TRIES = int(os.environ.get("MAX_TRIES", "2"))
OUT_JSON = os.environ.get("FLOW_OUT_JSON") or os.environ.get("OUT_JSON") or "/tmp/flow_out.json"

CENAS = json.load(open(CENAS_FILE))
REFS_FILE = os.environ.get("REFS_FILE") or os.path.join(os.path.dirname(CENAS_FILE), "refs.json")
CENAS_REFS = json.load(open(REFS_FILE)) if os.path.isfile(REFS_FILE) else {}
os.makedirs(OUTDIR, exist_ok=True)
assert shutil.disk_usage(OUTDIR).free >= 100 * 1024**2, "Menos de 100 MB livres em disco — libere espaco antes de gerar"

# LEDGER: estado real do que ja foi gerado. Fonte de verdade (o DOM do Flow
# miente: bloco longo some no scroll, div aninhado conta o mesmo video 2x).
LEDGER = (
    os.environ.get("LEDGER")
    or (os.path.join(EPISODIO_DIR, "ledger.json") if EPISODIO_DIR else "")
)
ledger = {}
if LEDGER and os.path.exists(LEDGER):
    try:
        ledger = json.load(open(LEDGER))
    except Exception:
        ledger = {}

def salvar_ledger():
    if not LEDGER:
        return
    os.makedirs(os.path.dirname(LEDGER) or ".", exist_ok=True)
    tmp = LEDGER + ".tmp"
    open(tmp, "w").write(json.dumps(ledger, ensure_ascii=False, indent=1))
    os.replace(tmp, LEDGER)

log = []
out = {"log": log, "cenas": []}

# ---- trava de orcamento -------------------------------------------------
CUSTO = int(os.environ.get("CUSTO_CENA", "24"))
cred_inicial = None      # saldo na 1a leitura deste lote
gasto_esperado = 0       # CUSTO x cenas que ESTE lote mandou gerar

def _md5(path):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def cena_ja_gerada(cena, prompt=""):
    """O clipe desta cena JA existe no chat do Flow? (antes de mandar gerar de novo, olha o chat)

    Casa por 'Cena N' **e** por uma assinatura do prompt (evita falso positivo com
    outro episodio do mesmo projeto, que usa os mesmos numeros de cena)."""
    sig = norm_text(prompt.replace("Cena %d" % cena, "")
                        .replace("Vídeo vertical 9:16 de 8 segundos", ""))[:30].strip()
    try:
        js("(()=>{const sc=document.querySelector('flow-chat-scroller'); if(sc) sc.scrollTop=sc.scrollHeight; return 1;})()")
        time.sleep(1.2)
        r = js("""(() => {
          const sc = document.querySelector('flow-chat-scroller');
          const root = sc || document.body;
          const hits = [];
          const blocks = [...root.querySelectorAll('.agent-bubble, .agent-message-content, flow-agent-event-chip, div')]
            .filter(e => e.getBoundingClientRect().height > 0);
          blocks.forEach(b => {
            const t = (b.innerText||'');
            const m = t.match(/Cena (\\d+)/);
            if (!m || parseInt(m[1]) !== %d) return;
            if (!b.querySelector('[class*=video-container], mat-icon.play-icon')) return;
            hits.push(t);
          });
          return JSON.stringify(hits);
        })()""" % cena)
        try:
            hits = json.loads(r) if isinstance(r, str) else (r or [])
        except Exception:
            hits = []
        if not sig:
            return len(hits)
        n = norm_text(sig)
        return sum(1 for h in hits if n and n in norm_text(h))
    except Exception:
        return 0


GERACOES = (os.path.join(os.path.dirname(LEDGER), "geracoes.jsonl") if LEDGER else "")

def auditar(ev):
    """Trilha de auditoria: 1 linha por evento que mexe com credito (clique, tile, download)."""
    if not GERACOES:
        return
    os.makedirs(os.path.dirname(GERACOES) or ".", exist_ok=True)
    ev["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
    open(GERACOES, "a").write(json.dumps(ev, ensure_ascii=False) + "\n")

def reconciliar(idx, ent, conhecidos):
    """Cena 'solicitada' (clique feito, script morreu). Decide SEM gerar:
       'gerada' + edit-id  -> o clipe existe, so baixar
       'livre'             -> comprovadamente nao foi cobrada, pode gerar
       'indefinido'        -> nao da pra provar: parar."""
    topo_antes = ent.get("topo_antes") or ""
    saldo_antes = ent.get("saldo_antes")
    topo = top_edit_id()
    saldo = ler_creditos()
    log.append("cena %d: reconciliando 'solicitada' — topo %s->%s, saldo %s->%s"
               % (idx, topo_antes[:8], topo[:8], saldo_antes, saldo))
    if topo and topo != topo_antes and topo not in conhecidos:
        return "gerada", topo
    try:
        idade = time.time() - time.mktime(time.strptime(ent.get("ts", ""), "%Y-%m-%d %H:%M:%S"))
    except Exception:
        idade = 0
    intacto = saldo is not None and saldo_antes is not None and saldo >= saldo_antes
    if intacto and idade > 900:
        return "livre", ""
    eid = wait_new_top_tile(topo_antes, conhecidos, tries=15, pausa=60, log=log)
    if eid:
        return "gerada", eid
    saldo = ler_creditos()
    if saldo is not None and saldo_antes is not None and saldo >= saldo_antes:
        return "livre", ""
    return "indefinido", ""


# Upload automatico de fotos de referencia (referencias/) para o projeto do Flow
REFS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(CENAS_FILE))), "referencias")
_ref_paths = []
_seen_refs = set()
if isinstance(CENAS_REFS, dict) and os.path.isdir(REFS_DIR):
    for _rlist in CENAS_REFS.values():
        if not isinstance(_rlist, list):
            continue
        for _rname in _rlist:
            _base = os.path.basename(str(_rname or ""))
            if not _base or _base in _seen_refs:
                continue
            _cand = os.path.join(REFS_DIR, _base)
            if os.path.isfile(_cand):
                _seen_refs.add(_base)
                _ref_paths.append(_cand)
if _ref_paths:
    if wait_prompt():
        ensure_ingredients_uploaded(_ref_paths, log)

# =====================================================================
# Maquina de estados por cena (idempotente). O ledger e' a fonte de verdade:
#   (sem entrada)                 -> pode gerar
#   status 'solicitada'           -> clique feito; reconciliar (saldo + topo), nunca gerar as cegas
#   status 'gerada' + edit_id     -> clipe existe; so baixar pelo id
#   md5 + arquivo conferindo      -> pronta; nao faz nada
# Credito so e' gasto em UM ponto: o clique. Antes dele, tudo e' repetivel.
# =====================================================================
for idx in range(START, min(START + QTY, len(CENAS))):
    scene = CENAS[idx]
    if not re.search(r"\b\d+\s*segundos?\b|\b\d+s\b", scene, re.I):
        scene = "Vídeo vertical 9:16 de 8 segundos, enquadramento cinematográfico. " + scene
    dest = os.path.join(OUTDIR, "scene_%02d.mp4" % idx)
    rec = {"cena": idx, "tentativas": []}
    ent = ledger.get(str(idx)) or {}
    conhecidos = set(v.get("edit_id") for v in ledger.values() if v.get("edit_id"))
    new_eid = ""          # edit-id do clipe DESTA cena, quando conhecido
    pode_gerar = True
    parar = ""

    # A) pronta: ledger + arquivo conferem
    if ent.get("md5") and os.path.exists(dest) and _md5(dest) == ent["md5"]:
        log.append("cena %d: pronta (ledger + md5 conferem) -> pula" % idx)
        rec["ok"] = True
        rec["nota"] = "ja no ledger"
        out["cenas"].append(rec)
        continue

    if ent.get("status") == "solicitada":
        # C) clique ja aconteceu numa execucao anterior
        pode_gerar = False
        veredito, new_eid = reconciliar(idx, ent, conhecidos)
        log.append("cena %d: reconciliacao = %s %s" % (idx, veredito, new_eid[:8]))
        if veredito == "livre":
            ledger.pop(str(idx), None); salvar_ledger()
            auditar({"cena": idx, "evento": "liberada", "motivo": "saldo intacto e topo igual"})
            pode_gerar = True
        elif veredito == "gerada":
            ledger[str(idx)] = {"status": "gerada", "edit_id": new_eid,
                                "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
            salvar_ledger()
        else:
            parar = ("cena %d: 'solicitada' sem prova de que gerou ou nao — NAO gerei. "
                     "Confira o Flow a mao (saldo e grade recarregada)." % idx)
    elif len(ent.get("edit_id") or "") >= 30:
        # B) clipe conhecido, arquivo ausente/diferente -> rebaixar pelo id. Nunca gerar.
        pode_gerar = False
        new_eid = ent["edit_id"]
        log.append("cena %d: clipe %s ja existe no Flow -> so baixar" % (idx, new_eid[:8]))
    elif ent:
        pode_gerar = False
        parar = ("cena %d: ledger tem entrada sem edit-id completo e o arquivo nao confere — "
                 "NAO gerei. Corrija o ledger a mao." % idx)
    elif cena_ja_gerada(idx, scene):
        pode_gerar = False
        parar = ("cena %d: o chat do Flow mostra um clipe com este prompt, mas o ledger nao — "
                 "NAO gerei. Ache o clipe (mapa_grid.py), baixe e grave no ledger." % idx)

    if parar:
        rec["erro"] = parar
        log.append("PARANDO: " + parar)
        out["cenas"].append(rec)
        break

    # ---------------- GERAR (unico trecho que gasta credito) ----------------
    if pode_gerar:
        for attempt in range(1, MAX_TRIES + 1):
            # 0) TOPO DA GRADE + SALDO ANTES (pagina recarregada) — sem os dois nao gero as cegas
            eid_antes = top_edit_id()
            cred_antes = ler_creditos()
            if cred_antes is None:
                rec["erro"] = "saldo ilegivel antes de gerar — NAO gerei"
                break
            if cred_inicial is None:
                cred_inicial = cred_antes
            gasto_real = cred_inicial - cred_antes
            if gasto_real > gasto_esperado:
                rec["erro"] = ("ORCAMENTO: gastou %dcr, esperado %dcr — ha geracao duplicada/externa. NAO gerei"
                               % (gasto_real, gasto_esperado))
                break
            if cred_antes < CUSTO:
                rec["erro"] = "saldo insuficiente (%d)" % cred_antes
                break
            log.append("cena %d: saldo antes = %d" % (idx, cred_antes))
            # 1) avatar
            if not insert_avatar(log):
                rec["tentativas"].append({"tentativa": attempt, "erro": "sem chip de avatar"})
                continue
            # 2) fecha popover do '@' antes de abrir '+' dos ingredientes
            close_popover()
            scene_refs = CENAS_REFS.get(str(idx), [])
            for ref_name in scene_refs:
                insert_ingredient(ref_name, log)
            close_popover()
            # 3) prompt
            press_key("End")
            type_text(" " + scene)
            time.sleep(2.5)
            # 4) VALIDA O TEXTO NO CHAT (gate de custo)
            ok_prompt, det = validate_prompt(scene if scene_refs else ("Eu " + scene), log=log)
            rec["tentativas"].append({"tentativa": attempt, "prompt_ok": ok_prompt, "det": det})
            if not ok_prompt:
                continue
            # 5) gera
            gen = js("""(()=>{const b=document.querySelector('flow-generate-icon-button button, .generate-icon-button');
              if(!b) return null; const r=b.getBoundingClientRect(); if(r.width<=0) return null;
              return [r.x+r.width/2, r.y+r.height/2];})()""")
            if not gen:
                continue
            # ---- PONTO SEM VOLTA: grava ANTES do clique. Se morrer entre o registro e o
            # clique, a reconciliacao ve saldo intacto e libera; o inverso (clicar e morrer
            # sem registro) e' o que geraria em dobro.
            ledger[str(idx)] = {"status": "solicitada", "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                                "saldo_antes": cred_antes, "topo_antes": eid_antes}
            salvar_ledger()
            auditar({"cena": idx, "evento": "clique_gerar", "tentativa": attempt,
                     "saldo_antes": cred_antes, "topo_antes": eid_antes})
            click_at_xy(gen[0], gen[1]); time.sleep(9)
            approve_permission(log)
            time.sleep(20)   # deixa o pedido sair antes do 1o reload
            # 6) tile novo: reload completo + edit-id do topo (a contagem trava em 40)
            new_eid = wait_new_top_tile(eid_antes, conhecidos, tries=12, pausa=40, log=log)
            if not new_eid:
                # Sem tile NAO significa sem geracao. O arbitro e' o saldo.
                cred_depois = ler_creditos()
                log.append("cena %d: sem tile; saldo antes=%s depois=%s" % (idx, cred_antes, cred_depois))
                if cred_depois is not None and cred_depois >= cred_antes:
                    # saldo intacto = falha silenciosa de verdade -> retry e' seguro
                    ledger.pop(str(idx), None); salvar_ledger()
                    auditar({"cena": idx, "evento": "falha_silenciosa", "saldo": cred_depois})
                    continue
                # saldo caiu (ou ilegivel): foi cobrado. NUNCA regerar — so esperar mais.
                gasto_esperado += CUSTO
                new_eid = wait_new_top_tile(eid_antes, conhecidos, tries=15, pausa=60, log=log)
                if not new_eid:
                    rec["erro"] = ("geracao COBRADA mas o clipe nao apareceu — NAO regerar. "
                                   "Reexecute o lote: a cena fica 'solicitada' e sera reconciliada.")
                    break
            else:
                gasto_esperado += CUSTO
            # clipe identificado: a partir daqui a cena e' 'gerada' para sempre
            ledger[str(idx)] = {"status": "gerada", "edit_id": new_eid,
                                "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "saldo_antes": cred_antes}
            salvar_ledger()
            auditar({"cena": idx, "evento": "tile", "edit_id": new_eid})
            break
        if not new_eid and not rec.get("erro"):
            rec["erro"] = "nao gerou em %d tentativas (sem cobranca)" % MAX_TRIES

    # ---------------- BAIXAR (gratis, repetivel, sempre pelo edit-id) ----------------
    if new_eid and not rec.get("erro"):
        res = None
        for tent_dl in range(8):
            res = download_by_edit_id(dest, new_eid, log=log)
            if res:
                if tent_dl:
                    rec["nota"] = "baixada na tentativa %d" % (tent_dl + 1)
                break
            time.sleep(15)
        if res:
            rec["ok"] = True
            rec["arquivo"] = res
            ledger[str(idx)] = {"md5": res.get("md5"), "arquivo": os.path.basename(dest),
                                "edit_id": new_eid}
            salvar_ledger()
            auditar({"cena": idx, "evento": "baixada", "edit_id": new_eid, "md5": res.get("md5")})
        else:
            rec["erro"] = ("clipe %s existe mas o download falhou — NAO regerar. "
                           "Reexecute o lote: ele rebaixa pelo edit-id, sem gastar." % new_eid[:8])

    out["cenas"].append(rec)
    os.makedirs(os.path.dirname(OUT_JSON) or ".", exist_ok=True)
    open(OUT_JSON, "w").write(json.dumps(out, ensure_ascii=False, indent=1))
    if not rec.get("ok"):
        log.append("PARANDO: cena %d — %s" % (idx, rec.get("erro", "falhou")))
        break

os.makedirs(os.path.dirname(OUT_JSON) or ".", exist_ok=True)
open(OUT_JSON, "w").write(json.dumps(out, ensure_ascii=False, indent=1))
print("WROTE")
