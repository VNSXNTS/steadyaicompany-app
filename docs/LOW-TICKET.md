# Agentes do método low ticket (Fases 20 e 20b)

Seis agentes seguem o método do curso "A Rota do Low Ticket". Todos trabalham **por regras, sem IA, rede nem
custo**: só usam o que você informa na tarefa. Nada é buscado na internet, publicado ou pago por eles.

Use pelo painel (Agentes → ferramenta + entrada JSON) ou pela API, com `input.tool`.

| Agente | Ferramenta | O que faz | Gera arquivo |
|---|---|---|---|
| Concept Analyst | `offer_triage` | Triagem de uma oferta minerada: 9 elementos, 10 características, sinais e CPM de referência → MANTER, INVESTIGAR ou DESCARTAR | não |
| Concept Analyst | `offer_election` | Compara de 2 a 5 triagens e indica uma; registra a sua escolha e a justificativa | não |
| Adjacency Modeler | `modeling_compare` | Compara 2 a 5 ideias de modelagem, descarta o que não serve, sugere uma direção e registra a sua escolha | não |
| Adjacency Modeler | `adjacency_check` | Confere se a nova concepção é adjacente à de referência (nem cópia, nem distante) e se o meio bate com o que mudou | não |
| Offer Builder | `launch_kit` | Kit de lançamento: prompts de produto, copy e mockups + checklist de checkout | `kit-lancamento.md` |
| Offer Builder | `launch_check` | Confere o lançamento antes de publicar: reembolso, links de checkout, bônus, área de membros e testes | não |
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

## O CEO roda a sequência (Fase 23)

Roteiro `low_ticket_mining` (painel: Tarefas → Roteiro → "Low ticket: minerar…", com o campo de termos; ou API):
```json
POST /ceo/plan {"goal": "guias visuais para técnicos", "pipeline": "low_ticket_mining",
                "params": {"terms": ["guia visual", "mapa visual"], "candidates": 3, "country": "BR"}}
```
Cria 1 + 2N + 1 tarefas (N = `candidates`, de 2 a 5; termos de 1 a 6):
1. Market Hunter `ad_library_mining` — marcada `spend_money`: fica em "Aguardando aprovação" porque gasta crédito do
   Apify. Rejeitar cancela e nada mais roda.
2. Concept Analyst `concept_extraction` para cada candidata (lê a página e pede a concepção ao Ollama local).
   Candidata sem página https, ou a mineração trouxe menos que N, é pulada sem chamar o modelo.
3. Concept Analyst `offer_triage` de cada uma (pulada = DESCARTAR). Como a Biblioteca não mostra visualizações nem se a
   página está ativa, as boas ficam em INVESTIGAR: confira a página e os números antes de decidir.
4. Concept Analyst `offer_election` com a sugestão. A escolha final continua sua: crie uma tarefa `offer_election`
   com `chosen_task_id` e `justification`.

Se o Ollama estiver desligado, a etapa de concepção falha e as seguintes daquela candidata ficam esperando.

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

### Campos da Fase 22 (opcionais)

Na triagem (Módulo 2, Aula 3: perguntas do produto, nível da persona e procura):
```json
{"tool": "offer_triage", "offer": {"...": "...",
  "product_checks": {"pronto_pratico_rapido": true, "visual_consultavel_ferramental": true,
                     "facil_de_demonstrar": true, "tarefa_especifica": true},
  "persona_level": "intermediario",
  "demand": {"source": "YouTube: como usar multímetro", "views": 5800000}}}
```
Na adjacência (Módulo 3, Aula 1: teste de proximidade e núcleo que fica):
```json
{"tool": "adjacency_check", "means": "especificacao", "reference_concept": {"...": "..."}, "new_concept": {"...": "..."},
 "proximity": {"situacao_parecida": true, "uso_semelhante": true, "mesmo_mecanismo_resolve": true},
 "core_kept": {"logica_de_compra": true, "principio_da_solucao": true, "tipo_de_ajuda": true, "forma_de_uso": true}}
```
O resultado da adjacência traz `ideas_prompt`: o pedido pronto para o assistente de IA levantar 5 concepções vizinhas
(você avalia cada uma com o teste de proximidade antes de aceitar).

## Regras de decisão

**Triagem**
- DESCARTAR: 3 ou mais elementos da concepção vazios, 4 ou mais características faltando, página inativa, ou tração
  fraca (7+ dias no ar com até 1.000 visualizações e 1 anúncio, o exemplo do curso).
- MANTER: concepção completa, as 10 características e os 4 sinais no corte (10 mil+ visualizações, 7+ dias,
  5+ anúncios, página ativa). Sinal não informado conta como não atingido.
- MANTER também exige, quando informados, as 4 perguntas do produto com "sim" e persona que não seja `avancado`
  (quem já domina o assunto não compra guia de consulta). `demand` só fica registrado; não muda o veredito.
- INVESTIGAR: o resto.
- Estimativa = visualizações ÷ 1.000 × R$ 30. Serve só para comparar candidatas.

**Eleição:** ordena por veredito, depois características, concepção completa, perguntas do produto, sinais e, só no
desempate, gasto estimado por dia e por fim visualizações (o curso escolheu o Multímetro, que gastava mais por dia,
entre duas concepções fortes). O resultado lista os 10 critérios de comparação da aula. Ofertas descartadas não podem ser escolhidas. Sem justificativa, a escolha é recusada.

**Adjacência:** compara os textos (sem diferença de maiúsculas, acentos e espaços). Nada mudou → `copia`.
Nicho, persona, dor e mecanismo mudaram juntos → `passou_do_ponto`. Cada meio exige mudança em certos elementos e
proíbe em outros (por exemplo, `comunicacao` não pode mudar mecanismo nem formato). Se `proximity` ou `core_kept`
vierem com algum "não", o status é `revisar`.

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

## Referência das aulas (Fase 22)

**Módulo 2, Aula 3 — escolha da melhor oferta.** Escolha uma das 5 candidatas com lógica, não com gosto, e registre a
justificativa. Para cada uma: abra a página e os criativos, envie a página ao agente de concepção, compare a resposta com
a oferta original e pergunte se tudo combina. Perguntas do produto: é pronto, prático e rápido? visual, consultável e
ferramental? fácil de demonstrar no criativo (dá para imprimir e mostrar)? resolve uma tarefa específica? Depois, no
criativo mais visto: visualizações, data e tempo no ar, anúncios e criativos ativos, repetição e continuidade, página
ativa e a conta do CPM de referência (total e por dia). Confira também a persona (iniciante ou intermediária, não quem já
sabe tudo) e a procura no YouTube.
Exemplos da aula: Tranças Nagô (catálogo de 20 modelos com passo a passo; 55 mil visualizações de 16 a 29/09 ≈ R$ 1.650
e cerca de R$ 118/dia; página com anúncios de 72, 56 e 35 dias e 14 ativos, um criado 7 dias antes) passou em tudo;
Osciloscópio (29 mil em 59 dias ≈ R$ 870) tem concepção forte, mas tração menor; o eleito foi o Multímetro na Prática
(172 mil em 9 dias ≈ R$ 5.160, cerca de R$ 573/dia pela conta; vídeos "como usar multímetro" com 3,8 e 5,8 milhões de
visualizações).

**Módulo 3, Aula 1 — modelagem.** Modelar é partir de uma concepção que já funciona, entender a lógica e criar a sua
versão: reduz o risco, dá clareza de estrutura e acelera. Mude com propósito, mantenha só a lógica útil e a coerência
entre público, dor, solução e formato, com identidade própria. Não é modelagem: copiar ou clonar, trocar nome ou capa,
repetir a oferta, só somar bônus ou aumentar o número de entregáveis. Os 4 meios, no exemplo do guia de osciloscópio:
1 comunicação (o mesmo guia falando com o dono da oficina: "faça toda a equipe analisar o sinal do mesmo jeito");
2 formato (em vez de procurar a ficha no PDF, digita o sensor num site e a ficha aparece); 3 mecanismo (em vez de
comparar sozinho, envia a captura e a ferramenta marca o trecho diferente e sugere os próximos testes); 4 nicho ou
aplicação (a mesma lógica de consulta rápida no guia visual de colorimetria).
Adjacência: ponto de partida (persona, situação, dor, desejo, mecanismo, formato e momento de uso); núcleo que fica
(lógica de compra, princípio da solução, tipo de ajuda, forma de uso); o que pode mudar (ferramenta, aplicação, subnicho,
persona, dor específica, resultado, comunicação); busque onde a mesma dificuldade aparece, peça 5 vizinhos à IA e aplique
o teste de proximidade. Sem vizinho, especifique (multímetro geral → multímetro para ar-condicionado e refrigeração).
Adjacente: paquímetro → micrômetro; ar-condicionado split → lavadoras. Distante (não faça): ar-condicionado → folhas de
tomate.

## Modelagem prática (Fase 24, Módulo 3, Aula 2)

As 12 etapas da aula: 1 objetivo (sair da referência e chegar a uma concepção nova, sem copiar); 2 ponto de partida
(a oferta eleita e a concepção analisada); 3 revisão rápida; 4 identificar o núcleo; 5 separar núcleo e superfície
(não copiar nome, design, textos, página nem comunicação); 6 escolher o meio; 7 pesquisar com o Chat (amplia as
opções, a decisão é humana); 8 comparar as oportunidades; 9 descartar o que não serve; 10 escolher a direção (plano B:
especificar dentro do mesmo núcleo); 11 reconstruir a concepção; 12 checagem final.

`modeling_compare` cobre as etapas 8 a 10:
```json
{"tool": "modeling_compare", "reference_concept": {"...": "..."},
 "ideas": [{"name": "Alicate amperímetro na prática", "means": "especificacao", "new_concept": {"...": "..."},
            "checks": {"situacao_parecida": true, "publico_proximo": true, "mecanismo_funciona": true,
                       "formato_faz_sentido": true, "existe_necessidade": true, "identidade_propria": true},
            "demand": {"source": "YouTube: como usar alicate amperímetro", "views": 917000}},
           {"...": "segunda ideia"}],
 "chosen_index": 0, "justification": "Modelagem fiel, nome próprio e muita procura no YouTube"}
```
- Descarta: cópia, passou do ponto ou qualquer pergunta da etapa 8 com "não" (motivo em `discarded`).
- Ordena: aprovada antes de revisar, depois a procura medida (visualizações), depois a mais fiel (menos mudanças).
- Sem nenhuma ideia boa, devolve o plano B. Devolve também `demand_prompt` (10 palavras-chave por ideia para pesquisar
  no YouTube) e, com a escolha registrada, `concept_prompt` para pedir a concepção completa sem transformar o material
  em outra coisa.
- `chosen_index` + `justification` (20+ caracteres) são opcionais; sem eles, fica só a sugestão.

`adjacency_check` aceita `final_check` (etapa 12): `publico_claro`, `dor_especifica`, `mecanismo_coerente`,
`formato_adequado`, `resultado_compreensivel`, `logica_preservada`, `identidade_propria`. Algum "não" vira `revisar`.

Exemplo da aula: do Multímetro na Prática saíram duas ideias, alicate amperímetro (adjacência, mais fiel) e multímetro
no ar-condicionado split (especificidade). O agente deu potencial 8,5 e 9,1, mas a pesquisa no YouTube mostrou muita
procura pelo alicate (vídeo com 917 mil visualizações) e pouca pelo split; a escolha foi o alicate.

## Lançamento na prática (Fase 26, Módulos 4 e 5)

O que as aulas mostram na prática, e onde isso está no sistema:

- **Material (Módulo 4):** concepção modelada + prompt num chat novo; a geração pode levar horas. Está no `launch_kit`.
- **Página (Lovable):** a copy segue bloco a bloco a página de referência; os 4 bônus são complementos do material
  principal; dois planos (no curso, R$ 17,90 sem bônus e R$ 27,90 com bônus). `launch_kit` com `complete_price_cents`.
- **Mockups:** no mesmo chat do material, referências como arquivo e na ordem (produto, bônus, composição final);
  pedir design diferente para cada bônus; fundo transparente e WebP.
- **Hotmart:** descrição com 200+ caracteres, área de membros com a aula "Baixe o material aqui", um checkout por
  plano e cada botão da página no link certo.

`launch_check`, antes de publicar:
```json
{"tool": "launch_check",
 "material": {"capa_separada": true, "paginas_numeradas": true, "pdf_completo": true},
 "members_area": {"pdf_na_area_de_membros": true, "area_publicada": true},
 "tests": {"conferida_no_computador": true, "conferida_no_celular": true, "links_abertos": true, "compra_teste": false},
 "plans": [{"name": "Plano básico", "price_cents": 1790, "checkout_url": "https://pay.hotmart.com/...",
            "button_urls": ["https://pay.hotmart.com/..."]},
           {"name": "Plano completo", "price_cents": 2790, "checkout_url": "https://pay.hotmart.com/...",
            "button_urls": ["https://pay.hotmart.com/..."]}],
 "old_links": ["link do modelo antigo"], "page_refund_days": 7, "platform_refund_days": 7,
 "bonuses": [{"name": "...", "image": "bonus1.webp"}], "page_images": ["mockup.webp"],
 "carousel_pages": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11], "print_pages": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]}
```
Devolve `ready`, `blocking` (impede publicar) e `warnings`. É conferência por regras sobre o que você informou: não
abre a página nem a plataforma. Na aula, a Hotmart ficou com 7 dias de reembolso e a página com 15: o `launch_check`
bloqueia isso.
