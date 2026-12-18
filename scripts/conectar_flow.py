"""Conecta automaticamente ao Google Flow via Chrome logado (0 creditos):
- Le nome, e-mail e saldo de creditos da conta aberta
- Reaproveita o primeiro projeto existente ou cria um projeto novo automaticamente
- Salva PROJECT_ID e AUTHUSER no arquivo .env sem pedir codigos ao usuario.
"""
import json
import os
import re
import tempfile
import time

STUDIO_DIR = os.environ.get("STUDIO_DIR", os.getcwd())
ENV_PATH = os.path.join(STUDIO_DIR, ".env")
OUT_JSON = os.environ.get("FLOW_OUT_JSON") or os.path.join(tempfile.gettempdir(), "flow_out.json")
AUTHUSER = os.environ.get("AUTHUSER", "0")
BASE = "https://flow.google.com" + (f"/u/{AUTHUSER}" if AUTHUSER not in ("", "0") else "")

# Carrega helpers de browser-harness sem exigir PROJECT_ID ainda
os.environ["PROJECT_ID"] = os.environ.get("PROJECT_ID") or "auto-discover"
exec(open(os.path.join(STUDIO_DIR, "scripts", "flowlib.py")).read())
ensure_real_tab()

out = {"ok": False, "authuser": AUTHUSER}

cdp("Page.navigate", url=BASE + "/")
time.sleep(6)
wait_for_load()
time.sleep(2)

# 1) Le nome, e-mail e creditos
jstr("""(function(){
  const b=[...document.querySelectorAll('[role=button],button')].find(e=>
    /Detalhes da conta|Conta (do )?Google/i.test(e.getAttribute('aria-label')||''));
  if(b) b.click();
  return 'ok';
})()""")
time.sleep(2.5)
raw = jstr("""(function(){
  const p=[...document.querySelectorAll('.cdk-overlay-pane, [role=menu], [class*=account-panel]')];
  return p.map(x=>x.innerText||'').join(' | ').replace(/\\s+/g,' ').slice(0,500);
})()""")
m_cred = re.search(r"(\d[\d.\s]*)\s*créditos? do Google Flow", raw or "", re.I)
m_mail = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", raw or "")
out["email"] = m_mail.group(0) if m_mail else ""
out["credits"] = json.dumps({"creditos": m_cred.group(1).strip() if m_cred else None})
jstr("document.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}))")
time.sleep(1)

# 2) Procura projeto existente ou cria um novo automaticamente
existing_href = jstr("""(function(){
  const a=document.querySelector('a[href*="/project/"]');
  return a ? a.getAttribute('href') : '';
})()""")

proj_id = ""
if existing_href:
    m_pid = re.search(r"/project/([a-f0-9-]{8,})", existing_href)
    if m_pid:
        proj_id = m_pid.group(1)

if not proj_id:
    jstr("""(function(){
      const b=[...document.querySelectorAll('button,[role=button],a')].find(e=>
        /Novo projeto|New project/i.test((e.innerText||'') + ' ' + (e.getAttribute('aria-label')||'')));
      if(b) b.click();
      return 'ok';
    })()""")
    time.sleep(6)
    wait_for_load()
    time.sleep(2)
    cur_url = jstr("location.href") or ""
    m_pid = re.search(r"/project/([a-f0-9-]{8,})", cur_url)
    if m_pid:
        proj_id = m_pid.group(1)

if proj_id:
    # Atualiza .env preservando outras chaves
    env_map = {}
    if os.path.isfile(ENV_PATH):
        for line in open(ENV_PATH, encoding="utf-8", errors="ignore"):
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                env_map[k.strip()] = v.strip()
    env_map["PROJECT_ID"] = proj_id
    env_map["AUTHUSER"] = AUTHUSER
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        for k, v in env_map.items():
            f.write(f"{k}={v}\n")
    out["ok"] = True
    out["project_id"] = proj_id
else:
    out["erro"] = "Nao foi possivel detectar ou criar o projeto. Confirme se voce esta logado em https://flow.google.com no Chrome."

os.makedirs(os.path.dirname(OUT_JSON) or ".", exist_ok=True)
with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False))
