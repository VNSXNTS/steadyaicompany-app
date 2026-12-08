# Steady AI Company

Painel + backend que coordenam uma equipe de 19 agentes de IA (CEO + especialistas, incluindo 6 do método low ticket, ver `docs/LOW-TICKET.md`) para criar e vender produtos digitais, **com você aprovando toda ação de risco**. Estado real do projeto em `PROJECT_STATUS.md`.

## Rodar em desenvolvimento
Requisitos: Python 3.12+, Node 22+.

```bash
# backend
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000   # lê o .env da raiz do repositório (ou backend/.env) sozinho
# painel (outro terminal)
cd frontend
npm install
npm run dev                      # http://localhost:5173, proxy para :8000
```
Para servir o painel pelo backend: `npm run build` e abra http://localhost:8000. Entre com a conta do proprietário.

Crie o `.env` copiando `.env.example` e preencha ao menos `OWNER_EMAIL` e `OWNER_PASSWORD` (12+ caracteres). O servidor lê o `.env` ao iniciar; variável já definida no terminal vence o arquivo, valores vazios são ignorados, e nada é registrado em log. `STEADY_SKIP_DOTENV=1` desliga a leitura.

## No Windows, sem terminal

Na raiz do repositório: `instalar.bat` (uma vez; usa o Python 3.13 normal, numa pasta `.venv313`), depois `iniciar.bat` (abre o painel em http://localhost:8765). `testar-ollama.bat` confere o Ollama local com uma pergunta real (custo zero). No primeiro início, `OWNER_EMAIL` e `OWNER_PASSWORD` criam a conta; depois a senha pode sair do `.env` (o servidor continua subindo) e a troca é pelo painel.

Com 4 GB de memória, use `OLLAMA_MODEL=qwen2.5:1.5b` (padrão): num notebook com 4 GB, a resposta curta levou cerca de 30 s e uma tarefa de agente cerca de 50 s.

## Com Docker (PostgreSQL)
Defina `OWNER_EMAIL`, `OWNER_PASSWORD` (mínimo 12 caracteres) e `POSTGRES_PASSWORD` no `.env` e rode `docker compose up --build`. Painel em http://localhost:8000.

## Autenticação
- A primeira inicialização cria a conta proprietária a partir de `OWNER_EMAIL` e `OWNER_PASSWORD`; usuários e hashes de senha ficam no banco. O hash usa **argon2id** (`argon2-cffi`); senhas antigas em PBKDF2 são convertidas sozinhas no primeiro login certo.
- O login usa sessão opaca em cookie `HttpOnly`, `SameSite=Strict`, com validade de 12 horas; o token só existe em hash no banco e o logout o apaga no servidor. `AUTH_COOKIE_SECURE=true` deve ser usado atrás de HTTPS.
- Login, falha, bloqueio e logout são gravados na auditoria (`audit_logs`, ações `auth.*`). A senha nunca é gravada; em falhas nem o e-mail digitado é gravado.
- Após cinco falhas de login do mesmo IP em 15 minutos, novos logins desse IP são bloqueados por 15 minutos. Após **dez falhas na mesma conta** (de qualquer IP) em 15 minutos, a conta fica bloqueada por **15 minutos**, inclusive para a senha certa. Para liberar antes: `python -m app.cli unlock <email>` no servidor. Os contadores ficam no banco.
- **CSRF:** além do `SameSite=Strict`, toda requisição que muda dados feita com o cookie de sessão precisa do cabeçalho `X-CSRF-Token`. O valor é derivado da sessão e vai num cookie legível `steady_csrf`; o painel envia sozinho. Integrações com `X-API-Key` não precisam dele.
- `ADMIN_API_KEY` é opcional e vem **vazia** (`X-API-Key` desligada). Só preencha se uma integração precisar dela; o painel não usa. Sem conta proprietária e sem chave de integração, endpoints protegidos falham fechados.
- Todos os segredos do `.env.example` ficam vazios de propósito. Não existe senha padrão.
- A senha inicial é criada apenas quando a conta não existe. Para administrar contas, use a linha de comando, dentro de `backend/` (a senha é pedida sem eco, duas vezes, ou lida da entrada com `--password-stdin`; **nunca** como argumento):
  ```
  python -m app.cli create-user voce@exemplo.com
  python -m app.cli set-password voce@exemplo.com   # encerra as sessões abertas da conta
  python -m app.cli unlock voce@exemplo.com         # tira o bloqueio por conta
  python -m app.cli disable-user voce@exemplo.com   # também encerra as sessões
  python -m app.cli enable-user voce@exemplo.com
  python -m app.cli list-users
  ```
  No Docker: `docker compose exec backend python -m app.cli ...`.
- Ainda não existe tela de usuários nem troca de senha pelo painel.


**Trocar a senha:** pelo painel, em Configurações → Trocar senha (pede a senha atual; ao trocar, as outras sessões são encerradas e esta continua). Pelo terminal: `python -m app.cli set-password <email>`.

## Painel
Telas: Visão geral, Agentes, Tarefas, Comunicação, Experimentos, Aprovações, Produtos, Financeiro, Configurações. Arquivos gerados por ferramentas (ex.: planilha Steady Payoff) baixam pela tarefa; o servidor recusa o download se o arquivo mudou desde a geração (SHA-256). Testado só de forma automatizada nesta fase; teste manual no navegador ainda pendente.

## Banco de dados
O esquema nasce só de migrações Alembic, executadas ao iniciar o backend. `DATABASE_URL` vazio = SQLite local; `postgresql+psycopg://...` = PostgreSQL. Backup e restauração: `python -m app.database.backup backup|verify|restore` (em `backend/`). Guia completo, com o que foi e o que NÃO foi testado (Docker compose não foi): [docs/BANCO.md](docs/BANCO.md).

## Experimentos de validação de oferta
Teste com orçamento pequeno e critérios de parada definidos antes de gastar, com CPA, ROI e recomendação por regras; exige sua aprovação para começar e recusa marcar como validada uma oferta que não cumpriu as regras. O sistema não gasta nem publica anúncio: você roda a campanha e registra gasto e vendas. Fase 16b: antes de pedir aprovação, exige 3 ângulos de criativo e um checklist atestado por você; considera a data de um evento sazonal; e só deixa criar a etapa de **escala** a partir de um experimento já validado (com nova aprovação). Tem tela em **Experimentos** no painel (e a API). Não garante lucro. Guia e limites: [docs/EXPERIMENTOS.md](docs/EXPERIMENTOS.md).

## IA e custos
- `LLM_PROVIDER=mock` (padrão): não chama modelo; saída marcada `[MOCK]`.
- `LLM_PROVIDER=ollama`: modelo local gratuito (`OLLAMA_URL`, `OLLAMA_MODEL`). Para conferir o SEU Ollama de verdade: `python backend/scripts/check_ollama.py` (use `--no-generate` para só checar disponibilidade).
- `LLM_PROVIDER=claude` ou `gemini` (pagos, código pronto, **ainda não testado contra o serviço real**): só rodam com `AI_MONTHLY_BUDGET_USD` maior que zero **e** chave, modelo e preços por milhão de tokens preenchidos (o sistema não assume preço nenhum). Antes de cada chamada o pior caso de custo é comparado ao orçamento restante. `LLM_FALLBACK_PROVIDER=ollama` faz o sistema usar o Ollama local quando o pago está bloqueado; sem reserva, a tarefa fica pendente (modo reduzido).
- Provedores pagos ficam bloqueados enquanto `AI_MONTHLY_BUDGET_USD=0`.
- Se o provedor cair, o sistema entra em modo reduzido: tarefas de IA ficam pendentes e o resto funciona.

## Testes
```bash
cd backend && python -m pytest -q          # 96 testes coletados: 93 passam em SQLite e 3 (só PostgreSQL) são pulados
# em PostgreSQL real: TEST_DATABASE_URL=postgresql+psycopg://... (banco DESCARTÁVEL) python -m pytest -q   # 96 passam
cd frontend && npm ci && npm test && npm run build   # 11 testes + tsc + vite build
```
Se `npm test` acusar "no tests" ou erros de carregamento, apague `node_modules` e rode `npm ci`. No Windows, se o pytest quebrar com `module 'collections' has no attribute 'Callable'`, rode `pip uninstall -y pyreadline`.

## Observabilidade
Logs JSON no stdout com `request_id`; `GET /health` (público) informa banco e provedor.

## Limitações atuais
Telegram só testado contra servidor falso (ver `docs/TELEGRAM.md`), Claude/Gemini só testados contra servidores falsos, workflows n8n sem envio de e-mail testado, sem gerenciamento de usuários no painel, sem backup agendado (o backup é manual). Não há promessa de funcionamento 24h: isso depende da infraestrutura onde você hospedar.

Workflows n8n e webhooks autenticados: `workflows/n8n/` e `docs/N8N.md`.

### Steady Payoff: planilha + guia + pacote (Fase 13)
Peça ao CEO o roteiro `steady_payoff_release` (painel: Tarefas → Roteiro). Ele gera a planilha e o guia PDF, revisa os dois e monta `Steady-Payoff-Bundle.zip`. Para ligar o pacote a um produto, use o botão **Gerar pacote** na tela Produtos (ou `POST /products/{id}/release`, ou o roteiro com `params.product_id`); a mesma tela mostra o link **Baixar** (`GET /products/{id}/release`). Nada é publicado ou enviado a clientes sem sua aprovação.

### Landing page do Steady Payoff (Fase 14)
Em Agentes → Sales Manager → Nova tarefa, ferramenta `steady_payoff_landing`, entrada:
`{"price_cents": 1900, "refund_days": 14, "business_name": "Sua Empresa", "contact_email": "suporte@seudominio.com", "checkout_url": "https://...", "updated_on": "2026-11-29"}` (valores de exemplo: preço, prazo e empresa são decisões suas; `checkout_url` é opcional). Depois, no Quality Guardian, `review_landing` com `{"product_task_id": <id da tarefa anterior>, "attested": {"professional_review": true, "test_purchase": true}}` só depois de você ter feito essas duas coisas. Nada é publicado.

## Relatórios financeiros
Tela Financeiro → Relatório do período: resumo do período, PDF e CSV (resumo, vendas, despesas). Detalhes, fórmulas e limites em `docs/RELATORIOS.md`.

## Testes
Como rodar, números reais e a lista do que **não** está testado: `docs/TESTES.md`.

Produção (preparação sem custo, **não executada em Docker**): [docs/PRODUCAO.md](docs/PRODUCAO.md).
