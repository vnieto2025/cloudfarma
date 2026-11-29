"""procesos nocturnos

Revision ID: 1a0cff19d231
Revises: a7d7b7e5e22f
Create Date: 2026-11-29 00:22:36.168953

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1a0cff19d231'
down_revision: Union[str, Sequence[str], None] = 'a7d7b7e5e22f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Los procesos nocturnos recorren las empresas con el rol de la aplicación (sujeto a RLS): solo necesitan sus ids
    op.execute("""
CREATE OR REPLACE FUNCTION empresas_para_procesos() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT id FROM empresa WHERE estado IN ('prueba', 'activa') ORDER BY id
$$;
REVOKE ALL ON FUNCTION empresas_para_procesos() FROM PUBLIC;
""")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP FUNCTION IF EXISTS empresas_para_procesos()")
