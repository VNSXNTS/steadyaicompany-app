"""uso dos conectores externos (Apify e YouTube)

Revision ID: 0006
Revises: 0005

Tabela nova `connector_usage` (cota e custo dos conectores da Fase 21). Não altera nenhuma tabela existente.
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "connector_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("task_id", sa.Integer(), sa.ForeignKey("tasks.id"), nullable=True),
        sa.Column("connector", sa.String(30), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("cost_micro_usd", sa.Integer(), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_connector_usage_created_at", "connector_usage", ["created_at"])
    op.create_index("ix_connector_usage_task_id", "connector_usage", ["task_id"])
    op.create_index("ix_connector_usage_connector", "connector_usage", ["connector"])


def downgrade() -> None:
    # Apaga o histórico de uso: depois disso, a guarda de cota e de orçamento do mês recomeça do zero.
    op.drop_index("ix_connector_usage_connector", table_name="connector_usage")
    op.drop_index("ix_connector_usage_task_id", table_name="connector_usage")
    op.drop_index("ix_connector_usage_created_at", table_name="connector_usage")
    op.drop_table("connector_usage")
