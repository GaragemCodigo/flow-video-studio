---
name: meu-estudio
description: "Produz vídeos verticais curtos (Reels/Shorts/TikTok) no Google Flow com o avatar @me dentro da cena para {{NICHO}}. Use quando o usuário pedir um novo vídeo, roteiro, geração de cenas, revisão de clipes ou montagem final."
---

# {{NOME_DO_PROJETO}} — Padrão de Produção

Estúdio de vídeos curtos verticais (`9:16`) gerados no **Google Flow** com o **avatar `@me`** como apresentador **dentro da cena** — não como narrador escondido, mas participando do ambiente e falando diretamente para a câmera.

- **Nicho:** {{NICHO}}
- **Público-alvo:** {{PUBLICO_ALVO}}
- **Tom da conversa:** {{TOM_DE_VOZ}}
- **Uniforme de continuidade (Avatar `@me`):** {{DESCRICAO_AVATAR}}
- **Cenário / Estética base:** {{ESTILO_CENARIO}}
- **Cor de destaque da marca:** `{{COR_MARCA}}`
- **Duração padrão:** {{QTD_CENAS}} cenas × 8s (≈ {{DURACAO_ALVO}})

**Regra de ouro:** cada vídeo novo é uma pasta nova em `episodios/<NN-slug>/`. Nunca misture, reaproveite ou sobrescreva clipes de outro episódio.

---

## Fluxo de Trabalho (Sempre Nesta Ordem)

### 0. (Opcional) Vídeo a partir de uma referência externa
Quando o usuário mandar um link, texto ou vídeo de inspiração:
- Use a referência apenas como **insumo temático**, nunca copie frases prontas (nem gancho, nem fecho).
- Encontre um **Objeto-Fio**: um elemento visual concreto que atravesse as cenas conectando o início ao fim.
- Registre fontes e fatos conferidos em `episodios/<NN-slug>/referencias/`.

### 1. Criar a pasta do episódio
```bash
mkdir -p episodios/<NN-slug>/{referencias,assets/clipes-cena,output}
cp templates/episodio/roteiro.md episodios/<NN-slug>/roteiro.md
```
Use numeração sequencial de 2 dígitos (`01-`, `02-`, `03-`...).

### 2. Roteiro primeiro (`roteiro.md`)
Planeje **{{QTD_CENAS}} cenas × 8s** (≈ {{DURACAO_ALVO}}). Para cada cena preencha:

| Campo | O que colocar |
|---|---|
| `Visual` | Plano de câmera, ação do avatar no cenário, iluminação e descrição física fixa do avatar |
| `Fala` | **Texto exato** que o avatar vai falar, em português do Brasil |
| `Texto na tela` | Título ou destaque curto (vai para `legendas.json` ou karaokê — nunca peça texto desenhado no vídeo da IA) |

**Regras obrigatórias de escrita:**
- **15 a 18 palavras por fala.** Em 8 segundos, falas maiores são cortadas no meio.
- **Âncora física em TODAS as cenas:** repita explicitamente `{{DESCRICAO_AVATAR}}` e inclua *"sem estampa, sem logotipos e sem marcas"* na roupa.
- **Cenário explícito:** descreva objetos, luz e fundo reais — nunca deixe vago para a IA não cair em clichês.
- **Falar para a câmera:** o avatar olha e explica diretamente para quem está assistindo.
- **Aprovação humana antes de gerar:** apresente as falas ao usuário e só avance após o "aprovado".

### 3. Conferir informações (`referencias/`)
Confira nomes próprios, datas, argumentos ou dados técnicos antes de gerar. Erro factual exige regenerar cena paga (24 créditos).

### 4. Montar `assets/cenas.json` e `assets/legendas.json`
`assets/cenas.json` é um array JSON com 1 string completa por cena, começando com `"Cena N."`.
Cada string **precisa** conter:
1. Descrição visual completa + âncora do avatar (`{{DESCRICAO_AVATAR}}`, sem estampa, sem logotipos e sem marcas);
2. A frase exata da fala **entre aspas**;
3. A instrução explícita `"em português do Brasil"`;
4. Restrições negativas claras (ex.: *"sem texto na tela, sem logotipos, sem elementos de interface"*).

### 5. Gerar no Google Flow (`scripts/gerar_lote.py`)
> O stdin do `browser-harness` não aceita argumentos CLI — passe parâmetros via variáveis de ambiente e `.env`.

**Sempre nesta ordem (para nunca jogar créditos fora):**
0. **Espaço em disco:** garanta `>= 2 GB` livres no disco.
1. **Saldo inicial (0 créditos):**
   ```bash
   ./scripts/chrome-flow.sh < scripts/creditos_flow.py && cat /tmp/flow_out.json
   ```
   Precisa ter pelo menos `{{QTD_CENAS}} × 24` créditos + folga para eventuais ajustes.
2. **Piloto obrigatório (apenas Cena 0):**
   ```bash
   CENAS_FILE=$PWD/episodios/<NN-slug>/assets/cenas.json \
   SCENE_START=0 SCENE_QTY=1 \
   CLIPES_DIR=$PWD/episodios/<NN-slug>/assets/clipes-cena \
   LEDGER=$PWD/episodios/<NN-slug>/assets/gerados.json \
   ./scripts/chrome-flow.sh < scripts/gerar_lote.py
   ```
   Revise a Cena 0 com `scripts/revisar_clipe.py` e valide os 3 frames PNG antes de continuar.
3. **Lote completo (`SCENE_QTY=99`):**
   ```bash
   CENAS_FILE=$PWD/episodios/<NN-slug>/assets/cenas.json \
   SCENE_START=0 SCENE_QTY=99 \
   CLIPES_DIR=$PWD/episodios/<NN-slug>/assets/clipes-cena \
   LEDGER=$PWD/episodios/<NN-slug>/assets/gerados.json \
   ./scripts/chrome-flow.sh < scripts/gerar_lote.py
   ```
   O `gerados.json` (ledger) pula automaticamente cenas já concluídas.
4. **Auditoria de caixa (0 créditos):**
   ```bash
   python3 scripts/auditar_episodio.py episodios/<NN-slug> [saldo_inicial saldo_atual]
   ```

### 6. Revisar cada clipe como Juiz (`scripts/revisar_clipe.py`)
1. Transcrição rápida de todas as falas:
   ```bash
   .venv/bin/python scripts/transcrever.py episodios/<NN-slug>/assets/clipes-cena/scene_*.mp4
   ```
   *(Se o Whisper `base` estranhar um termo difícil ou nome próprio, confirme com `--whisper-model medium` antes de acusar defeito.)*
2. Juiz completo por clipe (gera JSON + 3 frames PNG em `_frames/`):
   ```bash
   .venv/bin/python scripts/revisar_clipe.py episodios/<NN-slug>/assets/clipes-cena/scene_00.mp4
   ```
3. **Inspeção visual nativa:** abra os 3 arquivos PNG indicados em `frames` no JSON de revisão e confira:
   - Avatar bate com `{{DESCRICAO_AVATAR}}`?
   - Roupa está limpa (sem logo ou estampa inventada)?
   - Enquadramento e cenário batem com o roteiro?
   - Só regenere uma cena depois de identificar o defeito exato e **corrigir o prompt** correspondente.

### 7. Montar o vídeo final (2 opções)

- **Opção A — Montagem Rápida (`scripts/montar.py`):**
  ```bash
  .venv/bin/python scripts/montar.py \
    episodios/<NN-slug>/assets/clipes-cena \
    episodios/<NN-slug>/output/video-final.mp4 \
    episodios/<NN-slug>/assets/legendas.json
  ```
- **Opção B — Acabamento estilo CapCut com Legenda Karaokê (`hyperframes-karaoke/`):**
  ```bash
  .venv/bin/python hyperframes-karaoke/gerar_karaoke.py episodios/<NN-slug>
  npx --yes hyperframes@0.8.147 render -q high -f 30 -o episodios/<NN-slug>/output/video-karaoke.mp4
  ```

### 7b. (Opcional) Preparar e ensaiar publicação (`DRY_RUN=1`)
- Para Instagram Reels, comprima para ~12–15 MB antes do upload:
  ```bash
  ffmpeg -y -v error -i episodios/<NN-slug>/output/video-karaoke.mp4 \
    -c:v libx264 -crf 27 -preset slow -pix_fmt yuv420p \
    -c:a aac -b:a 112k -movflags +faststart episodios/<NN-slug>/output/upload-ig.mp4
  ```
- Sempre rode primeiro o ensaio (`DRY_RUN=1`) em `scripts/ig_publicar.py` e `scripts/yt_shorts_agendar.py`. Só altere para `DRY_RUN=0` após conferência e autorização explícita do usuário.

---

## Gate de Custo e Anti-Desperdício (Nunca Quebrar)

Cada cena no Omni 1.2 Flash custa **24 créditos**.
1. **Princípio mestre:** *"não vi o clipe na tela" nunca significa "não gerou"*. **Quem decide é o saldo** (`ler_creditos()`) junto com `top_edit_id()` após recarregar a página.
2. **Idempotência:** `assets/gerados.json` grava `status: "solicitada"` **antes** do clique. Se a internet cair ou o script parar, rodar novamente reconcilia sem cobrar duas vezes.
3. **Download por `edit_id`:** o robô sempre baixa pela URL `/edit/<id>` e casa exatamente o `aria-label` (nunca por coordenada fixa, porque "Baixar mídia" e "Mover para a lixeira" ficam muito próximos).
4. **Falha silenciosa (~20% no Flow):** se não criar tile e o saldo não tiver caído, `gerar_lote.py` tenta de novo até `MAX_TRIES`.
5. **Um `browser-harness` por vez** no mesmo navegador — nunca dispare dois lotes simultâneos na mesma aba.

---

## Erros Clássicos do Modelo e Vacinas no Prompt

| Erro comum | Vacina obrigatória no `cenas.json` |
|---|---|
| Camiseta ganha logo de time/marca | *"sem estampa, sem logotipos e sem marcas"* em **todas** as cenas |
| Cenário clichê artificial | Descrever texturas, objetos e luz específicos do cenário desejado |
| Fala cortada no meio | Manter fala entre **15 e 18 palavras** |
| Avatar muda de rosto/roupa | Repetir descrição completa do avatar em **todas** as cenas |
| Fala em inglês | Incluir `"em português do Brasil"` + diálogo entre aspas |
| Texto/preço embaralhado na cena | Nunca pedir texto na imagem da IA; adicionar legendas só na pós-produção |
