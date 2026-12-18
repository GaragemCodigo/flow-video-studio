# CLAUDE.md — {{NOME_DO_PROJETO}}

Estúdio de vídeos verticais curtos (Reels, Shorts e TikTok — `9:16`) gerados no **Google Flow** com o **avatar `@me`** como apresentador **dentro** da cena — interagindo com o cenário e falando diretamente para a câmera.

- **Nicho / Tema:** {{NICHO}}
- **Público-alvo:** {{PUBLICO_ALVO}}
- **Tom da conversa:** {{TOM_DE_VOZ}}
- **Uniforme de continuidade (Avatar `@me`):** {{DESCRICAO_AVATAR}}
- **Visual / Cenário principal:** {{ESTILO_CENARIO}}
- **Cor de destaque da marca:** `{{COR_MARCA}}`
- **Formato padrão:** {{QTD_CENAS}} cenas × 8s (≈ {{DURACAO_ALVO}}, ~{{CUSTO_ESTIMADO}} créditos no Omni 1.2 Flash)

> **A skill deste estúdio é `.claude/skills/meu-estudio/SKILL.md`** — leia antes de iniciar qualquer vídeo novo.
> **Diretriz editorial completa:** `docs/diretriz-editorial.md`.

---

## Regra de ouro

**Cada vídeo novo é uma pasta nova em `episodios/`.** Nunca misture, reaproveite ou sobrescreva clipes de outro vídeo. Numeração sequencial com 2 dígitos (`01-slug`, `02-slug`…).

---

## Setup Técnico (Resumo)

| Item | Valor |
|---|---|
| Plataforma | Google Flow — `https://flow.google.com` |
| Config de conta | Lida de `.env` (`AUTHUSER`, `PROJECT_ID`, `FLOW_DAEMON_NAME`) |
| Avatar | `@me` — já cadastrado via Prova de Vida (QR Code) no Google Flow |
| Modelo padrão | **Omni 1.2 Flash** (`24cr` por cena de 8s) |
| Proporção | **9:16** (`720x1280` na saída do Flow), `x1` saída por geração |
| Áudio | Nativo do modelo em **português do Brasil** — validar sempre via transcrição |
| Conexão Chrome | `./scripts/chrome-flow.sh` (wrapper do `browser-harness`) |
| Cor de destaque | `ACCENT_COLOR={{COR_MARCA}}` (configurada em `.env`) |

---

## Fluxo de Produção (Sempre Nesta Ordem)

1. **Roteiro primeiro** — criar `episodios/<NN-slug>/roteiro.md` a partir de `templates/episodio/roteiro.md` com {{QTD_CENAS}} cenas × 8s, objeto-fio conectando as cenas e fala de **15 a 18 palavras** por cena. Aprovar antes de gerar.
2. **Conferir fatos e dados** — guardar referências conferidas em `episodios/<NN-slug>/referencias/`.
3. **Montar prompts blindados** — gerar `assets/cenas.json` e `assets/legendas.json` repetindo a descrição física do avatar em **todas** as cenas, exigindo `"em português do Brasil"`, fala entre aspas e roupa **sem estampa, sem logotipos e sem marcas**.
4. **Checar saldo e disco (0 créditos)** — conferir `>= 2 GB` livres e rodar `./scripts/chrome-flow.sh < scripts/creditos_flow.py && cat /tmp/flow_out.json`.
5. **Piloto na Cena 0** — rodar `SCENE_START=0 SCENE_QTY=1 ./scripts/chrome-flow.sh < scripts/gerar_lote.py` e revisar com `scripts/revisar_clipe.py` antes de gastar no lote inteiro.
6. **Lote completo + Auditoria** — rodar `SCENE_START=0 SCENE_QTY=99` (idempotente via `assets/gerados.json`) e validar com `python3 scripts/auditar_episodio.py episodios/<NN-slug>`.
7. **Juiz de Qualidade** — rodar `python3 scripts/revisar_clipe.py` em cada cena e abrir os 3 PNGs extraídos para conferir avatar, roupa limpa e enquadramento.
8. **Montagem final**:
   - **Modo Rápido:** `python3 scripts/montar.py episodios/<NN-slug>/assets/clipes-cena episodios/<NN-slug>/output/video-final.mp4 episodios/<NN-slug>/assets/legendas.json`
   - **Modo CapCut (Karaokê HyperFrames):** `python3 hyperframes-karaoke/gerar_karaoke.py episodios/<NN-slug>` + `npx --yes hyperframes@0.8.147 render -q high -f 30 -o episodios/<NN-slug>/output/video-karaoke.mp4`

---

## Comandos Principais

> O `browser-harness` recebe scripts pelo `stdin`; por isso os parâmetros vão por variáveis de ambiente e pelo `.env`.

```bash
# 1. Conferir saldo de créditos (custa 0 créditos)
./scripts/chrome-flow.sh < scripts/creditos_flow.py && cat /tmp/flow_out.json

# 2. Gerar APENAS a Cena 0 (Piloto)
CENAS_FILE=$PWD/episodios/<NN-slug>/assets/cenas.json \
SCENE_START=0 SCENE_QTY=1 \
CLIPES_DIR=$PWD/episodios/<NN-slug>/assets/clipes-cena \
LEDGER=$PWD/episodios/<NN-slug>/assets/gerados.json \
./scripts/chrome-flow.sh < scripts/gerar_lote.py

# 3. Gerar o lote restante (pula o que já foi aprovado no gerados.json)
CENAS_FILE=$PWD/episodios/<NN-slug>/assets/cenas.json \
SCENE_START=0 SCENE_QTY=99 \
CLIPES_DIR=$PWD/episodios/<NN-slug>/assets/clipes-cena \
LEDGER=$PWD/episodios/<NN-slug>/assets/gerados.json \
./scripts/chrome-flow.sh < scripts/gerar_lote.py

# 4. Auditar episódio (offline, 0 créditos)
python3 scripts/auditar_episodio.py episodios/<NN-slug>

# 5. Revisar clipe como juiz (transcrição Whisper + 3 frames PNG)
.venv/bin/python scripts/revisar_clipe.py episodios/<NN-slug>/assets/clipes-cena/scene_00.mp4
```

---

## Travas Anti-Desperdício — Nunca Quebrar

1. **Chip `@me` obrigatório (`mention-chip`):** sem o chip, o script aborta antes de gastar créditos.
2. **Popover fechado:** o script fecha o menu antes de clicar em gerar para o clique não perder a vez.
3. **Validação de 90% do prompt:** confere se o texto digitado bate com o `cenas.json` antes de clicar.
4. **Espaço em disco `>= 2 GB`:** evita arquivos corrompidos ou falha do navegador no meio do lote.
5. **Ledger idempotente (`assets/gerados.json`):** grava `status: "solicitada"` **antes** do clique e usa `ler_creditos()` + `top_edit_id()` com reload completo para reconciliar sem nunca gerar a mesma cena duas vezes. **Nunca apague o `gerados.json` para "destravar" sem conferir o saldo antes.**

---

## Estrutura de Pastas

```text
CLAUDE.md                              # Regras deste estúdio (lido pelo Claude Code / Antigravity)
AGENTS.md                              # Espelho universal (lido pelo Codex e outros agentes)
.env                                   # PROJECT_ID, AUTHUSER e ACCENT_COLOR
docs/diretriz-editorial.md             # Tom, público, avatar e regras de roteiro
.claude/skills/meu-estudio/SKILL.md    # Passo a passo operacional completo
scripts/                               # Automação Flow, auditoria, juiz e montagem rápida
templates/episodio/roteiro.md          # Modelo de roteiro para novos vídeos
hyperframes-karaoke/                   # Template HyperFrames 0.8.147 com legendas karaokê
examples/                              # Pacotes de exemplo por nicho
episodios/<NN-slug>/                   # Um diretório isolado por vídeo produzido
```
