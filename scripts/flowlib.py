"""Helpers compartilhados para automação do Google Flow via browser-harness.

Uso: no script que chama, executar `exec(open("/caminho/flowlib.py").read())`.
"""
import time, json

import os as _os

STUDIO_DIR = _os.environ.get("STUDIO_DIR", _os.getcwd())


def _load_studio_env(studio_dir):
    """Carrega variáveis de STUDIO_DIR/.env para os.environ (sem sobrescrever já definidas)."""
    env_path = _os.path.join(studio_dir, ".env")
    if not _os.path.isfile(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as _f:
        for _raw in _f:
            _line = _raw.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            if _line.startswith("export "):
                _line = _line[7:].strip()
            _k, _v = _line.split("=", 1)
            _k = _k.strip()
            _v = _v.strip()
            if len(_v) >= 2 and _v[0] == _v[-1] and _v[0] in ('"', "'"):
                _v = _v[1:-1]
            if _k:
                _os.environ.setdefault(_k, _v)


_load_studio_env(STUDIO_DIR)

# Conta/slot Google no Chrome (0 = conta padrão, 1 = segunda conta, etc.).
# Cada conta tem seus PROPRIOS projetos no Flow — projeto nao e compartilhado.
AUTHUSER = _os.environ.get("AUTHUSER", "0")
PROJECT_ID = _os.environ.get("PROJECT_ID", "")
FLOW_OUT_JSON = _os.environ.get("FLOW_OUT_JSON", "/tmp/flow_out.json")

if not PROJECT_ID:
    _err_msg = "Defina PROJECT_ID no arquivo .env com o código da URL do seu projeto no Google Flow"
    try:
        with open(FLOW_OUT_JSON, "w", encoding="utf-8") as _out:
            json.dump({"ok": False, "erro": _err_msg}, _out, ensure_ascii=False)
    except Exception:
        pass
    raise RuntimeError(_err_msg)


def _flow_url():
    base = "https://flow.google.com"
    if AUTHUSER not in ("", "0"):
        base += "/u/%s" % AUTHUSER
    return base + "/project/" + PROJECT_ID


PROJ_URL = _flow_url()


def jstr(expr):
    """Roda JS que devolve JSON e parseia em Python (js() às vezes devolve dict vazio)."""
    v = js("(()=>{try{return JSON.stringify(" + expr + ");}catch(e){return 'null';}})()")
    if isinstance(v, dict):
        v = v.get("value", "")
    try:
        return json.loads(str(v))
    except Exception:
        return ""


def num(expr):
    try:
        return int(jstr(expr))
    except Exception:
        return 0


def tile_count():
    return num("document.querySelectorAll('flow-video-tile').length")


def chip_count():
    """Chip de avatar/likeness presente no prompt do chat do agente."""
    return num("document.querySelectorAll('flow-creative-agent-prompt-box .mention-chip').length")


def click_text(txt, exact=False, wait=2.0, log=None):
    """Clica num botão/option pelo texto exato ou prefixo. Nunca por coordenada fixa."""
    code = (
        "(() => { const es=[...document.querySelectorAll("
        "'button,[role=option],[role=menuitem],mat-option,mat-list-item,[role=tab],span,label'"
        ")].filter(e=>{ const t=(e.innerText||'').replace(/\\s+/g,' ').trim();"
        " const ok = " + ("t===" + json.dumps(txt) if exact else "t.startsWith(" + json.dumps(txt) + ")")
        + "; return ok && e.getBoundingClientRect().width>0 && e.getBoundingClientRect().height>0; });"
        " if(!es.length) return null; const r=es[0].getBoundingClientRect();"
        " return [r.x+r.width/2, r.y+r.height/2]; })()"
    )
    r = js(code)
    if not r:
        if log is not None:
            log.append("MISS: " + txt)
        return False
    click_at_xy(r[0], r[1])
    if log is not None:
        log.append("OK: %s" % txt)
    time.sleep(wait)
    return True


def click_aria(prefix, exact=False, wait=2.0, log=None):
    """Clica por aria-label (prefixo). Essencial p/ não errar 'Baixar' vs 'Lixeira'."""
    code = (
        "(() => { const e=[...document.querySelectorAll('button,[role=button]')].find(x=>{"
        " const a=x.getAttribute('aria-label')||'';"
        " const ok = " + ("a===" + json.dumps(prefix) if exact else "a.indexOf(" + json.dumps(prefix) + ")===0")
        + "; return ok && x.getBoundingClientRect().width>0; });"
        " if(!e) return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; })()"
    )
    r = js(code)
    if not r:
        if log is not None:
            log.append("MISS-aria: " + prefix)
        return False
    click_at_xy(r[0], r[1])
    if log is not None:
        log.append("OK-aria: %s" % prefix)
    time.sleep(wait)
    return True


def wait_prompt(timeout=45):
    """Abre o projeto e espera o prompt do chat do agente ficar clicável."""
    cdp("Page.navigate", url=PROJ_URL)
    time.sleep(6)
    wait_for_load()
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = js("""(()=>{const e=document.querySelector('flow-creative-agent-prompt-box .ProseMirror');
          if(!e) return null; const b=e.getBoundingClientRect();
          if(b.width<=0||b.height<=0) return null; return [b.x+b.width/2, b.y+b.height/2];})()""")
        if r:
            return r
        time.sleep(1.5)
    return None


def insert_avatar(log=None):
    """Insere o likeness @me no prompt. Retorna True só se o chip aparecer.

    Caminho robusto: digitar '@' -> aba 'Avatares' -> botão 'Eu'.
    (O atalho 'Eu Avatar' erra o alvo às vezes e não insere nada.)
    """
    pr = wait_prompt()
    if not pr:
        if log is not None:
            log.append("FALHA: prompt nao encontrado")
        return False
    click_at_xy(pr[0], pr[1])
    time.sleep(1.2)
    type_text("@")
    time.sleep(3)

    tab = js("""(()=>{const it=[...document.querySelectorAll('mat-list-item,[role=listitem],button,span')].filter(e=>{
        const t=(e.innerText||'').trim();
        return (t==='face Avatares'||t==='Avatares') && e.getBoundingClientRect().width>0;});
      if(!it.length) return null; const b=it[0].getBoundingClientRect(); return [b.x+b.width/2,b.y+b.height/2];})()""")
    if tab:
        click_at_xy(tab[0], tab[1])
        time.sleep(2)
    else:
        # fallback: botão direto "Eu Avatar"
        eu = js("""(()=>{const b=[...document.querySelectorAll('button')].find(e=>{
            const t=(e.innerText||'').replace(/\\s+/g,' ').trim();
            return t.indexOf('Eu Avatar')>=0 && e.getBoundingClientRect().width>0;});
          if(!b) return null; const q=b.getBoundingClientRect(); return [q.x+q.width/2,q.y+q.height/2];})()""")
        if eu:
            click_at_xy(eu[0], eu[1])
            time.sleep(2)

    if chip_count() >= 1:
        if log is not None:
            log.append("OK: chip de avatar inserido")
        return True
    # segunda tentativa: botão "Eu" direto
    eu2 = js("""(()=>{const b=[...document.querySelectorAll('button')].find(e=>{
        const t=(e.innerText||'').replace(/\\s+/g,' ').trim();
        return (t==='Eu'||t==='Eu Avatar') && e.getBoundingClientRect().width>0;});
      if(!b) return null; const q=b.getBoundingClientRect(); return [q.x+q.width/2,q.y+q.height/2];})()""")
    if eu2:
        click_at_xy(eu2[0], eu2[1])
        time.sleep(2)
    ok = chip_count() >= 1
    if log is not None:
        log.append(("OK: " if ok else "FALHA: ") + "chip de avatar (chips=%d)" % chip_count())
    return ok


def ensure_ingredients_uploaded(file_paths, log=None):
    """Garante que todas as fotos locais em file_paths estejam carregadas no projeto do Flow.

    Abre o menu '+' uma vez, checa os itens ja presentes no .cdk-overlay-pane e
    envia apenas os arquivos ausentes via CDP DOM.setFileInputFiles.
    """
    valid_paths = []
    seen = set()
    for p in (file_paths or []):
        if not p or not _os.path.isfile(p):
            continue
        ap = _os.path.abspath(p)
        bn = _os.path.basename(ap).lower()
        if bn in seen:
            continue
        seen.add(bn)
        valid_paths.append(ap)
    if not valid_paths:
        return True

    b = js("""(()=>{
      const e=[...document.querySelectorAll('button,[role=button]')].find(x=>
        /Adicionar ingredientes|Add ingredients/i.test(x.getAttribute('aria-label')||'') && x.getBoundingClientRect().width>0);
      if(!e) return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];
    })()""")
    if not b:
        if log is not None:
            log.append("WARN: botao '+' de ingredientes nao encontrado para upload")
        return False

    click_at_xy(b[0], b[1]); time.sleep(2.2)
    existing = jstr("""[...document.querySelectorAll('.cdk-overlay-pane button, .cdk-overlay-pane [role=menuitem], .cdk-overlay-pane [role=button], .cdk-overlay-pane span')].map(x=>(x.innerText||'').replace(/\\s+/g,' ').trim().toLowerCase()).filter(Boolean)""")
    if not isinstance(existing, list):
        existing = []
    existing_blob = "\n".join(str(x) for x in existing)

    missing_paths = [
        p for p in valid_paths
        if _os.path.basename(p).lower() not in existing_blob
    ]
    if not missing_paths:
        press_key("Escape"); time.sleep(1)
        if log is not None:
            log.append("OK: ingredientes ja carregados no Flow (%d)" % len(valid_paths))
        return True

    uploaded = False
    try:
        cdp("Page.setInterceptFileChooserDialog", enabled=True)
        up = js("""(()=>{
          const e=[...document.querySelectorAll('.cdk-overlay-pane button, .cdk-overlay-pane [role=menuitem], .cdk-overlay-pane [role=button]')].find(x=>
            /Carregar|Upload|Fazer upload/i.test((x.innerText||'') + ' ' + (x.getAttribute('aria-label')||'')) && x.getBoundingClientRect().width>0);
          if(!e) return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];
        })()""")
        if up:
            click_at_xy(up[0], up[1]); time.sleep(1.5)
        doc = cdp("DOM.getDocument", depth=-1)
        root_id = (doc.get("root") or {}).get("nodeId") if isinstance(doc, dict) else None
        node_ids = []
        if root_id:
            q = cdp("DOM.querySelectorAll", nodeId=root_id, selector='input[type="file"]')
            node_ids = (q.get("nodeIds") or []) if isinstance(q, dict) else []
        if node_ids:
            cdp("DOM.setFileInputFiles", nodeId=node_ids[-1], files=missing_paths)
            time.sleep(6)
            uploaded = True
            if log is not None:
                log.append("OK: ingredientes enviados ao Flow: " + ", ".join(_os.path.basename(p) for p in missing_paths))
        else:
            if log is not None:
                log.append("WARN: input[type=file] nao encontrado para upload de ingredientes")
    finally:
        try:
            cdp("Page.setInterceptFileChooserDialog", enabled=False)
        except Exception:
            pass
        press_key("Escape"); time.sleep(1)
    return uploaded


def insert_ingredient(name, log=None):
    """Anexa uma imagem/ingrediente ja carregada no projeto via botao '+' do chat."""
    before = chip_count()
    b = js("""(()=>{
      const e=[...document.querySelectorAll('button,[role=button]')].find(x=>
        /Adicionar ingredientes|Add ingredients/i.test(x.getAttribute('aria-label')||'') && x.getBoundingClientRect().width>0);
      if(!e) return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];
    })()""")
    if not b:
        if log is not None:
            log.append("WARN: botao '+' de ingredientes nao encontrado para " + name)
        return False
    click_at_xy(b[0], b[1]); time.sleep(2.2)
    target = js(
        "(()=>{const q=" + json.dumps(name.lower()) + ";"
        "const e=[...document.querySelectorAll('.cdk-overlay-pane button, .cdk-overlay-pane [role=menuitem], .cdk-overlay-pane [role=button]')].find(x=>{"
        " const t=(x.innerText||'').replace(/\\s+/g,' ').trim().toLowerCase();"
        " return t.indexOf(q)>=0 && x.getBoundingClientRect().width>0;});"
        "if(!e) return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];})()"
    )
    if not target:
        press_key("Escape"); time.sleep(1)
        if log is not None:
            log.append("WARN: ingrediente nao encontrado no menu: " + name)
        return False
    click_at_xy(target[0], target[1]); time.sleep(1.8)
    if chip_count() <= before:
        add_btn = js("""(()=>{
          const e=[...document.querySelectorAll('.cdk-overlay-pane button, .cdk-overlay-pane [role=button]')].find(x=>
            /Adicionar ao comando|Add to prompt/i.test(x.innerText||'') && x.getBoundingClientRect().width>0);
          if(!e) return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];
        })()""")
        if add_btn:
            click_at_xy(add_btn[0], add_btn[1]); time.sleep(1.8)
    press_key("Escape"); time.sleep(1)
    ok = chip_count() > before
    if log is not None:
        log.append(("OK: ingrediente anexado (%s)" if ok else "WARN: ingrediente nao anexado (%s)") % name)
    return ok


def close_popover():
    """Fecha o popover de elementos. Sem isso o clique em 'Iniciar geração' some atrás dele."""
    press_key("Escape")
    time.sleep(1.2)
    closed = not jstr("!!document.querySelector('flow-add-menu-popover-content')")
    return bool(closed)


def norm_text(s):
    """Normaliza para comparar (minúsculas, sem acento, sem pontuação, espaços colapsados)."""
    import unicodedata, re
    if not isinstance(s, str):
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def prompt_text():
    """Texto completo que está de fato no prompt do chat (inclui o chip de avatar)."""
    return str(jstr("""(function(){
      const pm=document.querySelector('flow-creative-agent-prompt-box .ProseMirror');
      return pm ? pm.innerText : '';})()""") or "")


def validate_prompt(expected, log=None, min_ratio=0.90):
    """Confere que o texto inserido no chat bate com o esperado.

    Devolve (ok, detalhe). Compara normalizado e também exige que os
    primeiros N caracteres apareçam (protege contra digitação cortada).
    """
    actual = prompt_text()
    if not actual:
        if log is not None:
            log.append("FALHA: prompt vazio no chat")
        return False, {"motivo": "prompt vazio"}
    if norm_text(actual) == norm_text(expected):
        if log is not None:
            log.append("OK: prompt confere exatamente (%d chars)" % len(actual))
        return True, {"chars": len(actual), "exato": True}

    na, ne = norm_text(actual), norm_text(expected)
    if not na:
        if log is not None:
            log.append("FALHA: prompt normalizado vazio")
        return False, {"motivo": "normalizado vazio", "actual": actual[:120]}

    # o texto esperado inclui o chip "Eu" no inicio; compara a partir do 1o termo real
    n_words = ne.split()
    probe = " ".join(n_words[:12])
    starts_ok = na.startswith(probe) or probe in na
    # razao de sobreposicao de tokens
    set_a, set_e = set(na.split()), set(ne.split())
    inter = len(set_a & set_e)
    ratio = inter / max(1, len(set_e))

    if starts_ok and ratio >= min_ratio:
        if log is not None:
            log.append("OK: prompt confere (%.0f%% dos termos, comeca certo)" % (ratio * 100))
        return True, {"chars": len(actual), "ratio": round(ratio, 3), "exato": False}

    if log is not None:
        log.append("FALHA: prompt diverge (comeca_certo=%s, sobreposicao=%.0f%%)" % (starts_ok, ratio * 100))
        log.append("   esperado: " + ne[:110])
        log.append("   no chat : " + na[:110])
    return False, {"motivo": "divergencia", "ratio": round(ratio, 3),
                   "comeca_certo": starts_ok,
                   "esperado": ne[:200], "no_chat": na[:200]}


def approve_permission(log=None, tries=5):
    """Aprova o pedido de permissão do agente, se aparecer."""
    for _ in range(tries):
        praw = jstr("""(function(){
          const els=[...document.querySelectorAll('flow-permission-message')]
            .filter(function(e){var b=e.getBoundingClientRect(); return b.height>0 && b.y>0 && b.y<740;});
          if(!els.length) return null;
          const last=els[els.length-1];
          const opts=[...last.querySelectorAll('[role=radio]')].map(function(o){
            var b=o.getBoundingClientRect();
            return [o.getAttribute('aria-label'), b.x+b.width/2, b.y+b.height/2];});
          return {text:(last.innerText||'').replace(/\\s+/g,' ').slice(0,110), opts:opts};})()""")
        if isinstance(praw, dict) and praw.get("opts"):
            for a in praw["opts"]:
                if a[0] == "Aprovar":
                    click_at_xy(a[1], a[2])
                    if log is not None:
                        log.append("OK: aprovado (" + str(praw.get("text")) + ")")
                    time.sleep(4)
                    return True
        time.sleep(4)
    if log is not None:
        log.append("sem pedido de permissao (aprovacao automatica)")
    return False


def ler_creditos():
    """Saldo de creditos do Flow (int), lido do painel da conta. None = nao conseguiu ler.

    E' o UNICO sinal confiavel de que uma geracao foi cobrada: tile pode demorar,
    a grade reordena, o chat virtualiza. Saldo caiu -> gerou -> NUNCA regerar."""
    val = None
    for _ in range(2):
        try:
            jstr("""(function(){
              const b=[...document.querySelectorAll('[role=button],button')].find(e=>
                /Detalhes da conta|Conta (do )?Google|Google Account/i.test(e.getAttribute('aria-label')||''));
              if(!b) return 'no btn'; b.click(); return 'clicked';})()""")
            time.sleep(3)
            raw = jstr("""(function(){
              const p=[...document.querySelectorAll('.cdk-overlay-pane, [role=menu], [class*=account-panel]')];
              const raw=p.map(x=>x.innerText||'').join(' | ');
              const m=raw.match(/(\\d[\\d.\\s\\u00a0]*)\\s*(?:créditos? do Google Flow|Google Flow credits?)/i);
              return m?m[1].replace(/\\D+/g,''):'';})()""")
            press_key("Escape"); time.sleep(1)
            digits = "".join(c for c in str(raw or "") if c.isdigit())
            if digits:
                val = int(digits)
                break
        except Exception:
            pass
        time.sleep(2)
    return val


def top_edit_id():
    """edit-id do tile mais recente, SEMPRE apos recarregar a pagina inteira.

    Por que recarregar: a atualizacao automatica do Flow engana — clipe pronto pode
    nao aparecer sem reload. Por que edit-id e nao contagem: a grade TRAVA em 40
    tiles; a partir dai `tile_count() > before` nunca e' verdade e o lote regerava
    a cena (10/12/2026: cena 2 do ep.04 gerada 2x, 24cr perdidos)."""
    cdp("Page.navigate", url=PROJ_URL)
    time.sleep(7); wait_for_load(); time.sleep(4)
    t0 = js("""(()=>{const t=document.querySelector('flow-video-tile'); if(!t) return null;
      const b=t.getBoundingClientRect(); return [b.x+b.width/2, b.y+b.height/2];})()""")
    if not t0:
        return ""
    click_at_xy(t0[0], t0[1]); time.sleep(6)
    url = str(page_info().get("url"))
    eid = url.split("/edit/")[-1].split("?")[0] if "/edit/" in url else ""
    cdp("Page.navigate", url=PROJ_URL)
    time.sleep(6); wait_for_load(); time.sleep(3)
    return eid


def wait_new_top_tile(before_eid, conhecidos=(), tries=12, pausa=40, log=None):
    """Espera um tile NOVO no topo (edit-id diferente do anterior e de todo o ledger).
    Recarrega a pagina a cada checagem. Devolve o edit-id novo, ou '' se nao veio."""
    for i in range(tries):
        time.sleep(pausa)
        eid = top_edit_id()
        if eid and eid != before_eid and eid not in conhecidos:
            if log is not None:
                log.append("OK: tile novo no topo (edit-id %s, checagem %d)" % (eid[:8], i + 1))
            return eid
    if log is not None:
        log.append("FALHA: topo continua %s apos %d reloads" % (str(before_eid)[:8], tries))
    return ""


def wait_new_tile(before, tries=50, log=None):
    """Espera aparecer um tile novo. Falha silenciosa: nao ha erro visivel."""
    for _ in range(tries):
        if tile_count() > before:
            if log is not None:
                log.append("OK: tile novo (%d)" % tile_count())
            return True
        time.sleep(6)
    if log is not None:
        log.append("FALHA: nenhum tile novo (tiles=%d)" % tile_count())
    return False


def _baixar_do_editor(dest, edit_id, before, log=None):
    """Com o editor do clipe ABERTO: Baixar midia -> 720p -> move de ~/Downloads para dest."""
    import shutil, subprocess, glob, os
    dl = os.path.expanduser("~/Downloads")
    b = js("""(()=>{const e=[...document.querySelectorAll('button,[role=button]')].find(function(x){
        var a=x.getAttribute('aria-label')||''; var t=(x.innerText||'').trim();
        return (/^(Baixar m|Transferir|Download|Descargar)/i.test(a) || t==='download') && x.getBoundingClientRect().width>0;});
      if(!e) return null; const q=e.getBoundingClientRect(); return [q.x+q.width/2,q.y+q.height/2];})()""")
    if not b:
        if log is not None:
            log.append("FALHA: botao 'Baixar midia' nao encontrado")
        return None
    click_at_xy(b[0], b[1]); time.sleep(3)
    m = js("""(()=>{
      const span = [...document.querySelectorAll('.cdk-overlay-pane span, .cdk-overlay-pane div, .cdk-overlay-pane button')].find(e => {
        return (e.innerText||'').trim() === '720p' && e.getBoundingClientRect().width > 0;
      });
      if (!span) {
        const fallback = [...document.querySelectorAll('.cdk-overlay-pane *')].find(e => {
          const t = (e.innerText||'').trim();
          return t.startsWith('720p') && e.getBoundingClientRect().width > 0 && e.children.length <= 2;
        });
        if (!fallback) return null;
        const fb = fallback.getBoundingClientRect();
        return [fb.x + fb.width/2, fb.y + fb.height/2];
      }
      const b = span.getBoundingClientRect();
      return [b.x + b.width/2, b.y + b.height/2];
    })()""")
    if not m:
        if log is not None:
            log.append("FALHA: opcao 720p nao encontrada")
        return None
    click_at_xy(m[0], m[1]); time.sleep(4)

    for _ in range(25):
        new = list(set(glob.glob(dl + "/*.mp4")) - before)
        if new:
            shutil.move(new[0], dest)
            md5 = subprocess.run(["md5", "-q", dest], capture_output=True, text=True).stdout.strip()
            if log is not None:
                log.append("OK: baixado %s (md5 %s, edit-id %s)" % (dest, md5[:8], edit_id[:8]))
            return {"path": dest, "md5": md5, "edit_id": edit_id}
        time.sleep(3)
    if log is not None:
        log.append("FALHA: arquivo nao apareceu em Downloads")
    return None


def download_by_edit_id(dest, edit_id, log=None):
    """Baixa UM clipe especifico abrindo a URL do editor dele (/edit/<id>).

    E' o download idempotente: nao depende da ordem da grade nem de 'primeiro tile'.
    Use sempre que o edit-id for conhecido (ledger)."""
    import glob, os
    dl = os.path.expanduser("~/Downloads")
    before = set(glob.glob(dl + "/*.mp4"))
    cdp("Page.navigate", url=PROJ_URL + "/edit/" + edit_id)
    time.sleep(8); wait_for_load(); time.sleep(4)
    url = str(page_info().get("url"))
    if ("/edit/" + edit_id) not in url:
        if log is not None:
            log.append("FALHA: editor de %s nao abriu (url=%s)" % (edit_id[:8], url[-60:]))
        return None
    return _baixar_do_editor(dest, edit_id, before, log)


def download_first_tile(dest, log=None, expected_edit_id=None, must_edit_id=None, tile_index=0):
    """Baixa o tile mais recente da grade (o primeiro) e valida o edit-id/md5."""
    import shutil, subprocess, glob, os
    dl = os.path.expanduser("~/Downloads")
    before = set(glob.glob(dl + "/*.mp4"))
    cdp("Page.navigate", url=PROJ_URL)
    time.sleep(7); wait_for_load(); time.sleep(4)

    t0 = js("""(()=>{const t=document.querySelectorAll('flow-video-tile')[%d]; if(!t) return null;
      t.scrollIntoView({block:'center'});
      const b=t.getBoundingClientRect(); return [b.x+b.width/2, b.y+b.height/2];})()""" % int(tile_index))
    if not t0:
        if log is not None:
            log.append("FALHA: nenhum tile na grade")
        return None
    click_at_xy(t0[0], t0[1]); time.sleep(7)
    url = str(page_info().get("url"))
    edit_id = url.split("/edit/")[-1] if "/edit/" in url else ""
    edit_id = edit_id.split("?")[0]
    if expected_edit_id and edit_id == expected_edit_id:
        if log is not None:
            log.append("FALHA: tile e' o mesmo (edit-id igual) -- clipe NAO foi gerado")
        return None
    if must_edit_id and edit_id != must_edit_id:
        if log is not None:
            log.append("FALHA: topo e' %s, esperado %s -- nao baixo clipe de outra cena"
                       % (edit_id[:8], must_edit_id[:8]))
        return None

    return _baixar_do_editor(dest, edit_id, before, log)
