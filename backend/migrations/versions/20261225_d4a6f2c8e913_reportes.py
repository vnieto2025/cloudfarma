"""reportes: favoritos por usuario

Revision ID: d4a6f2c8e913
Revises: c93e4b7d1f58
Create Date: 2026-12-25 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd4a6f2c8e913'
down_revision: Union[str, Sequence[str], None] = 'c93e4b7d1f58'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDICES = [
    ("venta_linea_venta", "venta_linea", ["venta_id"]),
    ("venta_linea_producto", "venta_linea", ["empresa_id", "producto_id"]),
    ("venta_linea_lote_linea", "venta_linea_lote", ["venta_linea_id"]),
    ("pago_venta", "pago", ["venta_id"]),
    ("arqueo_turno", "arqueo", ["turno_id"]),
    ("movimiento_caja_turno", "movimiento_caja", ["turno_id"]),
    ("turno_sede_cierre", "turno", ["sede_id", "cerrado_en"]),
    ("devolucion_sede_fecha", "devolucion", ["sede_id", "creado_en"]),
]


def upgrade() -> None:
    op.create_table('reporte_favorito',
    sa.Column('usuario_id', sa.Uuid(), nullable=False),
    sa.Column('clave', sa.Text(), nullable=False),
    sa.Column('empresa_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['empresa_id'], ['empresa.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('usuario_id', 'clave', name='uq_reporte_favorito')
    )
    op.execute("ALTER TABLE reporte_favorito ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE reporte_favorito FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY aislamiento_empresa ON reporte_favorito USING (empresa_id = app_empresa_id()) WITH CHECK (empresa_id = app_empresa_id())")
    # Los reportes recorren las líneas, pagos y arqueos de muchas ventas y turnos (F4-01 tarea 5.7)
    for nombre, tabla, columnas in INDICES:
        op.create_index(nombre, tabla, columnas, unique=False)


def downgrade() -> None:
    for nombre, tabla, _ in INDICES:
        op.drop_index(nombre, table_name=tabla)
    op.drop_table('reporte_favorito')
