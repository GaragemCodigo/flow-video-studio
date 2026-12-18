# Roteiro — <TÍTULO DO EPISÓDIO / VÍDEO>

**Formato:** 9:16 vertical · Omni 1.2 Flash (24cr/8s) · <8 ou 12> cenas × 8s ≈ <64s ou 96s>
**Avatar:** `@me` (<DESCRIÇÃO FIXA DO SEU AVATAR: rosto, óculos, barba/cabelo, camiseta lisa sem estampa>)

> **Fontes / Referências conferidas:** ver pasta `referencias/` deste episódio. Conferir **antes** de gerar.
> **Objeto-fio da história:** <elemento visual que conecta o início ao fim — ex.: semente → mesa → pão>
> **Lema do episódio:** <uma frase resumindo a ideia central>

---

### CENA 0 — INTRO / GANCHO (0:00–0:08)
| | |
|---|---|
| **Visual** | <plano, ação do avatar, iluminação, cenário explícito + descrição física completa do avatar> |
| **Fala** | <texto exato em português do Brasil, ~15-18 palavras> |
| **Texto na tela** | <gancho curto ou título — vai para legendas.json> |

### CENA 1 (0:08–0:16)
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 2 (0:16–0:24)
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 3 (0:24–0:32)
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 4 (0:32–0:40)
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 5 (0:40–0:48)
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 6 (0:48–0:56)
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 7 — FECHO (0:56–1:04) *(se for vídeo de 8 cenas, encerre aqui; se for 12 cenas, continue até a Cena 11)*
| | |
|---|---|
| **Visual** | <avatar à frente, olhando para a câmera, iluminação coerente> |
| **Fala** | <fechamento ou convite final, ~15-18 palavras> |
| **Texto na tela** | <frase curta ou CTA final> |

### CENA 8 (1:04–1:12) *(opcional — para roteiros de 12 cenas)*
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 9 (1:12–1:20) *(opcional — para roteiros de 12 cenas)*
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 10 (1:20–1:28) *(opcional — para roteiros de 12 cenas)*
| | |
|---|---|
| **Visual** | |
| **Fala** | |
| **Texto na tela** | |

### CENA 11 — FECHO (1:28–1:36) *(se usar 12 cenas)*
| | |
|---|---|
| **Visual** | <avatar à frente, olhando na câmera, imagem escurecendo suavemente no final> |
| **Fala** | <convite final, ~15-18 palavras> |
| **Texto na tela** | <mensagem ou chamada final> |

---

## Legendas / Placas de destaque → `assets/legendas.json`
```json
{
  "0": "<TÍTULO OU GANCHO CURTO>",
  "4": "<DADO / REFERÊNCIA / DESTAQUE>",
  "7": "<CTA / FECHAMENTO>"
}
```
> **Regra:** coloque aqui **apenas** os textos curtos de placa que deseja exibir em pós-produção (ou deixe para a legenda karaokê automática do HyperFrames). Nunca peça para a IA do Google Flow escrever frases ou preços dentro da imagem.

---

## Texto de capa / legenda do post

**Opção A (gancho + contexto + convite):**
> <linha 1 — gancho forte>
> <linha 2 — desenvolvimento curto>
> <linha 3 — conclusão ou prova>
> <convite / chamada para ação>

**Opção B (direta):**
> <frase de impacto>
> <resumo em 1 ou 2 linhas>

**Opção C (curta para Reels/Shorts):**
> <frase de 1 linha>

**Hashtags:** `#<nicho> #<tema> #<subtema> #<publico>`

---

## Checklist antes de gerar
- [ ] Informações e dados conferidos em `referencias/`
- [ ] Fala de cada cena com **15 a 18 palavras** (cabe confortavelmente em 8s)
- [ ] Descrição física completa do avatar repetida em **todas** as cenas (rosto, óculos/barba/cabelo, roupa lisa **sem estampa, sem logotipos e sem marcas**)
- [ ] Cenário descrito explicitamente em cada cena (evita cenários genéricos artificiais)
- [ ] Nenhum texto, UI de site ou preço pedido para ser desenhado pela IA do vídeo
- [ ] `assets/cenas.json` criado com os prompts completos (incluindo `"em português do Brasil"` e fala entre aspas)
- [ ] `assets/legendas.json` criado (quando usar `montar.py`)
- [ ] Roteiro aprovado antes de gastar créditos

## Checklist depois de gerar
- [ ] Piloto da Cena 0 passou em `scripts/revisar_clipe.py` (fala + 3 frames PNG conferidos)
- [ ] `scripts/auditar_episodio.py` retornou 0 inconsistências
- [ ] Todo clipe restante passou em `scripts/revisar_clipe.py`
- [ ] `output/video-final.mp4` (via `montar.py`) ou `output/video-karaoke.mp4` (via `hyperframes-karaoke/`) montado e revisado
- [ ] Duração adequada para Reels/Shorts/TikTok (≤ 90s)
