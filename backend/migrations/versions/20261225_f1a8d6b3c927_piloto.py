"""puesta en marcha del piloto: saldos iniciales de cartera, migración asistida y duración de la venta

Revision ID: f1a8d6b3c927
Revises: e7b3c9d5a214
Create Date: 2026-12-25 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'f1a8d6b3c927'
down_revision: Union[str, Sequence[str], None] = 'e7b3c9d5a214'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Lo que un cliente ya debía en el sistema anterior: un crédito sin venta, con el número de su documento viejo (F4-01 tarea 8.1)
    op.alter_column('credito', 'venta_id', nullable=True)
    op.add_column('credito', sa.Column('documento_anterior', sa.Text()))
    op.add_column('credito', sa.Column('fecha_anterior', sa.Date()))
    op.create_check_constraint('ck_credito_origen', 'credito', "(venta_id IS NULL) = (documento_anterior IS NOT NULL)")
    op.create_unique_constraint('uq_credito_documento_anterior', 'credito', ['empresa_id', 'cliente_id', 'documento_anterior'])
    # Lo que ya se le debía a un proveedor: una cuenta por pagar sin compra
    op.alter_column('cuenta_por_pagar', 'compra_id', nullable=True)
    op.add_column('cuenta_por_pagar', sa.Column('factura_anterior', sa.Text()))
    op.create_check_constraint('ck_cuenta_por_pagar_origen', 'cuenta_por_pagar', "(compra_id IS NULL) = (factura_anterior IS NOT NULL)")
    op.create_unique_constraint('uq_cuenta_por_pagar_anterior', 'cuenta_por_pagar', ['empresa_id', 'proveedor_id', 'factura_anterior'])

    op.drop_constraint('ck_importacion_tipo', 'importacion', type_='check')
    op.create_check_constraint('ck_importacion_tipo', 'importacion', "tipo IN ('productos','inventario_inicial','precios','migracion')")

    # Segundos desde el primer producto hasta cobrar (tarea 8.4: velocidad de la caja)
    op.add_column('venta', sa.Column('segundos_atencion', sa.Integer()))


def downgrade() -> None:
    # Con saldos iniciales o migraciones ya cargados no se puede volver atrás: esas filas no caben en el esquema anterior
    op.drop_column('venta', 'segundos_atencion')
    op.drop_constraint('ck_importacion_tipo', 'importacion', type_='check')
    op.create_check_constraint('ck_importacion_tipo', 'importacion', "tipo IN ('productos','inventario_inicial','precios')")
    op.alter_column('cuenta_por_pagar', 'compra_id', nullable=False)
    op.drop_constraint('uq_cuenta_por_pagar_anterior', 'cuenta_por_pagar', type_='unique')
    op.drop_constraint('ck_cuenta_por_pagar_origen', 'cuenta_por_pagar', type_='check')
    op.drop_column('cuenta_por_pagar', 'factura_anterior')
    op.alter_column('credito', 'venta_id', nullable=False)
    op.drop_constraint('uq_credito_documento_anterior', 'credito', type_='unique')
    op.drop_constraint('ck_credito_origen', 'credito', type_='check')
    op.drop_column('credito', 'fecha_anterior')
    op.drop_column('credito', 'documento_anterior')
