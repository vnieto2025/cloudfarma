"""sismed y precio maximo regulado

Revision ID: c93e4b7d1f58
Revises: b81d3c5a2e47
Create Date: 2026-12-24 23:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'c93e4b7d1f58'
down_revision: Union[str, Sequence[str], None] = 'b81d3c5a2e47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('producto', sa.Column('cum', sa.Text(), nullable=True))
    op.add_column('producto', sa.Column('cum_presentacion_id', sa.Uuid(), nullable=True))
    op.add_column('presentacion', sa.Column('precio_maximo', sa.BigInteger(), nullable=True))
    op.create_check_constraint('ck_presentacion_precio_maximo', 'presentacion', 'precio_maximo IS NULL OR precio_maximo > 0')
    op.create_table('sismed_exclusion',
    sa.Column('documento_tipo', sa.Text(), nullable=False),
    sa.Column('documento_id', sa.Uuid(), nullable=False),
    sa.Column('accion', sa.Text(), nullable=False),
    sa.Column('motivo', sa.Text(), nullable=False),
    sa.Column('usuario_id', sa.Uuid(), nullable=False),
    sa.Column('empresa_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("documento_tipo IN ('venta','compra')", name='ck_sismed_exclusion_tipo'),
    sa.CheckConstraint("accion IN ('excluir','incluir')", name='ck_sismed_exclusion_accion'),
    sa.ForeignKeyConstraint(['empresa_id'], ['empresa.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('sismed_exclusion_documento', 'sismed_exclusion', ['empresa_id', 'documento_tipo', 'documento_id'], unique=False)
    op.create_table('sismed_archivo',
    sa.Column('desde', sa.Date(), nullable=False),
    sa.Column('hasta', sa.Date(), nullable=False),
    sa.Column('tipo', sa.Text(), nullable=False),
    sa.Column('nombre', sa.Text(), nullable=False),
    sa.Column('registros', sa.Integer(), nullable=False),
    sa.Column('huella', sa.Text(), nullable=False),
    sa.Column('contenido', sa.LargeBinary(), nullable=False),
    sa.Column('plantilla', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('observaciones', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Uuid(), nullable=False),
    sa.Column('empresa_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("tipo IN ('ventas','compras')", name='ck_sismed_archivo_tipo'),
    sa.ForeignKeyConstraint(['empresa_id'], ['empresa.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('sismed_archivo_periodo', 'sismed_archivo', ['empresa_id', 'desde', 'tipo'], unique=False)
    for tabla in ["sismed_exclusion", "sismed_archivo"]:
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY aislamiento_empresa ON {tabla} USING (empresa_id = app_empresa_id()) WITH CHECK (empresa_id = app_empresa_id())")
        op.execute(f"CREATE TRIGGER {tabla}_inmutable BEFORE UPDATE OR DELETE ON {tabla} FOR EACH ROW EXECUTE FUNCTION impedir_modificacion()")


def downgrade() -> None:
    for tabla in ["sismed_archivo", "sismed_exclusion"]:
        op.execute(f"DROP TRIGGER IF EXISTS {tabla}_inmutable ON {tabla}")
    op.drop_index('sismed_archivo_periodo', table_name='sismed_archivo')
    op.drop_table('sismed_archivo')
    op.drop_index('sismed_exclusion_documento', table_name='sismed_exclusion')
    op.drop_table('sismed_exclusion')
    op.drop_constraint('ck_presentacion_precio_maximo', 'presentacion')
    op.drop_column('presentacion', 'precio_maximo')
    op.drop_column('producto', 'cum_presentacion_id')
    op.drop_column('producto', 'cum')
