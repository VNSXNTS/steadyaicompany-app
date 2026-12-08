# Changelog

## [Primeiro uso real no Windows – 2026-12-08]
- Rodado no notebook do proprietário (Windows, 4 GB): instalação, painel em `localhost:8765`, login, Ollama `qwen2.5:1.5b` respondendo (31,9 s, custo 0) e uma tarefa real do agente CEO concluída (52,7 s).
- Corrigido: depois que a conta existe, `OWNER_PASSWORD` pode ficar vazia com `OWNER_EMAIL` preenchido; antes o servidor não subia. Antes de a conta existir, continua exigindo os dois. +2 testes.
- Atalhos do Windows no repositório: `instalar.bat` (força o Python 3.13 normal; o `python3.13t` não tem pacotes prontos), `iniciar.bat` (porta 8765, porque a 8000 costuma estar ocupada), `trocar-senha.bat`, `testar-ollama.bat` + `backend/testar_ollama.py`.
- Modelo padrão do Ollama: `qwen2.5:1.5b` (cabe em 4 GB; o `llama3.2` não estava instalado).
- **Achado:** com o modelo de 1.5B e sem contexto da empresa, o CEO inventou que o Steady Payoff é uma ferramenta de investimento. Os agentes que usam IA precisam receber os dados reais do produto no pedido.

## [Fase 28 – guia do Steady Payoff redesenhado]
- Guia PDF com capa, passos numerados, tabela Avalanche × Snowball, gráfico da renda do exemplo (3 meses mais fracos em destaque, linha de essenciais + mínimos) e quadro de números; 4 páginas em vez de 7 quase vazias.
- Exemplo: `EXAMPLE_ESSENTIALS` 1800 → 1500. Com 1800, essenciais + mínimos passavam da média dos 3 meses mais fracos e a sobra era $0; agora $285,67 e o plano aparece no exemplo (planilha e guia usam o mesmo valor).
- A tabela do exemplo é montada a partir do texto da seção (fonte única), para a revisão continuar valendo.

## [Fase 27 – troca de senha pelo painel]
- `POST /auth/password`: só pela sessão do painel (não pela chave de integração), com CSRF e a senha atual; erros de senha atual contam no mesmo bloqueio do login; senha nova com 12+ caracteres e diferente da atual; encerra todas as sessões da conta e devolve uma nova só para quem trocou; auditado sem registrar senha. Senha atual errada responde 400 (o painel trata 401 como sessão expirada e deslogaria).
- Painel, Configurações: formulário "Trocar senha" com conferência local (tamanho, repetição, igual à atual).
- Testes: +7 no backend, +3 no painel.

## [Integração 2026-12-07 – peças que tinham ficado fora da main]
- O servidor lê o `.env` sozinho (`app/core/dotenv.py`, sem dependência nova; trazido de `fix/env-autoload`): variável já definida no ambiente vence, valores vazios são ignorados, nada vai para log, `STEADY_SKIP_DOTENV=1` desliga.
- Fase 14 (trazida de `feature/fase-14-landing-v2`): `steady_payoff_landing` (landing + reembolso + privacidade, em inglês dos EUA) e `review_landing` (checklist de 20 itens). Contagem de ferramentas: 28.

## [Fase 26 – lançamento na prática]
- Aulas do Módulo 4 (criação do material) e do Módulo 5 (página no Lovable, mockups, Hotmart).
- `launch_kit` aceita `complete_price_cents` (plano básico + plano completo com os bônus, que precisa custar mais) e traz os passos das aulas: bônus como complementos, ordem das referências dos mockups, erros comuns da IA, imagens em WebP com fundo transparente, área de membros "Baixe o material aqui", reembolso igual na página e na plataforma, um checkout por plano.
- Ferramenta nova `launch_check` (Offer Builder): confere o lançamento antes de publicar. Bloqueia reembolso diferente entre página e plataforma ou abaixo de 7 dias, botão com link de outro plano, dois planos com o mesmo checkout, link antigo, link sem https, bônus sem imagem ou com imagem repetida, material, área de membros e testes não confirmados. Avisa sobre compra-teste não feita, imagens fora de WebP e carrossel/impressão fora de 10 e capa + 12.
- `PROJECT_STATUS.md`: fases 7b a 25 marcadas como na `main`; Fase 14 existe numa branch fora da `main`. Testes: +20.

## [Fase 25 – Steady Payoff no painel]
- `POST /products/{id}/release`: gera planilha e guia, revisa os dois e monta o pacote ligado ao produto, em ordem; para na primeira etapa que falhar (as seguintes ficam pendentes em Tarefas). Não publica nem envia nada.
- Roteiro `steady_payoff_release` aceita `params.product_id` (validado: inteiro, produto existente); sem ele, o roteiro é o mesmo de antes.
- Painel, tela Produtos: coluna "Pacote de entrega" com link de download, botão Gerar pacote / Gerar de novo e aviso da tarefa onde parou.
- Testes: +14 no backend, +4 no painel.

## [Fase 24 – modelagem prática]
- Ferramenta `modeling_compare` (Adjacency Modeler): compara 2 a 5 ideias de modelagem pelas perguntas da etapa 8, descarta cópia, distantes e sem necessidade, ordena por status, procura medida e fidelidade, devolve plano B, pedido de palavras-chave e registra a escolha humana com justificativa.
- `adjacency_check` aceita `final_check` (checagem final da etapa 12).
- `docs/LOW-TICKET.md`: as 12 etapas da aula Módulo 3, Aula 2 e o exemplo multímetro → alicate amperímetro. Testes: +8.

## [Fase 23 – o CEO roda a mineração low ticket]
- Roteiro `low_ticket_mining`: mineração (aprovação obrigatória, `spend_money`) → concepção de cada candidata → triagem → eleição sugerida. `POST /ceo/plan` aceita `params` (`terms`, `candidates` 2–5, `country`); `/ceo/pipelines` informa os parâmetros.
- `concept_extraction` aceita `mining_task_id` + `candidate` (pula candidata sem página https); `offer_triage` aceita `extraction_task_id` (pulada vira DESCARTAR).
- Painel: campo "Termos de busca" quando o roteiro pede. Testes: +16 no backend, +1 no painel.

## [Fase 22 – escolha da oferta e modelagem por adjacência]
- `offer_triage` aceita (opcional) `product_checks` (4 perguntas do produto da Aula 3 do Módulo 2), `persona_level` e `demand` (procura medida). Algum "não" ou persona `avancado` impede MANTER.
- `offer_election`: perguntas do produto entram na ordem; desempate pelo gasto estimado por dia antes das visualizações; resultado lista os 10 critérios da aula.
- `adjacency_check` aceita (opcional) `proximity` (teste de proximidade) e `core_kept` (núcleo que fica) e devolve `ideas_prompt` para levantar 5 concepções vizinhas.
- `docs/LOW-TICKET.md`: campos novos, regras e referência das duas aulas com os exemplos. Testes: +14 (`test_fase22_escolha_modelagem.py`).

## [Fase 21 – coleta automática]
- `app/services/connectors.py`: YouTube Data API (chave no cabeçalho, teto diário de unidades reservado antes da chamada), Apify (bloqueado com orçamento 0; pior caso por execução reservado antes; token só no cabeçalho) e leitura de página (só https público, sem rede interna, até 2 MB, texto sem scripts).
- Ferramentas novas: `market_hunter / ad_library_mining`, `concept_analyst / concept_extraction` (Ollama local), `need_validator / youtube_demand`. `offer_triage` aceita `signals.views_unavailable`.
- Migração `0006`: tabela `connector_usage`. Novas variáveis no `.env.example` (todas vazias ou com teto seguro).
- Testes: +25. `docs/LOW-TICKET.md` com o passo a passo para ligar cada chave.

## [Fase 20b – rota alternativa e necessidade real]
- +2 agentes (19 no total), por regras: **Route Scout** (`saturation_check`: mais do mesmo × rota alternativa, a partir das ofertas parecidas informadas e dos critérios de escolha) e **Need Validator** (`real_need_check`: necessidade real, motivo de compra, promessa vaga e prazo até a data sazonal).
- `docs/LOW-TICKET.md` atualizado. Testes: +17 (`test_fase20b_rota_necessidade.py`); 5 contagens ajustadas.

## [Fase 20 – agentes do método low ticket]
- 4 agentes novos (17 no total), por regras, sem IA, rede nem custo: **Concept Analyst** (`offer_triage`: 9 elementos, 10 características, sinais e CPM de referência → MANTER/INVESTIGAR/DESCARTAR; `offer_election`: compara 2 a 5 triagens e registra escolha + justificativa), **Adjacency Modeler** (`adjacency_check`: cópia, adjacente ou "passou do ponto", e meio coerente), **Offer Builder** (`launch_kit`: kit em Markdown com prompts de produto, copy e mockups e checklist de checkout; garantia mínima de 7 dias) e **Campaign Planner** (`campaign_plan`: 3 criativos dor/desejo/resultado, links com UTM, checklist Meta + UTMify, ganchos conferidos contra frases de risco).
- `app/services/tool_base.py` com as peças comuns das ferramentas; `agent_tools` continua exportando `ToolError` e `artifacts_dir`.
- Novo `docs/LOW-TICKET.md`. Testes: +28 (`test_fase20_low_ticket.py`); 5 contagens ajustadas (17 agentes, 19 ferramentas).

## [Fase 19 – autenticação fechada]
- **argon2id** (`argon2-cffi`, MIT) no lugar do PBKDF2. Hash antigo continua sendo lido e é convertido no primeiro login certo (auditoria `auth.password_rehashed`); argon2 com parâmetros mais fracos que os atuais também é refeito. O hash usado para e-mails inexistentes agora é argon2 (mesmo tempo de resposta).
- **Bloqueio por conta:** 10 falhas na mesma conta em 15 min (de qualquer IP) bloqueiam a conta por 15 min, inclusive com a senha certa. E-mails inexistentes contam igual, para não revelar contas. O bloqueio por IP (5 falhas) continua. Sem migração: usa a tabela `login_attempts` com chave `sha256("user:" + email)`.
- **Token CSRF:** sessão por cookie + método que muda estado exige `X-CSRF-Token` = HMAC-SHA256 da sessão (403 sem ele). Cookie `steady_csrf` legível e `SameSite=Strict`; `/auth/me` repõe o cookie; logout apaga. `X-API-Key` não precisa. O painel (`lib/api.ts`) envia o cabeçalho sozinho.
- **Linha de comando** `python -m app.cli`: `create-user`, `set-password` (encerra sessões), `unlock`, `disable-user` (encerra sessões), `enable-user`, `list-users`. Senha só por prompt sem eco (duas vezes) ou `--password-stdin`; mínimo 12 caracteres; sem senha padrão; ações auditadas como `cli`, sem a senha.
- Testes no Windows (achado no PC do proprietário): 2 testes de log só passavam no pytest 9 (o logger `steady` não propaga e só o pytest 9 instala a captura nele); `conftest.py` agora sobrescreve o `caplog` para ligar a propagação durante o teste. O teste do `backup.sh` chamava o bash do WSL com caminho `C:\...` (código 127); agora usa caminho relativo e pula se não houver bash funcionando. Conferido: pytest 8.4 476 passed/7 skipped (4 por falta de `yaml` no ambiente), pytest 9.1 480/3.
- Testes: +25 no backend (`test_fase19_autenticacao.py`), +2 no painel. Ajustados (não removidos): o teste de formato do hash (agora `$argon2id$`), o de bloqueio por IP (lê a linha do IP, já que agora existe também a da conta) e o cliente de `test_fase17_e2e.py` (envia o token CSRF, como o painel).

## [Fase 18 – preparação de produção] 
- Novo `docker-compose.prod.yml`, `deploy/Caddyfile`, `deploy/backup.sh`, `docs/PRODUCAO.md`.
- App: cabeçalhos de segurança em toda resposta; HSTS só em produção.
- Testes `test_fase18_producao.py` (estrutura; **nada foi executado em Docker/Caddy**).

## Unreleased
### Verificação local
- `deploy/verificar_painel.py` e `docs/VERIFICACAO-LOCAL.md`. Correção: tela Configurações estourava a largura no celular (valores longos na grade); `Settings.tsx` ajustado.
### Fase 17b — Correções de segurança da revisão (sem custo, sem mudar o uso normal)
- Sessões vencidas e tentativas de login antigas sem bloqueio ativo são apagadas (na partida e a cada login); a auditoria não é tocada.
- `APP_ENV=production` desliga `/docs`, `/redoc` e `/openapi.json` (padrão `development` não muda nada).
- Limite de corpo de requisição de 1 MB (413; 400 para `Content-Length` inválido).
- `/settings` não mostra usuário, senha nem query da URL do Ollama.
- Confirmações vencidas do Telegram são descartadas (o dicionário não cresce).
- Varredura: `pip-audit` sem vulnerabilidades conhecidas e `npm audit` com 0.
- +10 testes (`test_fase17b_seguranca.py`); 8 de 9 mutações derrubam testes (a nona é redundante: sem `openapi_url` o FastAPI não registra `/docs`).
### Fase 17 — Testes completos e lista honesta do que não está testado
- **Correção de segurança (regra nº 3):** `policy.is_risky` comparava o texto exato, então `SPEND_MONEY`, ` spend_money` ou `spend-money` escapavam da exigência de aprovação. Agora o nome é normalizado (`policy.normalize`) e a tarefa grava o nome canônico.
- +36 testes: `test_fase17_seguranca.py` (grafias da ação de risco, **toda rota privada exige login** por varredura do OpenAPI, webhooks sem segredo, chave e cookie inválidos, lacunas de rotas, `/health` degradado, logout anônimo inofensivo) e `test_fase17_e2e.py` (fluxos completos por cookie: aprovação, recusa, pacote do Steady Payoff com SHA-256, financeiro → relatório → logout com cookie antigo recusado).
- `docs/TESTES.md`: como rodar, números reais, mutações e a lista do que NÃO está testado.
- `.gitignore`: `.coverage`.
### Fase 16 — Relatórios financeiros (resumo do período, CSV e PDF)
- `app/services/reports.py`: resumo do período em centavos (bruta, taxas, reembolsos, líquida, despesas, lucro, margem e ROI `null` sem base), despesas por categoria, vendas por produto, custo de IA à parte; CSV (resumo, vendas, despesas) com BOM e neutralização de injeção de fórmula; PDF via reportlab (texto de usuário escapado).
- Endpoints `GET /reports/summary`, `/reports/export.csv`, `/reports/export.pdf` (autenticados; período UTC inclusivo, máx. 366 dias, 50.000 linhas; exportação auditada).
- Painel: seção "Relatório do período" na tela Financeiro (datas, números reais, estados de carregando/vazio/erro, downloads). Teste existente de Finance ajustado para servir `/reports/summary`.
- Testes: +19 no backend (`test_fase16_reports.py`) e +5 no painel (`phase16.test.tsx`). Documentação em `docs/RELATORIOS.md`.
### Fase 13 — Steady Payoff integrado (planilha + guia PDF + pacote de entrega)
- Ferramentas novas (sem IA, rede ou custo): `steady_payoff_guide` (product_creator, PDF em inglês dos EUA via reportlab, números do exemplo vindos do mesmo cálculo independente da revisão da planilha), `review_pdf` (quality_guardian: arquivo+SHA-256, legibilidade, ≥3 páginas, seções, aviso "não é aconselhamento", dados de EXEMPLO, números do exemplo, frases proibidas) e `release_bundle` (monta `Steady-Payoff-Bundle.zip` com planilha, guia e `CHECKSUMS.txt` SÓ se as duas revisões estão `approved` e são dos mesmos arquivos empacotados; recheca o SHA-256 no disco).
- Roteiro novo `steady_payoff_release` (5 etapas, sem etapa de risco). O roteiro `steady_payoff_build` não mudou.
- `GET /products/{id}/release`: pacote mais recente ligado ao produto (`input.product_id` do `release_bundle`) com link de download autenticado; o download confere o SHA-256. Empacotar NÃO publica o produto.
- Dependências novas: `reportlab` e `pypdf` (Python puro).
- Testes: +17 em `test_fase13_release.py`; `test_panel_api.py` ajustado (14 ferramentas).
### Fase 12b — Correções da revisão independente
- **Orçamento de IA:** a chamada paga agora RESERVA o pior caso antes de sair (trava no processo e `pg_advisory_xact_lock` no PostgreSQL); a segunda tarefa simultânea enxerga a reserva da primeira. A reserva vira o custo real ao terminar; se o processo cair no meio, ela continua contando (erra para o lado seguro). Antes, duas tarefas simultâneas passavam a guarda e estouravam o orçamento (US$ 1,20 gastos para US$ 1,00).
- **Execução dupla:** `pendente -> rodando` é um UPDATE condicional; dois pedidos para a mesma tarefa não chamam o provedor duas vezes.
- **Cancelar x aprovar:** cancelar rejeita a aprovação pendente; aprovar tarefa que não aguarda aprovação é recusado.
- **Aprovação decide uma vez só:** UPDATE condicional em vez de ler-e-gravar; painel e Telegram simultâneos não se sobrepõem.
- **Texto da aprovação:** a `input` da tarefa fica aninhada em `details.input` e não sobrescreve mais `description`/`agent` nem escolhe `product_id`/`experiment_id`. Efeito visível no painel: a entrada aparece dentro de `input`.
- **Telegram:** números só ASCII de 1 a 9 dígitos; uma mensagem ruim não derruba o bot (só a classe do erro vai para o log).
- **Webhook:** recibo e tarefa na mesma transação (sem recibo órfão que gere 409 para sempre); segredo com caractere não ASCII dá 401, não 500.
- Testes: +17 em `test_correcoes_12b.py`.
### Fase 12 — Telegram
- `app/services/telegram_bot.py`: bot por long polling (`python -m app.services.telegram_bot`), avisos de aprovação pendente (uma vez por aprovação) e comandos `/pendentes /ver /aprovar /confirmar /rejeitar /alterar /id`. Aprovar exige código de uso único (2 min, preso a usuário e aprovação); usa o mesmo `decide_approval` do painel.
- Falha fechada: sem token o bot não roda; sem `TELEGRAM_ALLOWED_USER_IDS` ignora todos; só conversa privada. Token fora de log, erro e auditoria. `/settings` mostra o estado sem segredos. `docs/TELEGRAM.md`.
- Testes: +45 em `test_telegram.py`.
### Fase 11 — Painel completo
- Backend: `GET /agent-tools`, `GET /ceo/pipelines` (com flag `risky` por etapa), `GET /tasks/{id}/files/{index}` (caminho só do registro da tarefa; recusa com 409 arquivo ausente, fora de `ARTIFACTS_DIR` ou com SHA-256 diferente), `GET /experiments/launch-checklist`. Três ferramentas ganharam descrição.
- Painel: resultado de ferramenta e download na tarefa; ferramenta e entrada JSON ao criar tarefa; seletor de roteiro do CEO; telas Comunicação e Experimentos.
- Testes: +13 backend, +10 frontend.
### Fase 10 — n8n: webhooks autenticados e workflows
- Migração `0005` (tabela `webhook_receipts`), `app/api/webhooks.py`: `POST /webhooks/n8n/tasks`, `GET /webhooks/n8n/tasks/{id}`, `GET /webhooks/n8n/report`, `GET /webhooks/n8n/approvals/pending`.
- Segredo próprio `N8N_WEBHOOK_SECRET` (32+ caracteres, comparação em tempo constante; sem ele os webhooks respondem 503). O `X-API-Key`, o cookie do painel e o segredo do n8n não se substituem.
- Idempotência por `Idempotency-Key` (chave única no banco): reenvio do n8n não duplica tarefa. Sem `action` (recusada com 422), campo reservado `handoff` removido, `input` limitado a 20.000 caracteres, n8n só enxerga tarefas criadas por webhook.
- 4 workflows importáveis em `workflows/n8n/` (relatório diário, aviso de aprovações, criativos, ofertas), `docs/N8N.md`.
- Testes: +23 de webhooks e migração, +28 de validação dos workflows.
### Fase 9 — Provedores de IA, guarda de orçamento e painel de consumo
- `ClaudeProvider` e `GeminiProvider` (pagos). Só rodam com chave, modelo e preços por milhão de tokens informados; custo = tokens × preço, arredondado para cima; chave só em cabeçalho, nunca em URL, log, erro ou tarefa.
- Guarda de orçamento reforçada: além de "gasto >= orçamento", bloqueia a chamada cujo PIOR caso (prompt estimado + `AI_MAX_OUTPUT_TOKENS`) estouraria o orçamento. Provedor mal configurado também fica bloqueado, sem consumir tentativas.
- `LLM_FALLBACK_PROVIDER=ollama`: reserva gratuita quando o pago está bloqueado (registrada no log da tarefa); `mock` e provedores pagos são recusados como reserva.
- `GET /costs` ganhou `remaining_usd`, `by_model` e `daily`; tela Financeiro mostra restante, gasto por modelo e por dia. `GET /settings` mostra o estado de Claude/Gemini sem expor chaves.
- `backend/scripts/check_ollama.py` para você conferir o Ollama real. `.env.example` com os novos campos vazios (leitura tolerante a vazio).
- Testes: +28 backend (`test_ai_providers.py`), +2 frontend.
### Fase 8 — Comunicação entre agentes
- Migração `0004` (tabela `agent_messages`), `app/services/communication.py` e endpoints `POST /agent-messages`, `POST /handoffs`, `GET /agent-messages` (filtros `agent`, `task_id`, `kind`).
- Handoff cria uma tarefa normal para o agente de destino, dependente da tarefa de origem (que precisa estar concluída), com log nas duas tarefas e entrada na auditoria. Não concede `action` (nenhum atalho em torno da política de aprovação).
- Travas contra loop: nunca para si mesmo, nunca para agente já presente na cadeia (A→B→A), profundidade máxima 5; a cadeia fica em `input.handoff` e o sistema a sobrescreve (não dá para forjar).
- Testes: +19 em `test_communication.py`, +1 de migração.
### Fase 7 — 3º lote de ferramentas
- Creative Director `creative_check`, Growth Strategist `growth_math`, Customer Success `refund_followup`, Social Media Manager `content_calendar`, Product Architect `product_spec_check` em `agent_tools.py`. Sem IA, rede ou custo; nada é publicado, enviado ou gasto. Cada uma declara o que não sabe.
- Testes: +11 em `test_agent_tools_3.py`.
### Fase 7 — CEO com roteiro de ferramentas
- Novo roteiro opt-in `steady_payoff_build` em `ceo.py` (`POST /ceo/plan` com `pipeline`): Product Creator → Quality Guardian → Sales Manager e CFO. Sem IA, rede, custo ou etapa de risco; `new_product` inalterado.
- `GET /ceo/report` ganhou `quality_rejected_tasks` e `quality_gap_tasks`, e `attention_needed` considera ambos.
- Testes: +6 em `test_ceo_tools.py`.
### Fase 7 — 2º lote de ferramentas
- Chief Strategy Officer `experiment_review`, Sales Manager `sales_report`, Competitor Analyst `offer_comparison` em `agent_tools.py`. Sem IA, rede ou custo; só leem dados registrados ou informados na tarefa e declaram o que não sabem.
- Testes: +17 em `test_agent_tools_2.py`.
### Fase 7 — 1º lote de ferramentas reais dos agentes
- `app/services/agent_tools.py`: CFO (`financial_summary`), Product Creator (`steady_payoff_xlsx`) e Quality Guardian (`review_xlsx`). Sem IA, rede ou custo. Tarefas pedem a ferramenta com `input.tool`; sem isso o comportamento anterior (provedor de IA) é o mesmo.
- Arquivos gerados ficam em `ARTIFACTS_DIR` (padrão `storage/artifacts`) e são rastreáveis pela saída da tarefa (caminho relativo, bytes, SHA-256); ação auditada (`tool_run`).
- Nova dependência: `openpyxl`. Recálculo de fórmulas usa o LibreOffice quando existe; sem ele o revisor declara a lacuna.
- Testes: +12 em `test_agent_tools.py`.
- Validar antes de escalar (Fase 16b, antecipada): `PUT /experiments/{id}/launch-plan` (3+ ângulos de criativo e checklist atestado pelo proprietário; bloqueia `request-approval`), evento sazonal (`event_name`/`event_date`, `days_to_event`, aviso, `stop` quando a data passa sem evidência), `POST /experiments/{id}/scale` (só de experimento validado, rascunho, nova aprovação, teto maior, uma escala aberta por vez). Migração `0003`. Order bump NÃO implementado. O sistema não gasta nem publica nada; o checklist não é verificado no mundo real.
- Correções da revisão do PR nº 4: aprovar um experimento revalida o plano e a recomendação (STOP bloqueia a aprovação, que segue pendente; rejeitar/pedir alterações não são bloqueados; auditoria do bloqueio e da revalidação); checklist estritamente booleano (`"yes"` e `1` são recusados); ângulo e gancho normalizados com `strip` (vazio ou só espaços é recusado). `policy.py` e a migração `0003` não mudaram.
- Testes: `test_validacao_escala.py` (49) + 1 em `test_migrations.py`; helper de `test_experiments.py` agora completa o plano de lançamento. Backend: 143 passam e 3 pulam em SQLite; 146 passam em PostgreSQL 16.
- Experimentos de validação de oferta (Fase 16a, antecipada): `POST/GET /experiments`, aprovação (`activate_campaign`), registro de gasto e vendas, métricas (CPA, CPA de equilíbrio, líquida, lucro, ROI `null` sem base) e recomendação por regras; `validated` só se as regras permitirem. Migração `0002`. O sistema não gasta nem publica anúncios. Mercado e moeda obrigatórios, sem padrão (primeiro teste: EUA/USD, decisão do proprietário). Só API.
- Testes: `test_experiments.py` (24). Backend: 93 passam e 3 pulam em SQLite; 96 passam em PostgreSQL. Dashboard continua de uma moeda só.
- Banco (Fase 3): Alembic com migração inicial `0001` (idempotente: adota bancos v0.2 sem perda de dados); o backend migra ao iniciar e `create_all` deixou de ser usado.
- PostgreSQL 16 testado de verdade (migração e suíte inteira). Variável `TEST_DATABASE_URL` para rodar os testes em PostgreSQL (separada de `DATABASE_URL` de propósito).
- Backup e restauração: `python -m app.database.backup backup|verify|restore` para SQLite e PostgreSQL; `restore` exige `--yes` e guarda o estado anterior; arquivos com permissão 600; `docs/BANCO.md`.
- Testes: `test_migrations.py` (7) e `test_backup.py` (8). Backend: 68 passam e 3 pulam em SQLite; 71 passam em PostgreSQL. `docker compose` NÃO foi testado.
- `test_settings_hide_secrets` passou a esperar o dialeto realmente configurado (antes fixava `sqlite`).
- Autenticação real do proprietário: contas persistidas, senha com hash PBKDF2-HMAC-SHA256, sessão em cookie HttpOnly com validade de 12 horas, logout e bloqueio de login após cinco falhas em 15 minutos.
- Login do painel por e-mail e senha; a sessão não é mais armazenada no `sessionStorage`.
- `OWNER_EMAIL` e `OWNER_PASSWORD` inicializam a conta proprietária; `ADMIN_API_KEY` continua disponível para clientes de API legados.
- Cookie de sessão agora é `SameSite=Strict` (antes `Lax`).
- Auditoria de autenticação (`auth.login_success`, `auth.login_failed`, `auth.login_blocked`, `auth.logout`) sem senha e, em falhas, sem o e-mail digitado.
- `.env.example`: `ADMIN_API_KEY` e `POSTGRES_PASSWORD` agora vazios (os placeholders anteriores viravam senha padrão); documentados `OWNER_EMAIL`, `OWNER_PASSWORD`, `AUTH_COOKIE_SECURE`.
- Testes: `backend/tests/test_auth_security.py` (17 testes). Backend 56 passam (eram 39 no início do PR); frontend 11 passam.

## 0.2.0 — 2026-11-19
- Painel administrativo (React 19 + TypeScript + Vite + Tailwind): login, visão geral, agentes, tarefas, aprovações, produtos, financeiro, configurações. Servido pelo próprio backend quando `frontend/dist` existe.
- Controle de custo de IA: tabela `ai_usage`, orçamento mensal (`AI_MONTHLY_BUDGET_USD`, padrão 0), provedores pagos bloqueados sem orçamento.
- Modo reduzido: se o provedor de IA cai, tarefas de IA ficam pendentes/falham com mensagem; o resto do sistema segue.
- Provedor Ollama real (`/api/generate`, contagem de tokens, verificação do modelo instalado).
- Logs JSON estruturados com `X-Request-ID`; `/health` público.
- Novos endpoints: `/dashboard/series`, `/agents-stats`, `/costs`, `/providers/status`, `/settings`.
- Dockerfile multi-stage (build do painel + backend) na raiz.
- Testes: 36 no backend, 11 no frontend.
- Corrigido: o painel esperava `/dashboard/series` como lista, mas a API devolve `{days: [...]}` (tela em branco, achado ao rodar de verdade).

## 0.1.0
- Backend FastAPI: 13 agentes, fila de tarefas (prioridade, dependências, tentativas), aprovações obrigatórias para ações de risco, CEO Agent com pipeline `new_product`, financeiro em centavos, autenticação por chave que falha fechada.
- Workflow n8n de mineração (Meta Ads Library via Apify).
