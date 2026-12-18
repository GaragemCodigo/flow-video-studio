"""Carrega um Short no YouTube Studio e PROGRAMA para uma data/hora (ou publica).

Ordem dos passos no YouTube Studio:
  1. abrir studio.youtube.com/channel/<YT_CHANNEL_ID> -> Criar -> Carregar vídeos
  2. DOM.setFileInputFiles no input[type=file] (o upload precisa de ~20-60s)
  3. preencher título (#title-textarea #textbox) e descrição (#description-textarea #textbox)
  4. clicar no radio "Não, não restringir..." (name=VIDEO_MADE_FOR_KIDS_NOT_MFK)
     -> SÓ ISSO habilita o #next-button
  5. #next-button x3 -> passo Visibilidade
  6. clicar #second-container-expand-button -> abre ytcp-datetime-picker
  7. clicar #datepicker-trigger -> calendário -> clicar o dia (span.calendar-day)
  8. SÓ ENTÃO setar a hora no input do picker (selecionar o dia zera a hora)
  9. #done-button ("Agendar")

Ambiente (.env ou variáveis de ambiente):
    YT_CHANNEL_ID=UC... VIDEO=/caminho/video.mp4 TITULO="..." \
    DESCRICAO=/caminho/descricao.txt DATA=27/11/2026 HORA=19:00 \
    browser-harness < scripts/yt_shorts_agendar.py

    DRY_RUN=1 (padrão obrigatório) -> preenche tudo e PARA ANTES de clicar em "Agendar"/"Publicar"
    DRY_RUN=0 -> executa a confirmação final
"""
import json
import os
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
TITULO = os.environ.get("TITULO", "Meu Short #Shorts")
DESCRICAO_FILE = os.environ.get("DESCRICAO", "")
DATA = os.environ.get("DATA", "27/11/2026")
HORA = os.environ.get("HORA", "19:00")
YT_CHANNEL_ID = os.environ.get("YT_CHANNEL_ID", "").strip()
DRY_RUN = os.environ.get("DRY_RUN", "1") != "0"
# PUBLICAR=1 -> visibilidade PUBLICA imediata (sem agendar data)
PUBLICAR = os.environ.get("PUBLICAR", "0") == "1"

if DESCRICAO_FILE and os.path.exists(DESCRICAO_FILE):
    with open(DESCRICAO_FILE, encoding="utf-8") as _df:
        DESCRICAO = _df.read().strip()
else:
    DESCRICAO = os.environ.get("DESCRICAO_TEXT", "").strip()

out = {"dry_run": DRY_RUN, "passos": []}
LOG = out["passos"]


def passo(nome, valor=None):
    LOG.append({nome: valor})
    print("[%s] %s %s" % (
        "DRY" if DRY_RUN else "RUN",
        nome,
        json.dumps(valor, ensure_ascii=False)[:130] if valor is not None else "",
    ))


def salvar(e=None):
    if e:
        out["erro"] = str(e)
    with open("/tmp/yt_shorts_out.json", "w", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False, indent=1))


def xy(expr):
    r = js(expr)
    return r if isinstance(r, list) and len(r) == 2 else None


try:
    if not YT_CHANNEL_ID:
        salvar("YT_CHANNEL_ID nao configurado no ambiente ou .env")
        raise SystemExit(1)

    if not VIDEO or not os.path.exists(VIDEO):
        salvar("video nao existe: %s" % VIDEO)
        raise SystemExit(1)

    # ---------- 1. Studio ----------
    new_tab("https://studio.youtube.com/channel/%s" % YT_CHANNEL_ID)
    time.sleep(11); wait_for_load(); time.sleep(4)
    passo("canal", js("document.title"))

    criar = xy("""(() => {
      const b=[...document.querySelectorAll('ytcp-button, button')].find(e=>
        /criar/i.test(e.innerText || e.getAttribute('aria-label') || '') &&
        e.getBoundingClientRect().width>0);
      if(!b) return null; const r=b.getBoundingClientRect();
      return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];})()""")
    passo("botao_criar", criar)
    if not criar:
        salvar("botao Criar nao encontrado"); raise SystemExit(1)
    click_at_xy(criar[0], criar[1]); time.sleep(3)

    upload = xy("""(() => {
      const el=[...document.querySelectorAll('tp-yt-paper-item, ytcp-text-menu yt-formatted-string')]
        .find(e=>/carregar v/i.test(e.innerText||''));
      if(!el) return null; const r=el.getBoundingClientRect();
      return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];})()""")
    passo("menu_carregar", upload)
    if not upload:
        salvar("menu 'Carregar vídeos' nao encontrado"); raise SystemExit(2)
    click_at_xy(upload[0], upload[1]); time.sleep(5)

    # ---------- 2. upload ----------
    doc = cdp("DOM.getDocument", depth=2)
    q = cdp("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="input[type=file]")
    nid = q.get("nodeId")
    passo("input_nodeId", nid)
    if not nid:
        salvar("input[type=file] nao encontrado"); raise SystemExit(3)
    cdp("DOM.setFileInputFiles", files=[VIDEO], nodeId=nid)
    passo("video_anexado", os.path.basename(VIDEO))

    # espera o formulario de detalhes
    form_ok = False
    for _ in range(30):
        time.sleep(2)
        if js("""(()=>!!document.querySelector('#title-textarea #textbox, ytcp-social-suggestions-textbox #textbox'))()"""):
            form_ok = True
            break
    passo("formulario_detalhes", form_ok)
    if not form_ok:
        salvar("formulario de detalhes nao abriu"); raise SystemExit(4)

    # ---------- 3. titulo ----------
    js("""(()=>{const t=document.querySelector('#title-textarea #textbox, ytcp-social-suggestions-textbox #textbox');
      if(t){t.focus(); t.innerText='';} return 1})()""")
    time.sleep(0.8)
    cdp("Input.insertText", text=TITULO)
    time.sleep(1)
    passo("titulo", js("""(()=>{const t=document.querySelector('#title-textarea #textbox, ytcp-social-suggestions-textbox #textbox');
      return t? (t.innerText||'').trim().slice(0,90):'';})()"""))

    # ---------- 4. descricao ----------
    if DESCRICAO:
        js("""(()=>{const d=document.querySelector('#description-textarea #textbox');
          if(d){d.focus(); d.innerText='';} return 1})()""")
        time.sleep(0.8)
        linhas = DESCRICAO.split("\n")
        for i, linha in enumerate(linhas):
            if linha:
                cdp("Input.insertText", text=linha)
            if i < len(linhas) - 1:
                cdp("Input.dispatchKeyEvent", type="rawKeyDown", windowsVirtualKeyCode=13,
                    key="Enter", code="Enter", text="\r")
                cdp("Input.dispatchKeyEvent", type="keyUp", windowsVirtualKeyCode=13,
                    key="Enter", code="Enter")
            time.sleep(0.15)
        time.sleep(1.5)
    passo("descricao_chars", int(js("""(()=>{const d=document.querySelector('#description-textarea #textbox');
      return d? (d.innerText||'').length : 0;})()""") or 0))

    # ---------- 5. "nao e para criancas" (habilita o Seguinte) ----------
    js("""(()=>{const r=document.querySelector('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]');
      if(r) r.click(); return 1})()""")
    time.sleep(2)
    passo("next_habilitado", js("""(()=>{const b=document.querySelector('#next-button');
      return b? !b.hasAttribute('disabled') : false;})()"""))

    # ---------- 6. avanca ate Visibilidade ----------
    for _ in range(3):
        nxt = xy("""(()=>{const b=document.querySelector('#next-button');
          if(!b||b.hasAttribute('disabled')) return null; const r=b.getBoundingClientRect();
          return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];})()""")
        if not nxt:
            break
        click_at_xy(nxt[0], nxt[1]); time.sleep(4)
    passo("visibilidade_ativa", js("""(()=>!!document.querySelector('ytcp-video-visibility-select, #second-container-expand-button'))()"""))

    # ---------- 7. PUBLICA (imediato) ou abre agendamento ----------
    if PUBLICAR:
        publico = xy("""(()=>{
          const els=[...document.querySelectorAll('tp-yt-paper-radio-button, [role=radio]')];
          const pub=els.find(e=>/^P[uú]blico$/i.test((e.innerText||'').trim()));
          if(pub){const r=pub.getBoundingClientRect();
            return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];}
          return null;})()""")
        passo("radio_publico", publico)
        if not publico:
            salvar("opcao Publico nao encontrada"); raise SystemExit(5)
        click_at_xy(publico[0], publico[1]); time.sleep(3)
        passo("visibilidade", js("""(()=>{const v=document.querySelector('ytcp-video-visibility-select');
          return v? v.innerText.replace(/\\s+/g,' ').slice(0,150):'-';})()"""))

        agendar = xy("""(()=>{const b=document.querySelector('#done-button');
          if(!b||b.hasAttribute('disabled')) return null; const r=b.getBoundingClientRect();
          return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];})()""")
        passo("botao_publicar", agendar)
        if DRY_RUN:
            passo("PAROU_EM_DRY_RUN", "visibilidade Publico selecionada; nao cliquei em publicar")
            salvar(); raise SystemExit(0)
        if not agendar:
            salvar("botao finalizar indisponivel"); raise SystemExit(7)
        click_at_xy(agendar[0], agendar[1]); time.sleep(12)
        ok = False
        for _ in range(24):
            time.sleep(3)
            if js("""(()=>{const t=(document.body.innerText||'');
              return /Agendado|scheduled|publicad|processando|Processando/i.test(t);})()"""):
                ok = True
                break
        passo("publicado_confirmado", ok)
        salvar(); print("FIM"); raise SystemExit(0)

    # ---------- 7b. abre o agendamento ----------
    agend = xy("""(()=>{const b=document.querySelector('#second-container-expand-button, #schedule-radio-button');
      if(!b) return null; const r=b.getBoundingClientRect();
      return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];})()""")
    passo("abrir_agendamento", agend)
    if not agend:
        salvar("opcao Agendar nao encontrada"); raise SystemExit(5)
    click_at_xy(agend[0], agend[1]); time.sleep(3)

    # ---------- 8. dia (calendario) ----------
    trig = xy("""(()=>{const t=document.querySelector('#datepicker-trigger');
      if(!t) return null; const r=t.getBoundingClientRect();
      return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];})()""")
    if trig:
        click_at_xy(trig[0], trig[1]); time.sleep(2)

    dia = DATA.split("/")[0]
    alvo = xy("""(()=>{
      const dia=%s;
      const days=[...document.querySelectorAll('ytcp-date-picker span.calendar-day')];
      const d=days.find(e=>e.innerText.trim()===dia && !e.classList.contains('disabled'));
      if(!d) return null; const r=d.getBoundingClientRect();
      return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];})()""" % json.dumps(dia))
    passo("dia_%s" % dia, alvo)
    if not alvo:
        salvar("dia %s nao encontrado no calendario" % dia); raise SystemExit(6)
    click_at_xy(alvo[0], alvo[1]); time.sleep(2)

    # ---------- 9. hora (depois do dia, senao reseta) ----------
    js("""(()=>{const p=document.querySelector('ytcp-datetime-picker');
      if(!p) return 0;
      const inp=p.querySelector('input');
      if(!inp) return 0;
      inp.focus(); inp.value=%s;
      inp.dispatchEvent(new Event('input',{bubbles:true}));
      inp.dispatchEvent(new Event('change',{bubbles:true}));
      return 1})()""" % json.dumps(HORA))
    time.sleep(2)
    passo("agendamento", js("""(()=>{const p=document.querySelector('ytcp-datetime-picker');
      const d=document.querySelector('#datepicker-trigger');
      const t=p?p.querySelector('input'):null;
      return {data: d?d.innerText.trim():null, hora: t?t.value:null};})()"""))

    # ---------- 10. confirmar ----------
    agendar = xy("""(()=>{const b=document.querySelector('#done-button');
      if(!b||b.hasAttribute('disabled')) return null; const r=b.getBoundingClientRect();
      return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];})()""")
    passo("botao_agendar", agendar)

    if DRY_RUN:
        passo("PAROU_EM_DRY_RUN", "tudo preenchido; nao cliquei em Agendar")
        salvar(); raise SystemExit(0)

    if not agendar:
        salvar("botao Agendar indisponivel"); raise SystemExit(7)
    click_at_xy(agendar[0], agendar[1]); time.sleep(10)

    ok = False
    for _ in range(20):
        time.sleep(3)
        if js("""(()=>{const t=(document.body.innerText||'');
          return /Agendado|scheduled|programad/i.test(t);})()"""):
            ok = True
            break
    passo("agendado_confirmado", ok)
    salvar()
    print("FIM")

except SystemExit:
    raise
except Exception as e:
    salvar(e)
    print("ERRO:", e)
    raise
