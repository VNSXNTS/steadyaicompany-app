# PROJECT_STATUS — Steady AI Company (atualizado na Fase 26, 2026-12-07)

Legenda: ✅ funciona e testado · 🟡 parcial · ⬜ não iniciado

## Fases
| Fase | Estado | Observação |
|---|---|---|
| 1 Diagnóstico e arquitetura | 🟡 | Sem acesso ao GitHub nesta sessão; arquitetura documentada neste arquivo e no README. Diagnóstico de repositório existente não foi feito. |
| 2 Estrutura inicial | ✅ | backend/, frontend/, workflows/, Docker, .env.example |
| 3 Banco de dados | 🟡 | **Em revisão (branch `feature/fase-03-banco`, empilhada sobre o PR nº 1), não mesclada.** Feito e testado: Alembic com migração `0001` idempotente (adota banco v0.2), SQLite e **PostgreSQL 16.15 real** (suíte inteira), backup/restauração em ambos, teste de deriva modelo×migração. **Faltam/NÃO testado:** `docker compose` (sem daemon na sessão), backup agendado, trava entre réplicas, restauração entre versões do PostgreSQL. Ver `docs/BANCO.md`. |
| 4 Backend e autenticação | ✅ | Base na `main` (via pilha mesclada no PR nº 16); o PR nº 1 ficou redundante. **Fase 19 (branch `fix/fase-19-autenticacao`, **na `main` desde 2026-12-07**):** argon2id com conversão automática do PBKDF2, bloqueio por conta (10 falhas → 15 min) além do bloqueio por IP, token CSRF, linha de comando de contas. Testado em SQLite, PostgreSQL 16 e Chromium headless. **Falta:** tela de usuários e troca de senha no painel; Windows. |
| 5 Sistema de tarefas | ✅ | prioridades, dependências, retentativas, logs, cancelamento, auditoria |
| 6 CEO Agent | ✅ | pipeline fixo `new_product` de 10 passos; para na aprovação |
| 7 12 agentes | 🟡 | **Ferramentas reais em 2 lotes, sem IA, rede nem custo.** 1º lote (PR nº 5, branch `feature/fase-07-agentes`): CFO `financial_summary`, Product Creator `steady_payoff_xlsx`, Quality Guardian `review_xlsx` (recalcula no LibreOffice e confere contra cálculo independente). 2º lote (branch `feature/fase-07b-agentes`, empilhada sobre o PR nº 5, na `main`): Chief Strategy Officer `experiment_review` (regras de `experiments` + nível de confiança e riscos), Sales Manager `sales_report` (vendas, receita líquida e taxa de reembolso por produto; margem de reembolso nula sem receita bruta; **sem conversão de funil**, pois não há visitas/cliques), Competitor Analyst `offer_comparison` (só as ofertas informadas na tarefa; nada é coletado da internet). Tarefa só usa ferramenta com `input.tool`. **Faltam (6 agentes):** Market Hunter (exige token do Apify), Creative Director, Growth Strategist, Customer Success, Social Media Manager, Product Architect; **3º passo (branch `feature/fase-07c-ceo-ferramentas`, na `main`):** o CEO ganhou o roteiro opt-in `steady_payoff_build` (planilha → revisão do Quality Guardian → relatório de vendas → resumo financeiro), sem IA, custo nem etapa de risco; o roteiro `new_product` não mudou. O relatório executivo agora sinaliza revisões `rejected` e `approved_with_gaps`. Ainda sem tela de download de arquivos. |
| 8 Comunicação entre agentes | 🟡 | via dependências de tarefas; sem mensagens diretas |
| 9 Ollama e provedores | 🟡 | Mock + Ollama implementados (Ollama **não testado contra servidor real**). Claude/Gemini não implementados. |
| 10 Workflows n8n | 🟡 | 1 workflow de mineração importável; 12 faltam; backend sem webhooks |
| 11 Painel administrativo | 🟡 | **Em revisão (branch `feature/fase-11-painel`, empilhada sobre a fase 10), não mesclada.** Novo: detalhe da tarefa com resultado de ferramenta, avisos e download de arquivos (o backend confere SHA-256 antes de servir); seletor de ferramenta com entrada JSON em Agentes; seletor de roteiro do CEO (avisa da etapa de risco); telas **Comunicação** (mensagens e passagem de tarefa) e **Experimentos** (criar, plano de lançamento, pedir aprovação, registrar gasto/venda, encerrar, etapa de escala). Tudo ligado à API real, com estados de carregando, vazio e erro. **Não verificado:** teste manual no navegador desta fase (só testes automatizados e build); celular; telas de Produtos/Financeiro não foram revisadas de novo. |
| 12 Telegram | 🟡 | **Em revisão (branch `feature/fase-12-telegram`, empilhada sobre a fase 11), não mesclada.** Bot por long polling com avisos e aprovação em duas etapas, lista de autorizados, token fora de logs. **NÃO testado contra o Telegram real** (só servidor falso); sem webhook (exige HTTPS, Fase 18). Ver `docs/TELEGRAM.md`. |
| 13 Steady Payoff | 🟡 | **Integrado (Fase 13, branch `feature/fase-13-steady-payoff`, e Fase 25 no painel).** Planilha, guia PDF, duas revisões e pacote `.zip` com checksums; botão Gerar pacote e download na tela Produtos. **Falta:** guia PDF visualmente cru (7 páginas quase vazias, só texto) e exemplo com folga mensal $0.00; página de vendas fora do repositório; checkout/entrega ao cliente (depende da sua conta na plataforma de vendas); abrir PDF/XLSX em Excel/Acrobat. |
| 14 Landing + checklist | 🟡 | **Na `main` desde 2026-12-07** (trazida da branch `feature/fase-14-landing-v2`, que tinha ficado fora da sequência). `steady_payoff_landing` gera `index.html`, `refund.html` e `privacy.html`; `review_landing` aplica o checklist de 20 itens (18 automáticos, 2 atestados pelo proprietário). Conferida em tela de computador e de celular. **Falta:** revisão profissional dos textos de política, checkout real e publicação (dependem do proprietário). |
| 15 Marketing e vendas | ⬜ | |
| 16 Financeiro e relatórios | 🟡 | **Relatório do período + exportação CSV/PDF prontos e testados (branch `feature/fase-16-relatorios`, na `main`; ver `docs/RELATORIOS.md`).** Continuam sem existir: moeda em vendas/despesas gerais, conversão de moedas, relatório agendado/enviado por e-mail. **Recorte 16a (antecipado, na `main` via branch `feature/fase-16a-experimentos`, empilhada sobre o PR nº 2):** experimentos de validação com CPA, ROI e recomendação por regras, só API. Primeiro teste: EUA/USD (decisão do proprietário). Parâmetros do 1º experimento ainda a definir. **Recorte 16b (branch `feature/fase-16b-validacao`, empilhada sobre o PR nº 3, na `main`):** checklist atestado + 3 ângulos antes de pedir aprovação, evento sazonal, escala só após validar. Order bump, tela e conversão de moedas **não existem**. Ver `docs/EXPERIMENTOS.md`. |
| 17 Testes completos | 🟡 | **Branch `feature/fase-17-testes` (base `main`), **na `main` desde 2026-12-07**.** SQLite 434 passed/3 skipped, PostgreSQL 437/0, cobertura de linhas 98%, painel 26. Achou e corrigiu uma brecha da regra nº 3 (grafia da ação de risco). Lista honesta do que não está testado em `docs/TESTES.md`. |
| 18 Produção | 🟡 | **Só a parte sem custo, branch `feature/fase-18-producao`.** `docker-compose.prod.yml`, `deploy/Caddyfile`, `deploy/backup.sh`, cabeçalhos de segurança, `docs/PRODUCAO.md`. **Nada foi executado em Docker/Caddy** (sem daemon). Hospedagem, domínio e HTTPS reais ficam com você (custo). |
| 20 Agentes low ticket | 🟡 | **Branch `feature/fase-20-agentes-low-ticket` (base `fix/fase-19-autenticacao`), **na `main` desde 2026-12-07**.** 4 agentes novos do método do curso "A Rota do Low Ticket" (17 no total): Concept Analyst (`offer_triage`, `offer_election`), Adjacency Modeler (`adjacency_check`), Offer Builder (`launch_kit`), Campaign Planner (`campaign_plan`). Por regras, sem IA, rede nem custo. Ver `docs/LOW-TICKET.md`. |
| 20b Rota e necessidade | 🟡 | **Branch `feature/fase-20b-rota-necessidade` (base `feature/fase-20-agentes-low-ticket`), **na `main` desde 2026-12-07**.** +2 agentes (19 no total): Route Scout (`saturation_check`, Aula 4) e Need Validator (`real_need_check`, Aula 5). Por regras, sem IA, rede nem custo. |
| 21 Coleta automática | 🟡 | **Branch `feature/fase-21-coleta-automatica` (base `feature/fase-20b-rota-necessidade`), **na `main` desde 2026-12-07**.** Market Hunter ganhou ferramenta (`ad_library_mining`, Apify com teto de gasto); Concept Analyst lê a página e preenche a concepção com o Ollama (`concept_extraction`); Need Validator mede a procura no YouTube (`youtube_demand`, cota com teto). Migração `0006` (`connector_usage`). **Nada testado contra os serviços reais** (só servidores falsos). Próximo: o CEO rodar a sequência sozinho (Fase 22). |
| 22 Escolha e modelagem | 🟡 | **Branch `feature/fase-22-escolha-modelagem` (base `feature/fase-21-coleta-automatica`), **na `main` desde 2026-12-07**.** Regras das aulas Módulo 2 Aula 3 (escolha da melhor oferta) e Módulo 3 Aula 1 (modelagem por adjacência) nos agentes existentes: perguntas do produto, nível da persona e procura na triagem; desempate da eleição pelo gasto estimado por dia; teste de proximidade, núcleo que fica e pedido de 5 vizinhos na adjacência. Por regras, sem IA, rede nem custo. SQLite 564 passed/3 skipped. **Não rodado:** PostgreSQL, Windows, painel. |
| 23 CEO roda a mineração | 🟡 | **Branch `feature/fase-23-ceo-mineracao` (base `feature/fase-22-escolha-modelagem`), **na `main` desde 2026-12-07**.** Roteiro `low_ticket_mining`: mineração (pede aprovação por gastar crédito do Apify) → concepção de cada candidata pelo Ollama → triagem → eleição sugerida; a escolha final fica com você. Campo de termos no painel. SQLite e painel testados com servidores falsos. **Não testado:** Apify, Ollama e páginas reais; PostgreSQL; Windows; navegador. |
| 24 Modelagem prática | 🟡 | **Branch `feature/fase-24-modelagem-pratica` (base `feature/fase-23-ceo-mineracao`), **na `main` desde 2026-12-07**.** Aula Módulo 3, Aula 2: `modeling_compare` compara ideias de modelagem, descarta o que não serve, sugere a direção e registra a escolha humana; checagem final da etapa 12 em `adjacency_check`. Por regras, sem IA, rede nem custo. **Não rodado:** PostgreSQL, Windows; painel sem mudança. |
| 25 Steady Payoff no painel | 🟡 | **Branch `feature/fase-25-steady-payoff-painel` (base `feature/fase-24-modelagem-pratica`), **na `main` desde 2026-12-07**.** `POST /products/{id}/release` e tela Produtos com gerar/baixar pacote. Rodado de ponta a ponta com LibreOffice real (5 etapas concluídas). **Não rodado:** PostgreSQL, Windows, navegador real (só testes de componente). |
| 26 Lançamento na prática | 🟡 | **Na `main` desde 2026-12-07.** Aulas do Módulo 4 (material) e Módulo 5 (página, mockups, Hotmart): `launch_kit` com plano básico + completo e os passos das aulas; `launch_check` confere o lançamento antes de publicar (reembolso igual na página e na plataforma, cada botão no checkout certo, sem link antigo, área de membros, testes). Por regras, sem IA, rede nem custo. **Não rodado:** PostgreSQL, Windows; painel sem mudança. |

## Testes executados (sessão de 2026-11-21, Linux, Python 3.13, Node 22)
- Backend: `python -m pytest -q` → **56 passed**, 0 falhas, 0 erros (39 existentes + 17 em `test_auth_security.py`).
- Frontend: `npm ci && npm test` → **3 arquivos, 11 testes passed**. `npm run build` (tsc + vite build) e `npx tsc --noEmit` saem com código 0.
- Mutação: 11 quebras deliberadas das regras de segurança (senha em texto puro, `SameSite`, `HttpOnly`, bloqueio desligado, senha/e-mail na auditoria, rotas sem proteção, logout sem apagar sessão, `X-API-Key` aberta, senha em log, senha padrão) → os testes correspondentes falharam em todas; código restaurado depois.
- **Não verificado:** o erro local "no tests, 3 errors" do Vitest **não reproduziu** num `npm ci` limpo (causa provável: `node_modules` local desatualizado; não confirmado). O pytest **não foi rodado no Windows** do proprietário (o `pyreadline` nem existe neste Linux). Login manual no navegador com o cookie `SameSite=Strict` não foi feito nesta sessão. PostgreSQL, Docker/compose, Ollama real, Telegram, n8n e geração de arquivos continuam sem teste.

## Testes da Fase 3 (sessão de 2026-11-22, Linux, Python 3.13, PostgreSQL 16.15 local sem Docker)
- Backend em SQLite: `python -m pytest -q` → **68 passed, 3 skipped** (os 3 só rodam com PostgreSQL). Em PostgreSQL real (`TEST_DATABASE_URL`): **71 passed**. Coletados: 56 anteriores + 7 em `test_migrations.py` + 8 em `test_backup.py` = 71.
- CLI de ponta a ponta em PostgreSQL real: `alembic upgrade head` → backup → dado apagado → `restore` (recusa sem `--yes`) → dado e versão `0001` de volta → `downgrade base` (0 tabelas) → `upgrade head` (12 tabelas).
- Mutação: 9 execuções em 8 regras dos testes novos (deriva modelo×migração, adoção de banco v0.2, downgrade, restore sem confirmação, senha do PostgreSQL em argumento, permissão do backup, validação do arquivo de backup, cópia de segurança do restore). Na 1ª rodada 7 falharam como esperado e **1 sobreviveu** (a validação de arquivo de lixo era coberta por outra checagem, então o teste não provava a regra). Foi acrescentado um teste específico (SQLite válido de outro sistema) e o mutante refeito falhou. Resultado final: 8 de 8 regras com teste que reage à quebra. O código foi restaurado byte a byte após cada quebra.
- **Não verificado:** `docker compose up` e os comandos `docker compose exec` (sem daemon Docker); frontend não foi reexecutado nesta fase (não foi alterado); Windows; PostgreSQL de outra versão; backup agendado.

## Testes da Fase 16a (sessão de 2026-11-22, Linux, Python 3.13, PostgreSQL 16.15 local sem Docker)
- Backend em SQLite: **93 passed, 3 skipped**. Em PostgreSQL real: **96 passed**. Coletados: 71 anteriores + 24 em `test_experiments.py` + 1 em `test_migrations.py` = 96.
- Migração `0002` na linha de comando em PostgreSQL real: `upgrade` → despesa inserida → `downgrade 0001` (tabela e coluna removidas, despesa preservada) → `upgrade`.
- Mutação: 20 quebras deliberadas das regras do experimento (CPA de equilíbrio sem taxas, ROI/CPA 0 sem base, regras de parada, validação invertida, evidência mínima, fechar validado sem checar, líquida sem reembolso, aprovação que não ativa, mercado com padrão etc.) → o teste correspondente falhou em 20 de 20; código restaurado byte a byte.
- Corrigido nesta fase: o teste de adoção de banco v0.2 usava `create_all` com os modelos atuais e deixou de representar um banco v0.2 real; passou a ser reconstruído a partir da migração `0001`.
- **Não verificado:** o vídeo de origem (só o resumo do proprietário); `docker compose`; frontend (sem tela de experimentos e não reexecutado); Windows; uso com dinheiro real; conversão entre moedas no dashboard.

## Testes da Fase 16b (sessão de 2026-11-22/23, Linux, Python 3.13, PostgreSQL 16.15 local sem Docker)
- Backend em SQLite: **143 passed, 3 skipped**. Em PostgreSQL real: **146 passed, 0 skipped**. Contagem: 96 da 16a + 1 em `test_migrations.py` + 49 em `test_validacao_escala.py` = 146.
- Mutação (primeira rodada): 14 quebras deliberadas das regras do commit `7bd49e3` → 14 detectadas. Mutação das correções da revisão (M1, L1, L2): 10 quebras (revalidação vazia, portão desligado, `assume_approved` ignorado, bloqueio também na rejeição, sem auditoria de bloqueio, sem commit antes de recusar, sem auditoria de revalidação, checklist voltando a coagir, sem `strip`) → 10 detectadas. Código restaurado byte a byte (`cmp`) nas duas rodadas.
- Migração `0003` na linha de comando em PostgreSQL real, com linha antiga: `upgrade` → padrões (`validation`, `[]`, `{}`) → `downgrade 0002` (experimento preservado) → `upgrade`. Migração e `policy.py` sem alteração nesta rodada.
- Mudança deliberada em testes existentes (commit anterior): o helper `approve` de `test_experiments.py` e 3 testes de aprovação completam o plano de lançamento antes de pedir aprovação. Nenhum teste apagado ou pulado.
- **Correções da revisão independente do PR nº 4:** M1 (aprovar revalida plano e recomendação com os dados de agora; `STOP` bloqueia a aprovação, que continua pendente; rejeitar e pedir alterações nunca são bloqueados; auditoria `experiment_approval_blocked` / `experiment_approval_revalidated`), L1 (checklist só aceita `true`/`false` reais), L2 (ângulo e gancho com `strip`; vazio ou só espaços é rejeitado).
- **Não verificado:** o vídeo (só o resumo do proprietário) e seus números; que o checklist reflita a realidade (é atestação); tela; `docker compose`; Windows; frontend; concorrência na regra de uma escala aberta (sem trava no banco, L3 da revisão); data do evento em UTC (L5 da revisão); uso com dinheiro real; mergeabilidade da pilha contra `develop`.

## Testes da Fase 7 (1º lote, 2026-11-24, Linux, Python 3.13, LibreOffice presente)
- Backend: `python -m pytest -q` → **155 passed, 3 skipped** (143 anteriores + 12 novos); os 3 skips são os testes de PostgreSQL já existentes (sem `TEST_DATABASE_URL` nesta rodada). 12 testes novos em `test_agent_tools.py`, sem skips.
- Mutação: 8 quebras deliberadas (revisor ignora hash, ignora erros de fórmula, não compara valores, lacuna vira "aprovado", sem checagem de caminho, ferramenta de outro agente, margem 0 inventada, fórmula de juros errada) → os testes falharam em todas; arquivos restaurados.
- **Não verificado:** abrir a planilha no Excel de verdade (só LibreOffice); frontend não foi alterado nem reexecutado; PostgreSQL nesta rodada; `docker compose`.

## Testes da Fase 7, 2º lote (2026-11-24)
- Backend: `python -m pytest -q` → **172 passed, 3 skipped** (155 + 17 novos em `test_agent_tools_2.py`); os 3 skips são os testes de PostgreSQL já existentes (sem `TEST_DATABASE_URL` nesta rodada).
- Mutação: 7 quebras deliberadas (confiança sempre alta, sem alerta de amostra pequena, líquido ignorando reembolso, taxa de reembolso 0 inventada, mediana virando média, preço inválido aceito, sem aviso de escopo) → os testes falharam em todas; arquivo restaurado.
- Os limiares de 30 vendas (confiança) e 10% (reembolso) são heurísticas nossas, não padrões estatísticos ou de mercado. Frontend não foi alterado nem reexecutado; PostgreSQL e `docker compose` não foram exercitados.

## Testes da Fase 7, passo do CEO (2026-11-24)
- Backend: `python -m pytest -q` → **178 passed, 3 skipped** (172 + 6 novos em `test_ceo_tools.py`); os 3 skips são os testes de PostgreSQL já existentes.
- Mutação: 5 quebras deliberadas (`$step` não resolvido, rejeição não sinalizada, lacuna não sinalizada, revisor sem dependência da geração, etapa de risco no roteiro) → os testes falharam em todas; arquivo restaurado.
- **Não verificado:** o roteiro pela interface do painel (o painel ainda não escolhe `pipeline`; só a API); execução no Excel real; frontend, PostgreSQL e `docker compose` nesta rodada.

## Testes da Fase 7, 3º lote (2026-11-24)
- Backend: `python -m pytest -q` → **189 passed, 3 skipped** (178 + 11 novos em `test_agent_tools_3.py`); os 3 skips são os testes de PostgreSQL já existentes.
- Mutação: 8 quebras deliberadas (criativo sempre aprovado, arredondamento para baixo, reembolso incluindo vendas sem reembolso, datas sem espaçamento, limite de título, post marcado como publicado, entregáveis sem checagem, guarda de taxa maior que o preço) → os testes falharam em todas; uma escapou na 1ª rodada (guarda de taxa) e o teste foi reforçado; arquivo restaurado byte a byte.
- Limites (`RISKY_PHRASES`, 90 caracteres de título) são heurísticas nossas, não regras de plataforma nem revisão jurídica.
- **Não verificado:** frontend, PostgreSQL e `docker compose` nesta rodada; uso pelo painel (só API). Market Hunter segue sem ferramenta (exige token do Apify e pode gerar custo).

## Testes da Fase 8 (2026-11-24)
- Backend: `python -m pytest -q` → **208 passed, 3 skipped** (189 + 19 novos); os 3 skips são os testes de PostgreSQL já existentes.
- Mutação: 9 quebras deliberadas (sem trava de ciclo, sem profundidade em handoff e em respostas, origem não concluída aceita, auto-envio aceito, cadeia forjável pelo chamador, handoff sem dependência da origem, sem auditoria, sem limite de tamanho) → os testes falharam em todas; arquivo restaurado byte a byte.
- Profundidade máxima 5 é heurística nossa.
- **Não verificado:** a migração `0004` em PostgreSQL e `docker compose`; frontend (sem tela de mensagens; só API); execução automática (um handoff só cria a tarefa, quem a roda é a fila normal); concorrência entre vários processos.

## Testes da Fase 9 (2026-11-24)
- Backend: `python -m pytest -q` → **236 passed, 3 skipped** (208 + 28 novos); os 3 skips são os testes de PostgreSQL já existentes. Frontend: `vitest` → **13 passed**, `tsc` e `vite build` limpos.
- Mutação: 14 quebras deliberadas no backend (arredondamento para baixo, chave/preço ausente aceitos, HTTP 4xx aceito, corpo da resposta vazando no erro, chave não enviada, reserva `mock` aceita, pior caso sem entrada ou ignorado, `max_tokens` fixo, config ignorada, reserva não aplicada, restante inventado) e 1 no frontend (restante virando 0 em vez de traço) → os testes falharam em todas; uma escapou na 1ª rodada (termo de entrada do pior caso) e o teste foi reforçado; arquivos restaurados byte a byte.
- **Ollama:** o protocolo foi testado contra um servidor HTTP LOCAL FALSO. **Nenhum Ollama real foi testado** (este ambiente não tem Ollama nem acesso ao registro de modelos). Para fechar: rodar `python backend/scripts/check_ollama.py` na sua máquina.
- **Claude e Gemini:** formato de requisição/resposta (cabeçalhos, JSON, campos de tokens) foi escrito a partir da documentação conhecida e testado só contra servidores falsos; **nenhuma chamada real foi feita** (exigiria chave e gastaria dinheiro). Preços não têm padrão: você precisa informá-los.
- Estimativa de pior caso usa 1 token a cada 3 caracteres (heurística nossa, conservadora); `AI_MAX_OUTPUT_TOKENS=1024` é padrão nosso.
- **Não verificado:** PostgreSQL e `docker compose` nesta rodada; o painel no navegador real (só testes de componente); fallback quando o Ollama cai no meio de uma chamada (a tarefa tenta de novo e, esgotadas as tentativas, falha; a reserva só cobre bloqueio do pago).

## Testes da Fase 10 (2026-11-24)
- Backend: `python -m pytest -q` → **287 passed, 3 skipped** (236 + 23 de webhooks/migração + 28 de validação dos workflows); os 3 skips são os testes de PostgreSQL já existentes.
- Mutação nos webhooks: 13 quebras deliberadas (segredo fraco aceito, comparação de segredo anulada, `action` aceita, `handoff` não removido, idempotência quebrada, leitura de tarefas sem restrição, negação sem auditoria, chave não liberada após erro, limite de tamanho, detalhes vazando em aprovações, chave sem validação, corrida sem 409, código 200 vs 201) → os testes falharam em todas. Mutação nos workflows: 8 quebras (e-mail ligado, rota inexistente, chave de idempotência instável, credencial trocada, URL real embutida, oferta inventada, endpoint de decisão, workflow ativo) → todas pegas. Arquivos restaurados byte a byte.
- **Teste real no n8n 2.35.7** (instalado via npm, CLI): importei e executei os 4 workflows novos contra um backend local (uvicorn, SQLite) com credencial Header Auth real. Resultado: backend recebeu `GET /report` 200, `GET /approvals/pending` 200, `POST /tasks` 201 (x2) e `GET /tasks/{id}` 200 (x2); o aviso de aprovação trouxe a aprovação real criada no backend; as duas tarefas enfileiradas pelo n8n rodaram depois pelo painel (`creative_check` aprovado, `offer_comparison` com mediana correta); workflow de criativos com título vazio falhou com a mensagem "Preencha…" sem enfileirar nada.
- **Não verificado:** envio de e-mail (nó desligado de propósito; nenhum SMTP testado); execução por agenda com o workflow ATIVO (os testes usaram o gatilho manual pelo CLI; a memória de "já avisei" depende do workflow ativo); importação pela interface web do n8n (usei o CLI); versões do n8n diferentes da 2.35.7; `market-hunter-mineracao.json` (não alterado, Apify/Claude, exige tokens pagos); PostgreSQL e docker compose; limite de taxa (rate limit) e de tamanho de corpo nos webhooks (ficam para o proxy da Fase 18); assinatura HMAC (hoje é segredo compartilhado, exige HTTPS).
- Credencial dos workflows: vem sem `id` (o n8n pede para selecionar a credencial `Steady Webhook` ao importar).

## Testes da Fase 11 (2026-11-25)
- Backend: `python -m pytest -q` → **300 passed, 3 skipped** (287 + 13 em `test_panel_api.py`); os 3 skips são os testes de PostgreSQL sem `TEST_DATABASE_URL`.
- Frontend: `npx vitest run` → **21 passed** (11 anteriores + 10 em `phase11.test.tsx`); `tsc --noEmit` e `vite build` limpos.
- Mutação no backend: 8 quebras (caminho fora da pasta, arquivo ausente, SHA-256, índice fora do intervalo, 409 virando 500, `risky` sempre falso, nome e tipo do arquivo, resumo da ferramenta) → pegas. Mutação no painel: 7 quebras (roteiro não enviado, link de download errado, ferramenta não enviada, JSON sem validação, centavos errados, pedir aprovação liberado com pendências, ROI inventado como 0) → pegas. Arquivos restaurados byte a byte (`cmp`).
- A prova achou 3 ferramentas sem descrição (`financial_summary`, `steady_payoff_xlsx`, `review_xlsx`); corrigido.
- PostgreSQL 16 real (local, sem Docker), 2026-11-26: `TEST_DATABASE_URL=… python -m pytest -q` → **303 passed, 0 skipped** (os 3 testes exclusivos de PostgreSQL rodaram).
- **Não verificado:** navegador real (desktop e celular), leitor de tela, `docker compose` (sem daemon na sessão).

## Testes da Fase 12 (2026-11-27)
- Backend: `python -m pytest -q` → **345 passed, 3 skipped** (300 + 45 de `test_telegram.py`; os 3 skips são os de PostgreSQL sem `TEST_DATABASE_URL`).
- Mutação: 15 quebras deliberadas (lista de autorizados ignorada, grupo e bot atendidos, aprovar sem código, código não conferido, reutilizável, sem expiração, aviso repetido, aviso marcado antes de enviar, Markdown ligado, erro de rede com URL, log do httpx ligado, auditoria com texto, nota sem limite) → pegas. **3 escaparam na primeira rodada** (erro com URL, log do httpx, auditoria com texto): os testes eram fracos; reforcei e repeti. Arquivo restaurado com `cmp`.
- **Não verificado:** Telegram real (token, entrega de mensagens, `getUpdates` real), mais de uma instância do bot, reinício com códigos pendentes.

## Fase 12b — correções da revisão (2026-11-28)
- Origem: revisão independente (2 revisores, somente leitura) sobre a pilha de PRs. Nenhum achado crítico. Corrigidos 6 achados de gravidade alta/média (ver CHANGELOG).
- Backend: `python -m pytest -q` → **362 passed, 3 skipped** (345 + 17). Mutação: 12 quebras (reserva, trava de orçamento, claim atômico, aprovar cancelada, decisão atômica, entrada sobrescrevendo, cancelar sem rejeitar, `isdigit`, bot sem proteção, log com texto, recibo antes da tarefa, comparação não ASCII) → pegas; arquivos restaurados com `cmp`.
- **Ainda em aberto da revisão (não corrigidos):** bloqueio de login só por IP e sem limite por usuário; mensagem de aprovação do Telegram sem agente/valores (depende de decisão do proprietário); `/docs` público; `policy.is_risky` sensível a maiúsculas (sem impacto hoje); sessões e auditoria sem limpeza/limite de taxa; custo possivelmente subcontado em chamadas que expiram e nos tokens de raciocínio do Gemini (hipótese); TOCTOU do download (exige acesso ao disco); `_confirmations` sem limpeza; `ollama_url` em `/settings`.
- PostgreSQL 16 real: suíte inteira → **365 passed, 0 skipped**; o comando `pg_advisory_xact_lock` executou sem erro nos testes de orçamento.
- **Não verificado:** a exclusão entre processos (vários workers) com PostgreSQL; os testes de concorrência usam threads de um único processo. Com SQLite, rode um único processo.

## Fase 13 — Steady Payoff integrado (2026-11-28)
- Backend SQLite: `python -m pytest -q` → **379 passed, 3 skipped** (362 + 17 novos). PostgreSQL 16 real (`TEST_DATABASE_URL`): **382 passed, 0 skipped**.
- Prova de mutação: 13 mutações (hash da revisão, veredito, comparação de SHA revisado × empacotado, recheca em disco, frases proibidas, números do exemplo, páginas, aviso, `product_id`, filtro por produto, dependências do roteiro, checksums, ligação das etapas). Duas escaparam (páginas e filtro por produto); testes reforçados e as duas passaram a ser pegas.
- Operacional: guia PDF gerado e lido de volta com pypdf; pacote ZIP com checksums conferidos; roteiro de ponta a ponta com LibreOffice real, sem aprovação e sem IA.
- NÃO verificado: abrir o PDF/XLSX em leitor humano (Acrobat, Excel); aparência visual do PDF (só texto extraído); frontend não foi reexecutado (nenhuma mudança nele; a lista de roteiros vem da API); entrega ao cliente (depende de checkout/gateway do proprietário); texto do guia não passou por revisão jurídica.

## Fase 16 — Relatórios financeiros (2026-11-30)
Branch `feature/fase-16-relatorios` (base `feature/fase-13-steady-payoff`, sem a Fase 14). Resultados reais: backend SQLite 398 passed, 3 skipped; backend PostgreSQL 16 401 passed, 0 skipped; painel 26 passed (`tsc -b` e `vite build` limpos). 10 mutações no backend e 6 no painel derrubam testes (quebrei líquida, limite do período, fórmula do CSV, margem/ROI sem base, escape do PDF, auditoria, BOM, validação; links do período, período inválido, refazer busca). Uma mutação minha no painel foi um no-op (arquivo errado) e foi refeita no arquivo certo.
NÃO verificado: PDF e CSV abertos em Excel/Calc/celular; muitos milhares de linhas; Windows do proprietário. Limitação conhecida: vendas e despesas gerais não têm coluna de moeda (relatório só soma e avisa).

## Fase 17 — Testes (2026-11-30)
Resultados reais: backend SQLite 434 passed, 3 skipped; PostgreSQL 16 437 passed, 0 skipped; cobertura de linhas 98% (50 de 2565 linhas sem teste); painel 26 passed, `tsc -b` limpo. 36 testes novos. Mutações pegas: 6 nesta fase (uma delas revelou um teste fraco de logout, corrigido). **Não testado:** ver `docs/TESTES.md` (Ollama de ponta a ponta, Telegram/n8n/Claude/Gemini reais, Docker, Windows, navegador real, varredura de vulnerabilidades das dependências, revisão independente).

## Fase 17b — Correções de segurança (2026-11-30)
Branch `fix/fase-17b-seguranca` (base `feature/fase-17-testes`). SQLite 444 passed/3 skipped; PostgreSQL 447/0. `pip-audit` e `npm audit` limpos. Pendente por decisão sua: bloqueio de login por usuário (trade-off: permite trancar o dono para fora), CSRF, argon2. Ver `docs/TESTES.md`.

## Fase 18 — Preparação de produção (2026-11-30)
Branch `feature/fase-18-producao` (base `fix/fase-17b-seguranca`). Estrutura conferida por testes e `docker compose config`; lista do que NÃO foi verificado em `docs/PRODUCAO.md` seção 6.

## Verificação local (2026-11-30)
`deploy/verificar_painel.py` (Playwright) + `docs/VERIFICACAO-LOCAL.md`. Rodado aqui contra backend real: 65 verificações, 0 falhas, depois de corrigir uma falha real que o próprio script achou (tela Configurações com 51px de rolagem horizontal no celular, por causa de uma URL longa; corrigido em `Settings.tsx`). Painel: 26 testes, `tsc` e build limpos. **Ainda não rodado no seu computador nem contra o Docker de produção.**

## Fase 19 — Autenticação fechada (2026-12-01)
Branch `fix/fase-19-autenticacao` (base `feature/fase-18-producao`). Resultados reais: backend SQLite **480 passed, 3 skipped** (455 + 25); PostgreSQL 16 real **483 passed, 0 skipped**; painel **28 passed**, `tsc -b` e `vite build` limpos; `pip-audit` sem vulnerabilidades conhecidas (`argon2-cffi` 25.1.0).
- Mutação: 28 quebras no backend (hash volta a PBKDF2, sem conversão, sem rehash de argon2 fraco, hash falso não-argon2, falha sem contar por conta, bloqueio da conta ignorado, bloqueio de 24h, sucesso sem zerar, e-mail inexistente sem contar, chave sem normalizar, colisão com IP, unlock sem efeito, CSRF desligado, só em POST, aceita qualquer valor, igual ao da sessão, não ligado à sessão, sessão sem HttpOnly, CSRF sem Strict, logout sem apagar CSRF, `/auth/me` sem repor, CLI sem encerrar sessões ao trocar senha e ao desativar, senha curta aceita, repetição não conferida, senha na auditoria, conta duplicada) → 28 pegas. Uma delas foi um mutante inválido na 1ª rodada (não vazava a senha de fato) e foi refeita. Painel: 4 quebras (token em GET, token nunca enviado, cookie errado, método em minúsculas) → 4 pegas depois de reforçar 1 teste. Arquivos restaurados com `cmp`.
- Navegador real (Chromium headless via Playwright, backend uvicorn + painel compilado): login; cookies de sessão `HttpOnly`+`Strict` e CSRF legível+`Strict`; criar produto pela tela (201, com `X-CSRF-Token`); `fetch` sem token a partir da própria página → 403; recarregar e gravar de novo (201); logout apaga os dois cookies; 0 erros de JavaScript; senha ausente do log do servidor. 10 de 10.
- **Não verificado:** Windows do proprietário; Firefox/Safari/celular; atrás do Caddy/HTTPS (o cookie `Secure` depende de `AUTH_COOKIE_SECURE=true`); `docker compose exec backend python -m app.cli` (sem daemon); custo de memória do argon2id (64 MiB por login) na máquina de 4 GB e na Oracle Free — esperado pequeno, não medido; vários workers disputando o mesmo contador de bloqueio.
- **Windows do proprietário (2026-12-02, primeira rodada lá):** 5 falhas. 2 de log (diferença pytest 8×9) e 1 do `backup.sh` (bash do WSL) eram dos testes e foram corrigidas e reconferidas com pytest 8.4 e 9.1 aqui; as outras 2 eram o `.env.example` local com uma senha preenchida — os testes estavam certos (o arquivo deve ficar sem valores). Falta repetir a rodada no Windows.
- **Trade-off aceito:** quem souber o seu e-mail pode trancar a conta por 15 min de cada vez errando a senha 10 vezes. Saída: `python -m app.cli unlock <email>`.

## Fase 20 — Agentes do método low ticket (2026-12-06)
Branch `feature/fase-20-agentes-low-ticket` (base `fix/fase-19-autenticacao`). Resultados reais: backend SQLite **508 passed, 3 skipped** (480 + 28 em `test_fase20_low_ticket.py`).
- Mutação: 18 quebras (corte de visualizações e de comparação, CPM, MANTER sem as 10 características, página inativa sem descarte, página desconhecida contando como ativa, ordem do ranking, escolha sem justificativa, escolha descartada, "passou do ponto" desligado, normalização de texto, meio com elemento proibido, garantia abaixo de 7 dias, bônus repetidos, link sem https, frase de risco por pedaço de palavra, ganchos iguais, triagem de outra ferramenta) → 17 pegas. 1 sobreviveu na 1ª rodada (página desconhecida = ativa) e ganhou teste próprio; a outra que sobrevive é equivalente (trocar a ordem MANTER/INVESTIGAR no ranking não muda nada, porque uma oferta MANTER já é a melhor em todos os critérios seguintes). Arquivo restaurado com `cmp`.
- Ajustados (não removidos): 4 testes que contavam 13 agentes (agora 17) e 1 que contava 14 ferramentas (agora 19). `ToolError`, `artifacts_dir` e o registro de arquivo foram para `app/services/tool_base.py` e continuam exportados por `agent_tools`.
- **Não verificado:** PostgreSQL nesta rodada; painel (não foi alterado nem reexecutado; as ferramentas aparecem pela lista da API); Windows; os prompts dos kits num assistente de IA de verdade; os números do curso (são heurísticas dele, usadas como estão).

## Fase 20b — Rota alternativa e necessidade real (2026-12-06)
Branch `feature/fase-20b-rota-necessidade` (base `feature/fase-20-agentes-low-ticket`). Backend SQLite **525 passed, 3 skipped** (508 + 17 em `test_fase20b_rota_necessidade.py`).
- Mutação: 13 quebras (corte de saturação e sua comparação, comparação sem normalizar, diferencial superficial por pedaço de palavra, saturado com diferencial superficial, critérios ignorados, "já faz isso" ignorado, base sem dificuldade, prazo sazonal e data passada, promessa vaga desligada, sem exigir evidência de procura, sem aviso de "sem concorrência") → 13 pegas. Arquivo restaurado com `cmp`.
- Ajustadas (não removidas): as mesmas 5 contagens (19 agentes, 21 ferramentas).
- Os cortes (5 ofertas = saturado, 14 dias antes da data) e as listas de palavras são heurísticas nossas. Uma palavra foi tirada da lista de promessa vaga durante os testes ("energia" marcava tema técnico legítimo).
- **Não verificado:** PostgreSQL, painel, Windows nesta rodada.

## Fase 21 — Coleta automática (2026-12-06)
Branch `feature/fase-21-coleta-automatica` (base `feature/fase-20b-rota-necessidade`). Backend SQLite **550 passed, 3 skipped** (525 + 24 em `test_fase21_coleta.py` + 1 em `test_migrations.py`); **PostgreSQL 16 real 553 passed, 0 skipped**.
- Mutação: 19 quebras (teto diário do YouTube, contagem do dia, chave na URL, Apify sem orçamento, pior caso fora da conta, reserva zerada, token no erro, rede interna aceita, http aceito, página sem limite, script lido como texto, sem `maxTotalChargeUsd`, marca grande aceita, data mais antiga da página, característica "sim" virando true, extração aceitando provedor que não é Ollama, `views_unavailable` perdido, corte de visualizações aplicado sem dado, visualização junto com indisponível) → 19 pegas. Na 1ª rodada 3 sobreviveram e ganharam teste próprio. Arquivos restaurados com `cmp`.
- Ajustados (não removidos): contagem de ferramentas (24), versão esperada da migração (`0006`) em `test_migrations.py` e `test_backup.py`, tabela nova na lista de tabelas.
- **Não verificado:** YouTube, Apify e Ollama reais (sem rede nesta sessão; só servidores falsos); qualidade da extração do `qwen2.5:1.5b` em páginas reais; formato real do dataset do Actor do Apify (campos usados: `pageId`, `pageName`, `pageLikeCount`, `startDate`, `linkUrl`, `title`, `bodyText`, `adLibraryUrl`, os mesmos da skill `/escala`); custo real de cada execução do Apify (o sistema guarda o pior caso reservado, não o valor cobrado); painel (as ferramentas aparecem pela lista; não há tela de uso dos conectores); Windows.

## Problemas conhecidos
- Respostas dos agentes com `LLM_PROVIDER=mock` são texto de teste (marcado `[MOCK]`).
- Conta proprietária inicial vem de `OWNER_EMAIL` e `OWNER_PASSWORD`; contas extras e troca de senha só pela linha de comando (`python -m app.cli`), sem tela no painel.
- Atrás de proxy reverso o IP visto pelo bloqueio por IP é o do proxy (o bloqueio por conta não depende disso).
- A tabela `audit_logs` cresce a cada tentativa de login (inclusive bloqueadas); não há limpeza nem rotação.
- Docker/compose não foram executados (sem daemon na sessão de desenvolvimento).
- Migrações: existem `0001`, `0002` e `0003`. Mudar colunas de tabela existente exige nova migração revisada à mão; o `downgrade` da `0001` apaga todas as tabelas; instância única (sem trava de migração entre processos).

## Decisões técnicas
- SQLite local por padrão (custo zero), PostgreSQL por URL.
- Dinheiro sempre em centavos; margem e ROI são nulos quando não há base (nunca 0% inventado).
- Ações de risco sempre exigem aprovação e o criador da tarefa não pode desligar isso.
- Provedor pago só roda com `AI_MONTHLY_BUDGET_USD` > 0 e não esgotado.
- Painel com rota por hash para o SPA ocupar só `/`, sem conflito com a API.
- Sem bibliotecas de gráfico/UI: SVG próprio e Tailwind.

## Próximas tarefas
1. Conectar GitHub e subir `main`/`develop`.
2. Testar Ollama real e ajustar.
3. Autenticação: tela de usuários e troca de senha no painel (a base da Fase 19 já existe).
4. Ferramentas dos agentes (Market Hunter via Apify; Product Creator gerando XLSX).
5. Telegram; webhooks do n8n.
