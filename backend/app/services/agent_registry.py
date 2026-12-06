"""Registro dos 19 agentes (13 originais + 6 do método low ticket, Fases 20 e 20b). Nenhum agente pode gastar dinheiro."""
from sqlalchemy.orm import Session

from app.models.entities import Agent

AGENT_DEFS = [
    ("ceo", "CEO Agent", "executive",
     "Coordena os agentes, distribui e prioriza tarefas, pede aprovações e gera relatórios executivos. Delega, não executa tudo."),
    ("market_hunter", "Market Hunter", "research",
     "Pesquisa nichos, tendências e dores do público. Anúncio ativo não prova que uma oferta vende."),
    ("competitor_analyst", "Competitor Analyst", "research",
     "Analisa páginas, ofertas, preços, bônus, posicionamento e funis dos concorrentes."),
    ("strategy", "Chief Strategy Officer", "strategy",
     "Compara oportunidades, estima custos e riscos. Toda decisão traz justificativa e nível de confiança."),
    ("product_architect", "Product Architect", "product",
     "Define estrutura, módulos, bônus, formato e especificação dos produtos."),
    ("product_creator", "Product Creator", "product",
     "Produz os arquivos reais do produto (XLSX, PDF, DOCX). Entrega arquivos, não descrições."),
    ("quality_guardian", "Quality Guardian", "quality",
     "Revisa, confere cálculos e impede produto incompleto de avançar para publicação."),
    ("growth_strategist", "Growth Strategist", "growth",
     "Define canais, funis e testes. Campanhas pagas só com aprovação."),
    ("creative_director", "Creative Director", "creative",
     "Cria conceitos, roteiros, textos e prompts de criativos. Não publica sem aprovação."),
    ("social_media", "Social Media Manager", "growth",
     "Planeja calendário e conteúdos. Publica só via integração oficial e autorizada."),
    ("sales_manager", "Sales Manager", "sales",
     "Monitora conversão e funis, aponta abandono e recomenda melhorias."),
    ("customer_success", "Customer Success", "support",
     "Responde dúvidas com documentação aprovada. Não inventa política nem promete reembolso."),
    ("cfo", "CFO & Performance Analyst", "finance",
     "Calcula receita líquida, lucro e margem. Nunca confunde faturamento com lucro."),
    # Fase 20: método low ticket ("A Rota do Low Ticket"). Ferramentas por regras; não coletam nada da internet.
    ("concept_analyst", "Concept Analyst", "research",
     "Desmonta ofertas nos 9 elementos da concepção, confere as 10 características e os sinais de tração e decide "
     "MANTER, INVESTIGAR ou DESCARTAR. A escolha final da oferta é do proprietário."),
    ("adjacency_modeler", "Adjacency Modeler", "product",
     "Confere a modelagem por adjacência: a nova concepção precisa ficar próxima da referência, sem copiar e sem "
     "passar do ponto."),
    ("offer_builder", "Offer Builder", "product",
     "Monta o kit de lançamento: prompts de produto, copy e mockups e o checklist de checkout. Não publica nada."),
    ("campaign_planner", "Campaign Planner", "growth",
     "Planeja os 3 criativos (dor, desejo, resultado), os links com UTM e o checklist de Meta e UTMify. Anunciar "
     "exige aprovação."),
    ("route_scout", "Route Scout", "research",
     "Diz se a ideia é 'mais do mesmo' ou uma rota alternativa, a partir das ofertas parecidas encontradas e dos "
     "critérios de escolha. Não busca nada na internet."),
    ("need_validator", "Need Validator", "research",
     "Confere se a concepção tem necessidade real e motivo de compra e se uma data sazonal dá tempo de lançar."),
]

AGENT_KEYS = [d[0] for d in AGENT_DEFS]


def seed_agents(db: Session, model_name: str = "") -> int:
    """Cria os agentes que ainda não existem. Idempotente."""
    created = 0
    for key, name, department, role in AGENT_DEFS:
        if db.get(Agent, key) is None:
            db.add(Agent(key=key, name=name, department=department, role=role,
                         model=model_name, can_spend=False))
            created += 1
    db.commit()
    return created
