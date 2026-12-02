# Testes e o que NÃO está testado (Fase 17)

Este arquivo existe para você saber no que confiar. "Passou" só vale para o que está na primeira lista.

## Como rodar
```bash
cd backend && pip install -r requirements.txt pytest-cov
python -m pytest -q                                   # SQLite (padrão)
TEST_DATABASE_URL=postgresql+psycopg://USUARIO:SENHA@localhost:5432/BANCO python -m pytest -q   # PostgreSQL
python -m pytest -q --cov=app --cov-report=term-missing
cd ../frontend && npm install && npx vitest run && npx tsc -b && npm run build
```
`TEST_DATABASE_URL` apaga todas as tabelas do banco indicado: use um banco só de testes. A suíte nunca lê o `.env` real (`STEADY_SKIP_DOTENV=1`) nem o `DATABASE_URL` do seu terminal.

## Números da última rodada (2026-11-30, Linux, Python 3.13, Node 22)
| Suíte | Resultado |
|---|---|
| Backend, SQLite | 444 passaram, 3 pulados (os 3 só rodam em PostgreSQL) |
| Backend, PostgreSQL 16 | 447 passaram, 0 pulados |
| Cobertura de linhas do backend (SQLite) | 98% (2565 linhas, 50 sem teste) |
| Painel (Vitest, jsdom) | 26 passaram; `tsc -b` e `vite build` limpos |
| `pip-audit -r requirements.txt` | nenhuma vulnerabilidade conhecida (2026-11-30) |
| `npm audit` (painel) | 0 vulnerabilidades (2026-11-30) |

Cobertura de linhas **não prova** que o comportamento está certo: ela só diz que a linha rodou. Por isso, cada regra importante tem um teste que falha quando eu a quebro de propósito (mutação manual; ver abaixo).

## O que está testado
- **Tarefas:** estados, prioridade, dependências, retentativas, cancelamento, execução dupla (UPDATE condicional), filtros, 404.
- **Aprovações (regra nº 3):** toda ação de risco exige aprovação; quem cria a tarefa não desliga isso; **a grafia não escapa** (`SPEND_MONEY`, ` spend_money`, `spend-money`…); decisão já tomada não muda; Telegram e painel decidindo ao mesmo tempo (só uma vence).
- **Autenticação e segurança:** hash da senha, cookie `HttpOnly` + `SameSite=Strict`, bloqueio por tentativas (por IP), logout que invalida **no servidor** (cookie antigo reaproveitado não funciona), auditoria de login sem senha, senha e cabeçalhos fora dos logs, `X-API-Key` desligada por padrão, **toda rota privada devolve 401 sem login** (varredura automática de todas as rotas do OpenAPI, para pegar rota nova esquecida sem proteção), webhooks sem o segredo são recusados.
- **Dinheiro (regra nº 7):** centavos inteiros; líquida = bruta − taxas − reembolsos; lucro = líquida − despesas; margem e ROI `null` sem base; relatório do período bate com o dashboard; CSV sem injeção de fórmula.
- **Orçamento de IA (regra nº 2):** provedor pago bloqueado com orçamento 0; reserva do pior caso (duas tarefas simultâneas não estouram).
- **Banco:** migrações Alembic, deriva modelo × migração, backup e restauração (SQLite e PostgreSQL real).
- **Agentes e CEO:** 16 ferramentas sem IA, roteiros `new_product` (10 passos, para na aprovação) e `steady_payoff_release` (5 passos, gera e revisa planilha e PDF e monta o pacote só se as duas revisões aprovam).
- **Fluxos de ponta a ponta pela API, entrando só com cookie de login:** plano → fila → bloqueio na aprovação → aprovar → conclusão; recusa mantém bloqueado; pacote do Steady Payoff baixado e conferido por SHA-256; financeiro → relatório PDF/CSV → logout.
- **Painel:** telas principais com estados de carregando, vazio e erro; relatório do período.
- **PDF do relatório:** conferido também **visualmente** uma vez (renderizado em imagem e números conferidos à mão).
- **Segurança 17b:** sessões vencidas e tentativas de login antigas são apagadas (a auditoria não); `/docs`, `/redoc` e `/openapi.json` desligados com `APP_ENV=production`; corpo de requisição acima de 1 MB recusado (413); `/settings` não mostra usuário, senha nem query da URL do Ollama; confirmações vencidas do Telegram não se acumulam.
- **Segredos:** busca por padrões de chave/token no código versionado não achou nada; `.env.example` só tem valores padrão sem segredo.

## Mutações (como sei que os testes pegam erro)
Quebrei de propósito: não normalizar a ação de risco; não gravar o nome canônico; deixar uma rota sem autenticação; `/health` sempre "ok"; aprovar sem liberar a fila; logout que não apaga a sessão no servidor; e, na Fase 16, 10 regras do relatório e 6 do painel. Cada uma derrubou pelo menos um teste. Uma mutação **não** derrubou: tirar a primeira checagem de `run_task` (só tarefas pendentes). Isso é esperado: existe uma segunda trava (`_claim`, atômica) que bloqueia do mesmo jeito. Um teste meu (logout) estava fraco e foi corrigido depois de uma mutação escapar.

## O que NÃO está testado (lista honesta)
**Integrações reais**
- **Ollama:** só o `check_ollama.py` rodou de verdade (modelo `qwen2.5:1.5b`, no seu PC). Uma tarefa de agente inteira pelo Ollama **não** foi testada de ponta a ponta.
- **Claude e Gemini:** só contra servidores falsos; custo real e contagem de tokens reais não conferidos (possível subcontagem em timeouts e nos tokens de raciocínio do Gemini).
- **Telegram:** só contra servidor falso. Nunca falou com o Telegram real.
- **n8n:** workflows nunca foram importados nem ativados; envio de e-mail não testado.
- **Apify / Market Hunter:** não existe e não foi testado (exige token e custa dinheiro).

**Infraestrutura**
- **Docker e `docker compose`:** nunca rodaram (sem daemon no ambiente de teste).
- **PostgreSQL com vários processos/réplicas:** só um processo foi testado (a trava `pg_advisory_xact_lock` não foi exercitada por dois servidores de verdade).
- **Windows do proprietário:** a suíte completa nunca rodou lá (só o login, o painel e o `check_ollama.py`).
- **Backup agendado, restauração entre versões do PostgreSQL, HTTPS, hospedagem 24h, monitoramento:** não existem (Fase 18).
- **Desempenho e carga:** nada medido. Limite de 50.000 linhas por CSV não foi testado de verdade.

**Interface**
- **Navegador real:** o painel só foi testado em jsdom. Capturas em navegador e celular existem apenas da v0.2; as telas das Fases 11, 13, 16 **não** foram vistas em navegador real nem no celular.
- **Arquivos abertos nos programas finais:** PDF e CSV no Excel/Calc, planilha no Excel (o PDF só foi conferido renderizado em Linux).
- **Acessibilidade e XSS no painel:** não auditados.
- **Teste de ponta a ponta com navegador (Playwright):** só o roteiro manual `deploy/verificar_painel.py` e, na Fase 19, uma rodada em Chromium headless (login, criar produto com token CSRF, POST sem token recusado, recarregar, logout). Não está na suíte automática.

**Segurança (itens conhecidos, abertos)**
- (Fase 19 fechou: bloqueio por conta, token CSRF, argon2id e linha de comando de contas.) Bloqueio por conta permite a quem souber o seu e-mail trancar você por até 15 min por vez (trade-off aceito; `python -m app.cli unlock`); sem limite de taxa nos webhooks; corpo enviado em pedaços sem `Content-Length` não é cortado pelo app (cabe ao proxy da produção); `/docs` fica público fora de `APP_ENV=production`; a trilha de auditoria cresce sem limpeza (de propósito); janela entre conferir e servir arquivo para download.
- **Varredura de vulnerabilidades:** só cobre o que as bases públicas conhecem no dia; não substitui revisão.
- **Revisão de segurança por pessoa independente:** não houve.

**Produto**
- A Fase 14 (landing e políticas) está fora da `main`; as políticas são modelos que **precisam de revisão profissional** antes de qualquer uso público.
- Entrega a clientes, checkout e pagamento: não existem (e você decidiu não comercializar).
- O LibreOffice é necessário para a revisão da planilha: sem ele a revisão fica `approved_with_gaps` e o pacote é recusado de propósito. No ambiente de teste ele existia; no seu PC não foi verificado.


## Fase 18 (atualização)
SQLite 455 passed/3 skipped; PostgreSQL 458 passed/0 skipped (inclui 11 testes de estrutura de produção; requerem PyYAML, senão são pulados). Mutações pegas: porta do banco publicada, cabeçalho removido, cookie sem `Secure`. **Compose de produção, Caddy e `backup.sh` não foram executados** (ver `docs/PRODUCAO.md`).
