# Agentes do método low ticket (Fases 20 e 20b)

Seis agentes seguem o método do curso "A Rota do Low Ticket". Todos trabalham **por regras, sem IA, rede nem
custo**: só usam o que você informa na tarefa. Nada é buscado na internet, publicado ou pago por eles.

Use pelo painel (Agentes → ferramenta + entrada JSON) ou pela API, com `input.tool`.

| Agente | Ferramenta | O que faz | Gera arquivo |
|---|---|---|---|
| Concept Analyst | `offer_triage` | Triagem de uma oferta minerada: 9 elementos, 10 características, sinais e CPM de referência → MANTER, INVESTIGAR ou DESCARTAR | não |
| Concept Analyst | `offer_election` | Compara de 2 a 5 triagens e indica uma; registra a sua escolha e a justificativa | não |
| Adjacency Modeler | `adjacency_check` | Confere se a nova concepção é adjacente à de referência (nem cópia, nem distante) e se o meio bate com o que mudou | não |
| Offer Builder | `launch_kit` | Kit de lançamento: prompts de produto, copy e mockups + checklist de checkout | `kit-lancamento.md` |
| Campaign Planner | `campaign_plan` | 3 criativos (dor, desejo, resultado), links com UTM e checklist de Meta + UTMify | `plano-criativos-campanha.md` |
| Route Scout | `saturation_check` | Diz se a ideia é "mais do mesmo" ou rota alternativa, pelas ofertas parecidas que você achou e pelos critérios de escolha (Aula 4) | não |
| Need Validator | `real_need_check` | Confere necessidade real e motivo de compra e se a data sazonal dá tempo (Aula 5) | não |

## Coleta automática (Fase 21)

Três ferramentas buscam os dados sozinhas, cada uma com a sua chave no `.env` (sem chave, ficam desligadas e dizem
o que falta). Nenhuma chave aparece em log, banco ou saída de tarefa.

| Agente | Ferramenta | Fonte | Custo e limite |
|---|---|---|---|
| Market Hunter | `ad_library_mining` | Biblioteca de Anúncios pelo Apify | Gasta crédito do Apify. Bloqueado com `APIFY_MONTHLY_BUDGET_USD=0`; cada execução tem teto `APIFY_MAX_RUN_USD` (padrão US$ 0,10), reservado antes de rodar |
| Concept Analyst | `concept_extraction` | Lê a página de vendas (https público) e pede ao Ollama local os 9 elementos e as 10 características | Grátis. Só Ollama: com `LLM_PROVIDER` diferente de `ollama` (e sem `LLM_FALLBACK_PROVIDER=ollama`) a ferramenta recusa |
| Need Validator | `youtube_demand` | YouTube Data API v3: soma as visualizações dos vídeos da busca | Grátis dentro da cota do Google (10.000/dia). Cada busca gasta 101 unidades; o sistema para em `YOUTUBE_DAILY_UNITS` (padrão 1.000) |

### Como ligar

1. **YouTube:** no Google Cloud, crie um projeto, ative a "YouTube Data API v3" e crie uma chave de API. Cole em
   `YOUTUBE_API_KEY` no `.env`.
2. **Apify:** na sua conta Apify, copie o token de API para `APIFY_TOKEN`. Defina `APIFY_MONTHLY_BUDGET_USD` com no
   máximo o crédito mensal gratuito do seu plano (confira o valor na sua conta; o sistema não assume nenhum).
3. **Ollama:** `LLM_PROVIDER=ollama` e `OLLAMA_MODEL=qwen2.5:1.5b` (cabe em 4 GB). Modelo pequeno erra mais:
   confira a concepção que ele preencher.

Nunca cole as chaves no chat, em issue ou em commit. Se colar sem querer, revogue e gere outra.

### Fluxo com coleta

```json
{"tool": "ad_library_mining", "terms": ["pdf pronto", "guia visual"], "country": "BR", "top": 5}
```
Cada candidata volta com `offer` (nome, links e sinais, com `views_unavailable: true`, porque a Biblioteca não mostra
visualizações de anúncios comerciais no Brasil). Passe o `page_url` e os `signals` dela para:

```json
{"tool": "concept_extraction", "page_url": "https://...", "offer_name": "...", "signals": {"...": "..."}}
```
O `result.offer` dessa tarefa vai direto em `offer_triage` (confira `page_active` e a concepção antes).

```json
{"tool": "youtube_demand", "query": "anatomia cabeça e pescoço", "region": "BR"}
```
O `result.evidence` vai em `real_need_check`.

## Ordem de uso

1. Minere ofertas (fora do sistema, ou com a skill `/escala`). Para uma ideia sua, passe antes em
   `saturation_check` e `real_need_check`.
2. `offer_triage` para cada candidata (até 5).
3. `offer_election` com os ids das triagens; depois de decidir, rode de novo com `chosen_task_id` e `justification`.
4. Escreva a nova concepção e passe em `adjacency_check` até ficar `aprovada`.
5. `launch_kit` com a concepção aprovada, nome, preço e 4 bônus.
6. Escreva os 3 ganchos e rode `campaign_plan`.

## Entradas

Concepção (usada por todas): objeto com `nicho`, `subnicho`, `persona`, `dor`, `desejo`, `pensamento_interno`,
`resultado_final`, `mecanismo`, `formato`.

```json
{"tool": "offer_triage", "offer": {
  "name": "Multímetro na Prática", "ad_url": "", "page_url": "",
  "concept": {"nicho": "...", "subnicho": "...", "persona": "...", "dor": "...", "desejo": "...",
              "pensamento_interno": "...", "resultado_final": "...", "mecanismo": "...", "formato": "..."},
  "characteristics": {"especifico": true, "melhoria": true, "tangivel": true, "organizado": true, "visual": true,
                      "pratico": true, "rapido_de_consumir": true, "facil_de_entender": true,
                      "ferramental": true, "economiza_tempo": true},
  "signals": {"views": 172000, "days_active": 9, "ads_count": 12, "page_active": true}}}
```

```json
{"tool": "offer_election", "triage_task_ids": [11, 12, 13], "chosen_task_id": 12,
 "justification": "Concepção clara e mais tração"}
```

```json
{"tool": "adjacency_check", "means": "especificacao",
 "reference_concept": {"...": "..."}, "new_concept": {"...": "..."}}
```
`means`: `comunicacao`, `formato`, `mecanismo`, `nicho` ou `especificacao`.

```json
{"tool": "launch_kit", "concept": {"...": "..."}, "product_name": "...", "price_cents": 2790,
 "currency": "BRL", "bonuses": ["...", "...", "...", "..."], "guarantee_days": 15}
```

```json
{"tool": "campaign_plan", "concept": {"...": "..."}, "product_name": "...",
 "landing_url": "https://...", "hooks": {"dor": "...", "desejo": "...", "resultado": "..."}}
```

```json
{"tool": "saturation_check", "niche": "Cabelo", "audience_size": "medio",
 "own_offer": {"promise": "...", "format": "...", "differential": "..."},
 "competitors": [{"name": "...", "promise": "...", "format": "...", "source": "link"}],
 "criteria": {"necessidade_reconhecida": true, "sinais_de_procura": true, "publico_alcancavel": true,
              "diferenca_util": true}}
```

```json
{"tool": "real_need_check", "concept": {"...": "..."},
 "evidence": {"already_does": true, "difficulty": "...", "current_alternative": "vídeos soltos no YouTube",
              "demand_source": "busca no YouTube", "demand_views": 3200000, "seasonal_date": "2027-10-12"}}
```

## Regras de decisão

**Triagem**
- DESCARTAR: 3 ou mais elementos da concepção vazios, 4 ou mais características faltando, página inativa, ou tração
  fraca (7+ dias no ar com até 1.000 visualizações e 1 anúncio, o exemplo do curso).
- MANTER: concepção completa, as 10 características e os 4 sinais no corte (10 mil+ visualizações, 7+ dias,
  5+ anúncios, página ativa). Sinal não informado conta como não atingido.
- INVESTIGAR: o resto.
- Estimativa = visualizações ÷ 1.000 × R$ 30. Serve só para comparar candidatas.

**Eleição:** ordena por veredito, depois características, concepção completa, sinais e, só no desempate,
visualizações. Ofertas descartadas não podem ser escolhidas. Sem justificativa, a escolha é recusada.

**Adjacência:** compara os textos (sem diferença de maiúsculas, acentos e espaços). Nada mudou → `copia`.
Nicho, persona, dor e mecanismo mudaram juntos → `passou_do_ponto`. Cada meio exige mudança em certos elementos e
proíbe em outros (por exemplo, `comunicacao` não pode mudar mecanismo nem formato).

**Kit de lançamento:** exatamente 4 bônus diferentes; garantia de pelo menos 7 dias (CDC, art. 49).

**Plano de campanha:** 3 ganchos diferentes; link com `https://`; ganchos conferidos contra uma lista nossa de
frases de promessa garantida ou mistério (palavra inteira).

**Rota alternativa:** 5 ou mais ofertas parecidas = saturado (heurística nossa). Mesma promessa e mesmo formato de
um concorrente, ou nicho saturado sem diferencial útil (capa, nome, bônus, preço ou visual não contam) →
`mais_do_mesmo`. Critério não atendido → `revisar`. Sem concorrente não prova oportunidade; público pequeno pode
não escalar.

**Necessidade real:** a pessoa já precisa fazer ou estudar aquilo, há dificuldade concreta e a concepção está
completa e sem promessa de mistério (segredo, descubra, milagre…) → senão `sem_base`. Sem a alternativa de hoje,
sem evidência de procura ou com menos de 14 dias até a data sazonal (heurística nossa) → `fraca`.

## Limites

- Os cortes de tração e o CPM de R$ 30 são heurísticas do curso, não regras de mercado nem prova de venda.
- As 10 características são atestadas por quem preenche a tarefa.
- A comparação da adjacência é por texto: sinônimos contam como mudança.
- Os kits são texto para você colar no assistente de IA e nas plataformas. Material, copy, mockups e anúncios
  gerados a partir deles precisam de revisão humana.
- Publicar página, ativar checkout, definir preço, criar campanha e gastar exigem a sua aprovação.
