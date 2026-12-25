"""temperatura y humedad

Revision ID: b81d3c5a2e47
Revises: a4c7e21f9b30
Create Date: 2026-12-24 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'b81d3c5a2e47'
down_revision: Union[str, Sequence[str], None] = 'a4c7e21f9b30'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('area_condicion',
    sa.Column('sede_id', sa.Uuid(), nullable=False),
    sa.Column('nombre', sa.Text(), nullable=False),
    sa.Column('tipo', sa.Text(), nullable=False),
    sa.Column('temperatura_min', sa.Integer(), nullable=False),
    sa.Column('temperatura_max', sa.Integer(), nullable=False),
    sa.Column('humedad_min', sa.Integer(), nullable=True),
    sa.Column('humedad_max', sa.Integer(), nullable=True),
    sa.Column('horarios', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('orden', sa.Integer(), server_default='0', nullable=False),
    sa.Column('activo', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('empresa_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("tipo IN ('ambiente','nevera','otra')", name='ck_area_condicion_tipo'),
    sa.CheckConstraint('temperatura_max > temperatura_min', name='ck_area_condicion_temperatura'),
    sa.CheckConstraint('humedad_min IS NULL OR (humedad_max > humedad_min AND humedad_min >= 0 AND humedad_max <= 100)', name='ck_area_condicion_humedad'),
    sa.ForeignKeyConstraint(['empresa_id'], ['empresa.id'], ),
    sa.ForeignKeyConstraint(['sede_id'], ['sede.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('toma_condicion',
    sa.Column('sede_id', sa.Uuid(), nullable=False),
    sa.Column('area_id', sa.Uuid(), nullable=False),
    sa.Column('fecha', sa.Date(), nullable=False),
    sa.Column('momento', sa.Text(), nullable=False),
    sa.Column('temperatura', sa.Integer(), nullable=False),
    sa.Column('humedad', sa.Integer(), nullable=True),
    sa.Column('rango', sa.Text(), nullable=False),
    sa.Column('fuera_de_rango', sa.Boolean(), nullable=False),
    sa.Column('novedad_causa', sa.Text(), nullable=True),
    sa.Column('novedad_accion', sa.Text(), nullable=True),
    sa.Column('origen', sa.Text(), server_default='manual', nullable=False),
    sa.Column('usuario_id', sa.Uuid(), nullable=False),
    sa.Column('empresa_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("origen IN ('manual')", name='ck_toma_condicion_origen'),
    sa.CheckConstraint('humedad IS NULL OR humedad BETWEEN 0 AND 100', name='ck_toma_condicion_humedad'),
    sa.CheckConstraint('NOT fuera_de_rango OR (novedad_causa IS NOT NULL AND novedad_accion IS NOT NULL)', name='ck_toma_condicion_novedad'),
    sa.ForeignKeyConstraint(['area_id'], ['area_condicion.id'], ),
    sa.ForeignKeyConstraint(['empresa_id'], ['empresa.id'], ),
    sa.ForeignKeyConstraint(['sede_id'], ['sede.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('toma_area_fecha', 'toma_condicion', ['empresa_id', 'area_id', 'fecha'], unique=False)
    op.create_table('toma_anulacion',
    sa.Column('toma_id', sa.Uuid(), nullable=False),
    sa.Column('motivo', sa.Text(), nullable=False),
    sa.Column('usuario_id', sa.Uuid(), nullable=False),
    sa.Column('empresa_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['empresa_id'], ['empresa.id'], ),
    sa.ForeignKeyConstraint(['toma_id'], ['toma_condicion.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('toma_id')
    )
    for tabla in ["area_condicion", "toma_condicion", "toma_anulacion"]:
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY aislamiento_empresa ON {tabla} USING (empresa_id = app_empresa_id()) WITH CHECK (empresa_id = app_empresa_id())")
    # El área es maestra (se inactiva); las tomas y sus anulaciones son de solo inserción
    op.execute("CREATE TRIGGER area_condicion_sin_borrado BEFORE DELETE ON area_condicion FOR EACH ROW EXECUTE FUNCTION impedir_borrado()")
    for tabla in ["toma_condicion", "toma_anulacion"]:
        op.execute(f"CREATE TRIGGER {tabla}_inmutable BEFORE UPDATE OR DELETE ON {tabla} FOR EACH ROW EXECUTE FUNCTION impedir_modificacion()")


def downgrade() -> None:
    for tabla in ["toma_anulacion", "toma_condicion"]:
        op.execute(f"DROP TRIGGER IF EXISTS {tabla}_inmutable ON {tabla}")
    op.execute("DROP TRIGGER IF EXISTS area_condicion_sin_borrado ON area_condicion")
    op.drop_table('toma_anulacion')
    op.drop_index('toma_area_fecha', table_name='toma_condicion')
    op.drop_table('toma_condicion')
    op.drop_table('area_condicion')
