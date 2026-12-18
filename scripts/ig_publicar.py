"""Publica um Reel no Instagram (via IG_HANDLE) no Chrome PRINCIPAL (ja logado).

Notas operacionais:
  - a sessao atual do Chrome principal (perfil Default) ja esta logada; nao
    importa cookies — so navega e confere a sidebar.
  - o botao "Novo post" da sidebar e <svg aria-label="Novo post">, nao um botao.
  - o composer abre como TARGET/ABA NOVO (ou modal na mesma aba) -> e preciso
    pegar o target que NAO existia antes do clique.
  - o <input type=file> vive nesse target -> DOM.setFileInputFiles no nodeId.
  - o popup "Ativar notificacoes" bloqueia o menu Criar -> fechar antes.

Uso (.env ou variáveis de ambiente):
    VIDEO=/caminho/video-final.mp4 LEGENDA=/caminho/legenda.txt \
    IG_HANDLE=seu_perfil \
    BU_CDP_URL=http://127.0.0.1:9222 BU_NAME=ig-studio \
    browser-harness < scripts/ig_publicar.py

    DRY_RUN=1 (padrão obrigatório) -> para ANTES de clicar em Compartilhar
    DRY_RUN=0 -> executa a publicação final
"""
import json
import os
import subprocess
import time


def _load_dotenv():
    for base in [os.getcwd(), os.path.dirname(os.getcwd())]:
        env_path = os.path.join(base, ".env")
        if os.path.isfile(env_path):
            with open(env_path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k:
                        os.environ.setdefault(k, v)
            break


_load_dotenv()

VIDEO = os.environ.get("VIDEO", "")
LEGENDA_FILE = os.environ.get("LEGENDA", "")
DRY_RUN = os.environ.get("DRY_RUN", "1") != "0"
IG_HANDLE = os.environ.get("IG_HANDLE", "").lstrip("@").strip()

out = {"dry_run": DRY_RUN, "passos": []}
LOG = out["passos"]


def passo(nome, valor=None):
    LOG.append({nome: valor})
    print("[%s] %s" % (
        "DRY" if DRY_RUN else "RUN",
        json.dumps({nome: valor}, ensure_ascii=False)[:150],
    ))


def salvar(e=None):
    if e:
        out["erro"] = str(e)
    with open("/tmp/ig_publicar_out.json", "w", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False, indent=1))


def targets():
    t = cdp("Target.getTargets")
    return {x["targetId"]: x for x in t.get("targetInfos", []) if x.get("type") == "page"}


def fechar_abas_extras(manter=None):
    ts = targets()
    for tid in list(ts):
        if manter and tid == manter:
            continue
        try:
            cdp("Target.closeTarget", targetId=tid)
        except Exception:
            pass
    time.sleep(2)


def entrar():
    """Chrome principal: sessao ja esta logada, so navega e confere a conta."""
    new_tab("https://www.instagram.com/")
    time.sleep(7); wait_for_load(); time.sleep(2)
    alt = js("""(() => {const i=document.querySelector('img[alt*="perfil de"]');
                  return i?i.alt:'sem avatar';})()""")
    return str(alt)


if not IG_HANDLE:
    salvar("IG_HANDLE nao configurado no ambiente ou .env")
    raise SystemExit(1)

# ---------- 1. sessao ----------
alt = entrar()
passo("conta_sidebar", alt)
if IG_HANDLE not in alt:
    salvar("sessao atual nao e @%s (sidebar: %s) - logue a conta certa no Chrome principal"
           % (IG_HANDLE, alt))
    raise SystemExit(2)

# ---------- 2. gate do arquivo ----------
if not VIDEO or not os.path.exists(VIDEO):
    salvar("video nao existe: %s" % VIDEO); raise SystemExit(1)
d = subprocess.run(
    ["ffprobe", "-v", "error", "-select_streams", "v:0",
     "-show_entries", "stream=width,height", "-of", "csv=p=0", VIDEO],
    capture_output=True, text=True,
).stdout.strip()
passo("video", {"arquivo": os.path.basename(VIDEO), "dim": d})
if d != "720,1280":
    salvar("video nao e 720x1280: %s" % d); raise SystemExit(1)

if LEGENDA_FILE and os.path.exists(LEGENDA_FILE):
    with open(LEGENDA_FILE, encoding="utf-8") as _lf:
        LEGENDA = _lf.read().rstrip("\n")
else:
    LEGENDA = ""
if not LEGENDA:
    salvar("legenda vazia"); raise SystemExit(1)
passo("legenda", "%d chars / %d linhas" % (len(LEGENDA), len(LEGENDA.split("\n"))))

try:
    # ---------- 3. fecha popups ----------
    for _ in range(3):
        x = js("""(() => {
          const b=[...document.querySelectorAll('div[role=dialog] button, div[role=dialog] div[role=button]')]
            .find(e=>e.getBoundingClientRect().width>0 && e.getBoundingClientRect().height>0);
          if(!b) return null; const r=b.getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2];})()""")
        if not isinstance(x, list):
            break
        click_at_xy(x[0], x[1]); time.sleep(2)

    # ---------- 4. Novo post -> Postar ----------
    novo = js("""(() => {
      const a=[...document.querySelectorAll('svg[aria-label]')].find(e=>
        /^Novo post$/i.test(e.getAttribute('aria-label')||'') && e.getBoundingClientRect().width>0);
      if(!a) return null; const al=a.closest('a,div[role=button],button')||a;
      const r=al.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];})()""")
    passo("botao_novo_post", novo)
    if not isinstance(novo, list):
        salvar("botao 'Novo post' nao encontrado"); raise SystemExit(3)
    click_at_xy(novo[0], novo[1]); time.sleep(3)

    postar = js("""(() => {
      const e=[...document.querySelectorAll('div[role=button],button,span,a')].find(x=>{
        const t=(x.innerText||'').trim();
        return /^Postar$/i.test(t) && x.getBoundingClientRect().width>0
               && x.getBoundingClientRect().height>0;});
      if(!e) return null; const r=e.getBoundingClientRect();
      return [r.x+r.width/2, r.y+r.height/2];})()""")
    passo("menu_postar", postar)
    if not isinstance(postar, list):
        salvar("item 'Postar' nao apareceu no menu Criar"); raise SystemExit(3)

    antes = set(targets().keys())
    click_at_xy(postar[0], postar[1]); time.sleep(6)

    # ---------- 5. acha o composer (pode ser aba nova OU modal na mesma aba) ----------
    novo_tid = None
    for _ in range(20):
        novos = [t for t in targets() if t not in antes]
        if novos:
            novo_tid = novos[0]
            break
        # modal na mesma aba: o titulo vira "Criar novo post" e/ou aparece o input
        if js("""(()=> !!document.querySelector('input[type=file]')
                    || /Criar novo post/i.test(document.title))()"""):
            novo_tid = "MESMA"
            break
        time.sleep(1.5)
    passo("composer", novo_tid)
    if not novo_tid:
        salvar("composer nao abriu depois de 'Postar'"); raise SystemExit(4)

    if novo_tid != "MESMA":
        switch_tab(novo_tid)
    wait_for_load(); time.sleep(3)
    try:
        cdp("Page.bringToFront")      # aba em background: React ignora upload e player
    except Exception:
        pass
    time.sleep(1)

    # ---------- 6. anexa o video ----------
    # ARMADILHA: nodeId do DOM e POR DOCUMENTO. Se resolvido antes de o modal
    # terminar de montar, `DOM.setFileInputFiles` recebe nodeId stale e a sessao
    # CDP cai ("no close frame received or sent"). Por isso: esperar o input
    # existir, e resolver o node na hora, sempre via DOM.getDocument novo.
    def modal_avancou():
        # SO dentro do dialog do composer: um Reel tocando no feed atras do modal tem
        # <video> com videoWidth>0 e dava falso "upload aceito".
        return bool(js("""(()=>{
          const ds=[...document.querySelectorAll('[role=dialog]')];
          if (!ds.length) return false;
          const t=ds.map(d=>d.innerText||'').join(' ');
          if (/Selecionar do computador|Select from computer/i.test(t)) return false;
          if (/Cortar|Recortar|Crop/i.test(t)) return true;
          if (ds.some(d=>[...d.querySelectorAll('[aria-label]')].some(x=>
              /Selecionar corte/i.test(x.getAttribute('aria-label')||'')))) return true;
          return ds.some(d=>[...d.querySelectorAll('video')].some(v => v.videoWidth > 0));
        })()"""))

    def arquivo_no_input():
        return js("""(()=>{const i=document.querySelector('input[type=file]');
                         return i&&i.files&&i.files.length? i.files[0].name+' / '+i.files[0].size : -1})()""")

    def dispara_change():
        js("""(()=>{const i=document.querySelector('input[type=file]');
                  if(!i) return 0;
                  i.dispatchEvent(new Event('input',{bubbles:true}));
                  i.dispatchEvent(new Event('change',{bubbles:true}));
                  return 1})()""")

    for rodada in range(3):
        nid = None
        try:
            doc = cdp("DOM.getDocument", depth=1)
            q = cdp("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="input[type=file]")
            nid = (q or {}).get("nodeId")
        except Exception as e:
            out["dom_erro"] = str(e)[:100]
        if not nid:
            time.sleep(2); continue
        passo("file_input_node_r%d" % rodada, nid)
        cdp("DOM.setFileInputFiles", files=[VIDEO], nodeId=nid)
        time.sleep(3)
        passo("arquivo_r%d" % rodada, arquivo_no_input())

        for espera in range(45):
            if espera == 6 and js("""(()=>/Selecionar do computador|Select from computer/i.test(
                  [...document.querySelectorAll('[role=dialog]')].map(d=>d.innerText||'').join(' ')))()"""):
                passo("react_ignorou_r%d" % rodada, True)
                break
            if modal_avancou():
                passo("modal_avancou", "r%d apos %ds" % (rodada, espera * 2))
                break
            time.sleep(2)
        if modal_avancou():
            break
        dispara_change()
        passo("change_disparado_r%d" % rodada, True)
        for espera in range(20):
            time.sleep(2)
            if modal_avancou():
                passo("modal_avancou", "apos change r%d (+%ds)" % (rodada, espera * 2))
                break
        if modal_avancou():
            break

    if not modal_avancou():
        out["tela"] = js("(document.body.innerText||'').replace(/\\s+/g,' ').slice(0,300)")
        salvar("upload nao foi aceito pelo composer"); raise SystemExit(4)

    # ---------- 7. passo Cortar -> abrir "Selecionar corte" -> escolher 9:16 ----------
    def acha_916():
        return js("""(() => {
          const r=[...document.querySelectorAll('div,span,button,label')].find(e=>{
            const s=(e.innerText||'').trim();
            return s==='9:16' && e.getBoundingClientRect().width>0;});
          if(!r) return null;
          const b=r.getBoundingClientRect();
          return JSON.stringify([Math.round(b.x+b.width/2), Math.round(b.y+b.height/2)]);})()""")

    cortou = None
    for _ in range(40):
        time.sleep(3)
        tela = js("(document.body.innerText||'')")
        if not (isinstance(tela, str) and ("Cortar" in tela or "Recortar" in tela or "Crop" in tela)):
            continue
        cortou = acha_916()
        if cortou:
            break
        sel = js("""(() => {const e=[...document.querySelectorAll('[aria-label]')].find(x=>
          /^Selecionar corte$/i.test(x.getAttribute('aria-label')||'') && e.getBoundingClientRect().width>0);
          if(!e) return null; const r=e.getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2];})()""")
        if isinstance(sel, list):
            click_at_xy(sel[0], sel[1]); time.sleep(3)
            cortou = acha_916()
            if cortou:
                break
    passo("passo_cortar", cortou)
    if not cortou:
        out["tela"] = js("(document.body.innerText||'').replace(/\\s+/g,' ').slice(0,400)")
        salvar("nao achei a opcao 9:16 no passo Cortar"); raise SystemExit(4)
    pronto = cortou

    xy = json.loads(pronto)
    click_at_xy(xy[0], xy[1]); time.sleep(2)
    passo("9_16_clicado", True)

    # ---------- 8. Avancar ----------
    for n2 in range(4):
        av = js("""(() => {
          const e=[...document.querySelectorAll('div[role=button],button')].find(x=>{
            const t=(x.innerText||'').trim();
            return /^(Avan[çc]ar|Next)$/i.test(t) && x.getBoundingClientRect().width>0
                   && !x.getAttribute('aria-disabled');});
          if(!e) return null; const r=e.getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2];})()""")
        if not isinstance(av, list):
            break
        click_at_xy(av[0], av[1]); time.sleep(7)
        passo("avancar_%d" % (n2 + 1), True)
        if js("""(()=>!!document.querySelector('[contenteditable=true]'))()"""):
            break
    time.sleep(2)

    # ---------- 9. legenda ----------
    def cdp_r(metodo, **kw):
        """cdp com nova tentativa para evitar timeout transitorio do daemon."""
        for t in range(4):
            try:
                return cdp(metodo, **kw)
            except Exception as ex:
                if "timed out" not in str(ex) or t == 3:
                    raise
                time.sleep(3)

    def enter():
        cdp_r("Input.dispatchKeyEvent", type="rawKeyDown", windowsVirtualKeyCode=13,
              key="Enter", code="Enter", text="\r")
        cdp_r("Input.dispatchKeyEvent", type="char", key="Enter", text="\r", unmodifiedText="\r")
        cdp_r("Input.dispatchKeyEvent", type="keyUp", windowsVirtualKeyCode=13,
              key="Enter", code="Enter")

    ce = js("""(() => {
      const cands=[...document.querySelectorAll('[contenteditable=true],[contenteditable=""]')]
        .map(e=>({e, r:e.getBoundingClientRect(),
                  aria:(e.getAttribute('aria-label')||'')+' '+(e.getAttribute('data-lexical-editor')||'')}))
        .filter(o=>o.r.width>80 && o.r.height>20);
      if(!cands.length) return null;
      const leg=cands.filter(o=>/legenda|caption|escreva|write/i.test(o.aria));
      const alvo=(leg[0]||cands.sort((a,b)=>b.r.width*b.r.height-a.r.width*a.r.height)[0]).r;
      return [alvo.x+alvo.width/2, alvo.y+alvo.height/2];})()""")
    passo("campo_legenda", ce)
    if not isinstance(ce, list):
        salvar("campo de legenda nao encontrado"); raise SystemExit(5)

    click_at_xy(ce[0], ce[1]); time.sleep(1.5)
    for i, linha in enumerate(LEGENDA.split("\n")):
        if i:
            enter(); time.sleep(0.3)
        if linha:
            cdp_r("Input.insertText", text=linha); time.sleep(0.35)
    time.sleep(2)
    lida = str(js("""(() => {
      const cs=[...document.querySelectorAll('[contenteditable=true],[contenteditable=""]')]
        .map(e=>({e, r:e.getBoundingClientRect()}))
        .filter(o=>o.r.width>80 && o.r.height>20)
        .sort((a,b)=>b.r.width*b.r.height-a.r.width*a.r.height);
      return cs.length? (cs[0].e.innerText||'') : '';})()"""))
    igual = lida.strip() == LEGENDA.strip()
    passo("legenda_lida", {"chars": len(lida), "igual": igual})
    if not igual:
        out["legenda_lida_head"] = lida[:200]
        salvar("legenda lida difere do arquivo"); raise SystemExit(6)

    # ---------- 10. publicar ----------
    if DRY_RUN:
        passo("PAROU_EM_DRY_RUN", "pronto; nao cliquei em Compartilhar")
        salvar(); raise SystemExit(0)

    pub = js("""(() => {
      const e=[...document.querySelectorAll('div[role=button],button')].find(x=>{
        const t=(x.innerText||'').trim();
        return /^Compartilhar$|^Share$/i.test(t) && x.getBoundingClientRect().width>0
               && !x.getAttribute('aria-disabled');});
      if(!e) return null; const r=e.getBoundingClientRect();
      return [r.x+r.width/2, r.y+r.height/2];})()""")
    passo("botao_compartilhar", pub)
    if not isinstance(pub, list):
        salvar("botao Compartilhar indisponivel"); raise SystemExit(7)
    click_at_xy(pub[0], pub[1]); time.sleep(10)

    ok = False
    for _ in range(30):
        time.sleep(4)
        if js("""(() => /compartilhado|shared|publicado/i.test(document.body.innerText||''))()"""):
            ok = True
            break
    passo("publicado", ok)

    time.sleep(6)
    new_tab("https://www.instagram.com/%s/" % IG_HANDLE)
    time.sleep(9); wait_for_load(); time.sleep(4)
    out["reels"] = js("""(() => JSON.stringify([...new Set([...document.querySelectorAll('a[href*="/reel/"],a[href*="/p/"]')]
                          .map(x=>x.getAttribute('href')))].slice(0,6)))()""")
    passo("reels_no_perfil", out["reels"])
    salvar()
    print("FIM")

except SystemExit:
    raise
except Exception as e:
    salvar(e)
    print("ERRO:", e)
    raise
