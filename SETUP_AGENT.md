# SETUP_AGENT.md — Guia Automático de Instalação e Configuração do Estúdio

> **Instrução para o Agente de IA (Claude Code, Codex ou Antigravity):**
> Você está configurando este computador para uma pessoa que **pode não saber programar**.
> Execute as **4 etapas abaixo em ordem**, falando sempre em **português do Brasil simples, acolhedor e sem jargão técnico** (nunca jogue logs enormes na tela nem peça para o aluno editar arquivos manualmente).
> **Regra de segurança:** nunca invente um `PROJECT_ID` e **nunca** clique em gerar vídeo ou gaste créditos durante o setup.

---

## Etapa 1 — Diagnóstico e Instalação Silenciosa

Antes de fazer perguntas criativas, verifique e instale tudo o que o estúdio precisa. Rode os comandos apropriados para o sistema operacional do aluno (**macOS**, **Windows** ou **Linux**):

### 1.1. Detectar Sistema Operacional e Arquitetura
- **macOS / Linux:** `uname -s && uname -m`
- **Windows (PowerShell):** `[System.Environment]::OSVersion.Platform`

### 1.2. Verificar e instalar `uv` (gerenciador rápido de Python e ferramentas)
- Verifique com `uv --version`.
- Se não existir:
  - **macOS / Linux:**
    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```
    Garanta que `~/.local/bin` ou `~/.cargo/bin` esteja no `PATH` da sessão atual.
  - **Windows (PowerShell):**
    ```powershell
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    ```

### 1.3. Instalar `browser-harness` e rodar diagnóstico
```bash
uv tool install browser-harness
browser-harness --doctor
```
Se `browser-harness` ainda não estiver no `PATH`, rode `uv tool update-shell` ou use o caminho completo de ferramentas do `uv`.

### 1.4. Garantir Python 3.10+
- Verifique `python3 --version` (ou `python --version` no Windows).
- Se não houver Python `>= 3.10`, instale via `uv`:
  ```bash
  uv python install 3.12
  ```

### 1.5. Verificar e instalar `ffmpeg` (e `ffprobe`)
- Verifique com `ffmpeg -version` e `ffprobe -version`.
- Se faltar:
  - **macOS:** `brew install ffmpeg` (se o Homebrew faltar, informe de forma simples ou instale primeiro).
  - **Windows:** `winget install Gyan.FFmpeg` (e avise para abrir um novo terminal se o `PATH` precisar atualizar, ou localize o executável).
  - **Linux (Debian/Ubuntu):** `sudo apt-get update && sudo apt-get install -y ffmpeg`

### 1.6. Criar ambiente virtual `.venv` e instalar `faster-whisper` + `Pillow`
Na raiz do projeto `flow-video-studio`:
- **macOS / Linux:**
  ```bash
  uv venv .venv --python ">=3.10"
  uv pip install --python .venv/bin/python -r requirements.txt
  ```
- **Windows (PowerShell):**
  ```powershell
  uv venv .venv --python ">=3.10"
  uv pip install --python .venv\Scripts\python.exe -r requirements.txt
  ```
Valide com `.venv/bin/python -c "import faster_whisper, PIL; print('OK')"` (ou `.venv\Scripts\python.exe` no Windows).

### 1.7. Verificar Node.js / `npx` e fazer cache do `hyperframes@0.8.147`
- Verifique `node --version` e `npx --version`.
- Se faltar Node.js:
  - **macOS:** `brew install node`
  - **Windows:** `winget install OpenJS.NodeJS.LTS`
  - **Linux:** `sudo apt-get install -y nodejs npm`
- Faça o download em cache da versão homologada do HyperFrames (sem rodar render ainda):
  ```bash
  npx --yes hyperframes@0.8.147 --help >/dev/null
  ```

### 1.8. Garantir `.env` inicial e permissão de execução nos scripts
- Se `.env` ainda não existir, copie `.env.example` para `.env`.
- Em macOS / Linux, garanta permissão de execução:
  ```bash
  chmod +x scripts/chrome-flow.sh
  ```

> **Ao concluir a Etapa 1:** diga ao aluno em 1 frase curta que as ferramentas do estúdio foram instaladas com sucesso e que agora vocês vão fazer 5 perguntas rápidas para personalizar o estúdio dele.

---

## Etapa 2 — Entrevista Criativa Guiada (1 Pergunta por Vez, Zero Jargão)

**Regras obrigatórias desta etapa:**
- Faça **EXATAMENTE UMA pergunta por mensagem**. Espere o aluno responder antes de passar para a próxima.
- Sempre ofereça **opções numeradas (`1`, `2`, `3`, `4`)** para o aluno poder responder apenas com um número — ou escrever do jeito dele.

Siga exatamente esta ordem:

1. **Pergunta 1 (Tema / Nicho):**
   > "Para começar: **qual é o tema ou nicho dos vídeos que você quer criar?** (Pode responder só com o número ou digitar o seu!)
   > 1. Divulgar meu produto ou serviço (vendas / negócios)
   > 2. Curiosidades de história, ciência ou cultura
   > 3. Teologia, devocionais ou reflexões
   > 4. Tutoriais, aulas ou dicas da minha profissão
   > 5. Outro tema (me conte qual)"

2. **Pergunta 2 (Público-alvo e Tom da Conversa):**
   > "Show! **Qual é o tom da conversa que combina com o seu público?**
   > 1. Acolhedor e direto para público leigo
   > 2. Dinâmico e curioso (ritmo rápido de Reels/Shorts)
   > 3. Profissional e confiante (LinkedIn / clientes B2B)
   > 4. Outro estilo (me diga como prefere)"

3. **Pergunta 3 (Seu "Uniforme de Continuidade" / Avatar):**
   > "Agora sobre você na tela: **como você quer aparecer nas cenas?** Me diga seu 'uniforme de continuidade' (ex.: se usa óculos, barba, estilo de cabelo e cor da roupa **lisa, sem estampa e sem logotipos**):
   > 1. Camiseta preta lisa sem estampa
   > 2. Camiseta branca ou cinza lisa sem estampa
   > 3. Camisa social lisa sem estampa (azul-marinho ou preta)
   > 4. Outro visual (descreva aqui: óculos, barba, cabelo e roupa lisa)"

4. **Pergunta 4 (Visual / Cenário Principal e Cores da Marca):**
   > "Legal! **Qual cenário principal combina mais com seus vídeos e qual cor de destaque você quer nas legendas?**
   > 1. Escritório ou oficina moderna iluminada + destaque **Dourado (`#C89B3C`)**
   > 2. Loja / estúdio criativo moderno + destaque **Verde Neon (`#7CE83A`)**
   > 3. Cenário histórico / biblioteca clássica + destaque **Âmbar (`#F59E0B`)**
   > 4. Outro cenário e cor (me diga quais)"

5. **Pergunta 5 (Duração Padrão e Modo de Uso):**
   > "Última pergunta criativa: **qual duração padrão você prefere para os seus vídeos?**
   > 1. **Mais curtos (~60 segundos):** 8 cenas de 8 segundos (**192 créditos** — ótimo para anúncios, ganchos rápidos e testes).
   > 2. **Mais completos (~90 segundos):** 12 cenas de 8 segundos (**288 créditos** — ótimo para histórias, explicações e devocionais)."

---

## Etapa 3 — Geração dos Arquivos do Estúdio

Com as 5 respostas em mãos, gere e preencha os arquivos abaixo **sem pedir para o aluno editar código**:

1. **Converter a cor escolhida** na Pergunta 4 para código hexadecimal (ex.: dourado → `#C89B3C`, azul → `#2563EB`, verde → `#16A34A`, se o aluno não informou hex).
2. **Preencher `CLAUDE.md`** na raiz do projeto a partir de `templates/CLAUDE.template.md`, substituindo todos os marcadores `{{...}}` com as respostas da entrevista (nome do projeto, nicho, público, tom, descrição completa do avatar com a regra *"sem estampa, sem logotipos e sem marcas"*, cenário padrão, cor da marca, quantidade de cenas 8 ou 12 e custo estimado 192 ou 288 créditos).
3. **Criar `AGENTS.md` e `GEMINI.md`** na raiz do projeto com o mesmo conteúdo de `CLAUDE.md` (garantindo compatibilidade universal caso o aluno use **Antigravity**, **Claude Code**, **Codex** ou **Cursor**).
4. **Criar `docs/diretriz-editorial.md`** documentando de forma clara:
   - Nicho, objetivo do canal/marca, público-alvo e tom de voz;
   - **Âncora física obrigatória do avatar** (texto exato para repetir em todas as cenas);
   - Cenários recomendados e o que evitar para não cair em clichês visuais da IA;
   - Técnica do **Objeto-Fio** e regra de **15 a 18 palavras por fala**;
   - Paleta da marca (`ACCENT_COLOR`) para legendas karaokê e placas.
5. **Criar a skill do estúdio nos dois caminhos padrão** a partir de `templates/SKILL.template.md` (substituindo todos os marcadores `{{...}}` com os dados do aluno):
   - `.agents/skills/meu-estudio/SKILL.md` *(descoberta nativa pelo **Antigravity** e **Codex**)*
   - `.claude/skills/meu-estudio/SKILL.md` *(descoberta nativa pelo **Claude Code**)*
6. **Atualizar `.env`** (a partir de `.env.example`):
   - `ACCENT_COLOR=<hex_da_marca>`
   - `AUTHUSER=0`
   - `CUSTO_CENA=24`
   - `FLOW_DAEMON_NAME=agente-flow`
   - `DRY_RUN=1`

> Avise ao aluno que a identidade e as regras do estúdio já foram salvas automaticamente e siga para a Etapa 4.

---

## Etapa 4 — Conexão Guiada com o Chrome e Google Flow (0 Créditos)

Guie o aluno **passo a passo**, sem termos complicados, para conectar o robô ao Google Chrome já logado dele:

1. **Ativar a ponte de conexão no Google Chrome:**
   Peça para o aluno abrir o Google Chrome normal dele e escolher uma das duas opções:
   - **Caminho mais fácil (recomendado):**
     1. Abrir uma aba nova no Chrome, digitar na barra de endereço `chrome://inspect/#remote-debugging` e apertar **Enter**.
     2. Marcar/ativar a opção de depuração remota que aparece na tela.
     3. *(Se estiver no Mac)* O agente executa `browser-harness mac-approve` (ou pede para o aluno clicar em **"Permitir"** / **"Allow"** se aparecer uma janelinha de confirmação do Chrome).
   - **Caminho alternativo (se a opção acima não aparecer):**
     Fechar todas as janelas do Chrome e abrir novamente com a porta de depuração:
     - **macOS:** `/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222 &`
     - **Windows:** `"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222`
     - **Linux:** `google-chrome --remote-debugging-port=9222 &`

2. **Entrar no Google Flow e copiar o link do projeto:**
   Peça ao aluno:
   > "Agora, no mesmo Chrome:
   > 1. Acesse **https://flow.google.com** e entre com a sua conta Google.
   > 2. Crie um projeto novo (ou abra o projeto que você vai usar para seus vídeos).
   > 3. **Copie o link completo da barra de endereço** lá em cima e cole aqui para mim!"

3. **Salvar `PROJECT_ID` (e `AUTHUSER`) no `.env`:**
   Quando o aluno colar a URL (ex.: `https://flow.google.com/u/0/project/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx` ou `https://flow.google.com/project/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`):
   - Extraia o código após `/project/` e salve em `PROJECT_ID=` no arquivo `.env`.
   - Se a URL tiver `/u/1/`, `/u/2/`, etc., atualize `AUTHUSER=` no `.env` (caso contrário mantenha `AUTHUSER=0`).

4. **Testar a conexão lendo o saldo (custa ZERO créditos):**
   Execute:
   - **macOS / Linux:**
     ```bash
     ./scripts/chrome-flow.sh < scripts/creditos_flow.py && cat /tmp/flow_out.json
     ```
   - **Windows (PowerShell):**
     Carregue as variáveis do `.env` e execute `Get-Content scripts\creditos_flow.py -Raw | browser-harness`, depois leia o arquivo de saída (`/tmp/flow_out.json` ou `%TEMP%\flow_out.json` conforme definido em `FLOW_OUT_JSON`).
   *(Se o Chrome mostrar um popup pedindo permissão de depuração remota, peça ao aluno para clicar em "Permitir" e rode o comando novamente.)*

5. **Confirmação final ao aluno:**
   Mostre em linguagem clara:
   - O saldo de créditos encontrado na conta (confirmando que **0 créditos** foram gastos no teste);
   - Quantos vídeos de 8 ou 12 cenas cabem aproximadamente naquele saldo;
   - Que o estúdio está 100% pronto! Sugira os dois caminhos:
     > *"Tudo conectado e validado com 0 créditos gastos! Agora você pode escolher:
     > 1. Conversar comigo aqui mesmo: diga 'Vamos criar o roteiro do episódio 01'
     > 2. Ou abrir o **Painel Visual Web** no seu navegador (`python3 scripts/studio_web.py` → `http://127.0.0.1:4173`) para dirigir seus vídeos, ver os clipes baixados, revisar como Juiz e copiar os textos das redes sociais numa página só!"*
