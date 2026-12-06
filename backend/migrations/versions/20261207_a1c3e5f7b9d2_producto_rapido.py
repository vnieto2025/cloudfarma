"""producto rapido (chip Rápidos de la caja)

Revision ID: a1c3e5f7b9d2
Revises: 7c9b094ab9e7
Create Date: 2026-12-06 22:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a1c3e5f7b9d2'
down_revision: Union[str, Sequence[str], None] = '7c9b094ab9e7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('producto', sa.Column('rapido', sa.Boolean(), server_default='false', nullable=False))


def downgrade() -> None:
    op.drop_column('producto', 'rapido')
