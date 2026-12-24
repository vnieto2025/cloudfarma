"""libro de controlados

Revision ID: a4c7e21f9b30
Revises: 35a0110e7b02
Create Date: 2026-12-24 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'a4c7e21f9b30'
down_revision: Union[str, Sequence[str], None] = '35a0110e7b02'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('libro_cierre',
    sa.Column('sede_id', sa.Uuid(), nullable=False),
    sa.Column('grupo', sa.Text(), nullable=False),
    sa.Column('desde', sa.Date(), nullable=False),
    sa.Column('hasta', sa.Date(), nullable=False),
    sa.Column('saldos', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('movimientos', sa.Integer(), nullable=False),
    sa.Column('huella', sa.Text(), nullable=False),
    sa.Column('nota', sa.Text(), nullable=True),
    sa.Column('cerrado_por', sa.Uuid(), nullable=False),
    sa.Column('empresa_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('hasta >= desde', name='ck_libro_cierre_periodo'),
    sa.ForeignKeyConstraint(['cerrado_por'], ['usuario.id'], ),
    sa.ForeignKeyConstraint(['empresa_id'], ['empresa.id'], ),
    sa.ForeignKeyConstraint(['sede_id'], ['sede.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('empresa_id', 'sede_id', 'grupo', 'desde', name='uq_libro_cierre_periodo')
    )
    op.add_column('conteo', sa.Column('motivo_diferencia', sa.Text(), nullable=True))
    # RLS (RG-16) y solo inserción: un periodo cerrado no cambia
    op.execute("ALTER TABLE libro_cierre ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE libro_cierre FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY aislamiento_empresa ON libro_cierre USING (empresa_id = app_empresa_id()) WITH CHECK (empresa_id = app_empresa_id())")
    op.execute("CREATE TRIGGER libro_cierre_inmutable BEFORE UPDATE OR DELETE ON libro_cierre FOR EACH ROW EXECUTE FUNCTION impedir_modificacion()")
    # Libro por sede y fecha: el índice del kardex es por producto
    op.create_index('mov_sede_fecha', 'movimiento_inventario', ['empresa_id', 'sede_id', 'ocurrido_en'], unique=False)


def downgrade() -> None:
    op.drop_index('mov_sede_fecha', table_name='movimiento_inventario')
    op.execute("DROP TRIGGER IF EXISTS libro_cierre_inmutable ON libro_cierre")
    op.drop_column('conteo', 'motivo_diferencia')
    op.drop_table('libro_cierre')
