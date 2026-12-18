# Flow Video Studio — Seu Estúdio de Vídeos com IA (Plug & Play)

Crie vídeos verticais profissionais para **Reels, YouTube Shorts e TikTok** com o **seu próprio rosto e voz (`@me`)** dentro de qualquer cenário usando o **Google Flow** — com travas automáticas para não desperdiçar créditos e edição pronta com **legendas estilo karaokê (CapCut)**.

> **Você NÃO precisa saber programar.**
> Quem instala, configura, cria os arquivos e opera os robôs para você é o seu Assistente de IA no computador.

---

## Como começar em 3 passos simples

### Passo 1 — Escolha e instale 1 Assistente de IA no seu computador
Você só precisa instalar **um** destes assistentes (todos funcionam perfeitamente com este estúdio):

- **Antigravity (Google)** *(Recomendado para iniciantes — já vem incluído na mesma assinatura do Google AI Pro ~R$ 90+/mês junto com o Google Flow, sem pagar outra assinatura!)*
- **Claude Code** (Anthropic) — se você já usa ou assina
- **Codex** (OpenAI) ou **Cursor** — se você já usa ou assina

### Passo 2 — Copie e cole o Prompt de Instalação abaixo
Abra o seu assistente dentro da pasta onde você quer guardar seus vídeos, **copie todo o bloco abaixo** e cole no chat dele:

```text
Clone o repositório público https://github.com/GaragemCodigo/flow-video-studio.git (ou use esta pasta se já estiver clonada) e siga exatamente todas as instruções do arquivo SETUP_AGENT.md:
1. Faça o diagnóstico e a instalação automática das dependências necessárias na minha máquina (uv, browser-harness, Python, ffmpeg, faster-whisper, Pillow e HyperFrames).
2. Conduza a entrevista criativa comigo em linguagem bem simples, uma pergunta por vez, para definir meu nicho, público, tom, aparência do avatar e duração dos vídeos, salvando tudo em CLAUDE.md, AGENTS.md, docs/diretriz-editorial.md e .claude/skills/meu-estudio/SKILL.md.
3. Me guie passo a passo para conectar meu Google Chrome já logado no Google Flow e validar meu saldo de créditos gastando zero créditos.
```

### Passo 3 — Responda às 5 perguntas e conecte seu Chrome
O assistente vai:
1. Instalar todas as ferramentas sozinho;
2. Fazer **5 perguntas rápidas** sobre os vídeos que você quer criar;
3. Ajudar você a ligar a conexão do seu Google Chrome com o Google Flow e confirmar seu saldo (com **0 créditos gastos**).

Depois disso, basta conversar em português normal com o seu assistente:
> *"Quero criar um vídeo novo sobre [seu assunto]. Vamos fazer o roteiro!"*

---

## O que vem dentro deste estúdio?

| Pasta / Arquivo | Para que serve (sem complicação) |
|---|---|
| `SETUP_AGENT.md` | O roteiro automático que o seu assistente lê para instalar e configurar tudo |
| `scripts/` | Os robôs com travas de segurança: conferem saldo, espaço no computador, avatar `@me`, revisam os clipes e montam o vídeo |
| `hyperframes-karaoke/` | O editor automático que junta suas cenas e cria legendas estilo **karaokê** (palavra por palavra, como no CapCut) |
| `templates/` | Modelos prontos de roteiro e regras para personalizar o seu estúdio |
| `examples/` | 4 exemplos completos prontos para inspirar: **História**, **Produto/Serviço**, **Teologia** e **Tutorial** |
| `episodios/` | Onde cada vídeo seu fica organizado em uma pasta própria (`01-meu-primeiro-video/`, `02-...`) |

---

## Proteções já ligadas para o seu bolso

- **Piloto obrigatório:** antes de gerar o vídeo inteiro, o estúdio testa apenas a **Cena 0** para você aprovar seu rosto, voz e cenário.
- **Conferência antes de clicar:** se o seu avatar `@me` não estiver marcado ou se faltar espaço no computador, o robô **aborta sem gastar 1 crédito**.
- **Caderninho anti-duplicidade (`gerados.json`):** se a internet cair no meio do caminho, você pode rodar de novo sem medo de pagar duas vezes pela mesma cena.
- **Ensaio de publicação (`DRY_RUN=1`):** nenhum vídeo é publicado nas redes sociais sem um ensaio antes e sem a sua confirmação.
