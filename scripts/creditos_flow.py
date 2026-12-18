import time, json, os, tempfile

HERE = os.path.join(os.environ.get("STUDIO_DIR", os.getcwd()), "scripts")
_had_pid = bool(os.environ.get("PROJECT_ID"))
if not _had_pid:
    os.environ["PROJECT_ID"] = "home-check"
exec(open(os.path.join(HERE, "flowlib.py")).read())
ensure_real_tab()

OUT_JSON = os.environ.get("FLOW_OUT_JSON") or os.environ.get("OUT_JSON") or os.path.join(tempfile.gettempdir(), "flow_out.json")
out = {}
PROJ = PROJ_URL if _had_pid else (BASE + "/")
cdp("Page.navigate", url=PROJ)
time.sleep(7); wait_for_load(); time.sleep(3)

# 1) créditos atuais (banner do cabeçalho)
out["banner"] = jstr("""(function(){
  const els=[...document.querySelectorAll('*')].filter(e=>{
    const t=(e.innerText||'').replace(/\\s+/g,' ').trim();
    return /créditos do Google Flow|Redefinição do limite/.test(t) && e.children.length<=3;});
  return els.length? els[0].innerText.replace(/\\s+/g,' ') : '';})()""")

# 2) menu da conta -> bloco de créditos (extrai por regex do texto bruto do overlay)
out["account_panel"] = jstr("""(function(){
  const b=[...document.querySelectorAll('[role=button],button')].find(e=>
    /Detalhes da conta|Conta (do )?Google/i.test(e.getAttribute('aria-label')||''));
  if(!b) return 'no btn'; b.click(); return 'clicked';})()""")
time.sleep(3)
out["credits"] = jstr("""(function(){
  const p=[...document.querySelectorAll('.cdk-overlay-pane, [role=menu], [class*=account-panel]')];
  const raw=p.map(x=>x.innerText||'').join(' | ');
  const m=raw.match(/(\\d[\\d.\\s\\u00a0]*)\\s*créditos? do Google Flow/i);
  const r=raw.match(/Redefinição do limite de uso:\\s*([^|]{0,60})/i);
  return JSON.stringify({creditos: m?m[1]:null, reset: r?r[1].trim():null,
                         raw: raw.replace(/\\s+/g,' ').slice(0,500)});})()""")

# 3) quantos vídeos (tiles) existem no projeto -> gerações já feitas
out["tiles"] = jstr("() => document.querySelectorAll('flow-video-tile').length")

# 4) chat: histórico de gerações (quantas o agente falou que gerou)
out["gen_mentions"] = jstr("""(function(){
  const sc=document.querySelector('flow-chat-scroller'); if(sc) sc.scrollTop=0;
  const t=(document.querySelector('flow-chat-view')||{innerText:''}).innerText||'';
  const m=t.match(/A geração (?:do seu vídeo )?(?:para a Cena \\d+|do seu vídeo)?[^.]* foi iniciad/gi);
  return m? m.length : 0;})()""")

os.makedirs(os.path.dirname(OUT_JSON) or ".", exist_ok=True)
open(OUT_JSON, "w").write(json.dumps(out, ensure_ascii=False, indent=1))
print("WROTE")
