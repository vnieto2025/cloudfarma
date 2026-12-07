"""reintentos de facturacion

Revision ID: b4d6f8a0c2e4
Revises: 7689e99bf3e3
Create Date: 2026-12-07 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b4d6f8a0c2e4'
down_revision: Union[str, Sequence[str], None] = '7689e99bf3e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('documento_venta', sa.Column('proximo_intento_en', sa.DateTime(timezone=True), nullable=True))
    op.create_index('documento_por_enviar', 'documento_venta', ['empresa_id', 'proximo_intento_en'],
                    postgresql_where=sa.text("estado IN ('pendiente','error_temporal','contingencia')"))


def downgrade() -> None:
    op.drop_index('documento_por_enviar', table_name='documento_venta')
    op.drop_column('documento_venta', 'proximo_intento_en')
