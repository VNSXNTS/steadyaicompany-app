# Workflows n8n

`market-hunter-mineracao.json`: minera a Biblioteca de Anúncios dos EUA via Apify, ranqueia por sinais
de escala e gera rascunhos de criativos com a API do Claude. Importe em Workflows > Import from file.
Requer APIFY_TOKEN, ANTHROPIC_API_KEY e uma planilha Google (veja a nota dentro do workflow).

Fase 10: `relatorio-diario`, `aprovacoes-pendentes`, `criativos-enfileirar` e `ofertas-para-comparacao` chamam
APENAS os webhooks `/webhooks/n8n/*` do backend, com a credencial Header Auth `Steady Webhook` (`X-Webhook-Secret`).
Passo a passo, rotas e limites em `docs/N8N.md`. Nenhum deles usa o `X-API-Key` do painel nem consegue aprovar algo.
O Telegram não passa pelo n8n: o próprio backend tem o bot (Fase 12, `docs/TELEGRAM.md`). A mineração ligada à fila também não passa pelo n8n: o CEO roda o roteiro `low_ticket_mining` (Fase 23), que pede aprovação antes de gastar crédito do Apify. Ainda não existe workflow de erro global.
