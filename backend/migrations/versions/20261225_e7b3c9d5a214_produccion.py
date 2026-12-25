"""preparación para producción: llaves de acceso, consola de soporte y registro de errores

Revision ID: e7b3c9d5a214
Revises: d4a6f2c8e913
Create Date: 2026-12-25 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'e7b3c9d5a214'
down_revision: Union[str, Sequence[str], None] = 'd4a6f2c8e913'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def base():
    return [sa.Column('id', sa.Uuid(), primary_key=True),
            sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)]


def upgrade() -> None:
    # Llaves de acceso (F4-01 tarea 7.1): cada reto se usa una sola vez
    op.add_column('usuario_webauthn', sa.Column('ultimo_uso', sa.DateTime(timezone=True)))
    op.create_table('reto_webauthn', *base(),
        sa.Column('empresa_id', sa.Uuid(), sa.ForeignKey('empresa.id'), nullable=False),
        sa.Column('usuario_id', sa.Uuid(), sa.ForeignKey('usuario.id')),
        sa.Column('terminal_id', sa.Uuid(), sa.ForeignKey('terminal.id')),
        sa.Column('uso', sa.Text(), nullable=False),
        sa.Column('desafio', sa.LargeBinary(), nullable=False),
        sa.Column('vence_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('usado_en', sa.DateTime(timezone=True)),
        sa.CheckConstraint("uso IN ('registrar','ingresar','supervisor','terminal_registrar','terminal_verificar')", name='ck_reto_uso'))
    op.execute("ALTER TABLE reto_webauthn ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE reto_webauthn FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY aislamiento_empresa ON reto_webauthn USING (empresa_id = app_empresa_id()) WITH CHECK (empresa_id = app_empresa_id())")

    # Rescate del segundo factor (7.6): el administrador lo confirma con un enlace y su clave
    op.drop_constraint('ck_enlace_tipo', 'enlace_acceso', type_='check')
    op.create_check_constraint('ck_enlace_tipo', 'enlace_acceso', "tipo IN ('definir_clave','recuperar','rescate_2fa')")

    # Consola de soporte (7.6): personas de CloudFarma, fuera de las empresas. empresa_ref no lleva RLS: son tablas de la plataforma
    op.create_table('soporte_usuario', *base(),
        sa.Column('nombre', sa.Text(), nullable=False),
        sa.Column('correo', postgresql.CITEXT(), nullable=False, unique=True),
        sa.Column('hash_clave', sa.Text(), nullable=False),
        sa.Column('totp_secreto', sa.LargeBinary(), nullable=False),
        sa.Column('ultimo_paso', sa.Integer()),
        sa.Column('intentos_fallidos', sa.SmallInteger(), server_default='0', nullable=False),
        sa.Column('bloqueado_hasta', sa.DateTime(timezone=True)),
        sa.Column('activo', sa.Boolean(), server_default='true', nullable=False))
    op.create_table('soporte_sesion', *base(),
        sa.Column('soporte_usuario_id', sa.Uuid(), sa.ForeignKey('soporte_usuario.id'), nullable=False),
        sa.Column('ip', postgresql.INET()),
        sa.Column('vence_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('fin', sa.DateTime(timezone=True)))
    op.create_table('soporte_auditoria', *base(),
        sa.Column('soporte_usuario_id', sa.Uuid(), sa.ForeignKey('soporte_usuario.id')),
        sa.Column('empresa_ref', sa.Uuid()),
        sa.Column('accion', sa.Text(), nullable=False),
        sa.Column('detalle', postgresql.JSONB()),
        sa.Column('ip', postgresql.INET()))
    op.execute("CREATE TRIGGER soporte_auditoria_inmutable BEFORE UPDATE OR DELETE ON soporte_auditoria "
               "FOR EACH ROW EXECUTE FUNCTION impedir_modificacion()")

    # Registro de errores (7.8): los repetidos se cuentan por huella
    op.create_table('evento_error', *base(),
        sa.Column('huella', sa.Text(), nullable=False, unique=True),
        sa.Column('origen', sa.Text(), nullable=False),
        sa.Column('ruta', sa.Text()),
        sa.Column('tipo', sa.Text(), nullable=False),
        sa.Column('mensaje', sa.Text()),
        sa.Column('detalle', sa.Text()),
        sa.Column('empresa_ref', sa.Uuid()),
        sa.Column('veces', sa.Integer(), server_default='1', nullable=False),
        sa.Column('ultimo_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('resuelto_en', sa.DateTime(timezone=True)),
        sa.CheckConstraint("origen IN ('servidor','interfaz')", name='ck_evento_origen'))
    op.create_index('evento_error_reciente', 'evento_error', [sa.text('ultimo_en DESC')])

    # Lo mínimo que la consola y el monitoreo ven de todas las empresas (SECURITY DEFINER, como ADR-015)
    op.execute("""
CREATE OR REPLACE FUNCTION soporte_empresas()
RETURNS TABLE (id uuid, nit text, nombre_comercial text, plan text, estado text, prueba_hasta date, creado_en timestamptz,
               usuarios bigint, ultimo_ingreso timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT e.id, e.nit, e.nombre_comercial, e.plan, e.estado, e.prueba_hasta, e.creado_en,
         (SELECT count(*) FROM usuario u WHERE u.empresa_id = e.id AND u.activo),
         (SELECT max(s.creado_en) FROM sesion s WHERE s.empresa_id = e.id)
  FROM empresa e ORDER BY e.nombre_comercial
$$;
REVOKE ALL ON FUNCTION soporte_empresas() FROM PUBLIC;
CREATE OR REPLACE FUNCTION cola_facturacion_atrasada(p_minutos integer)
RETURNS TABLE (empresa_id uuid, nombre_comercial text, documentos bigint, desde timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT e.id, e.nombre_comercial, count(*), min(d.creado_en)
  FROM documento_venta d JOIN empresa e ON e.id = d.empresa_id JOIN config_facturacion c ON c.empresa_id = e.id
  WHERE d.estado IN ('pendiente','error_temporal','contingencia') AND c.modo <> 'basico'
    AND d.creado_en < now() - make_interval(mins => p_minutos)
  GROUP BY e.id, e.nombre_comercial ORDER BY min(d.creado_en)
$$;
REVOKE ALL ON FUNCTION cola_facturacion_atrasada(integer) FROM PUBLIC;
""")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS cola_facturacion_atrasada(integer)")
    op.execute("DROP FUNCTION IF EXISTS soporte_empresas()")
    for tabla in ('evento_error', 'soporte_auditoria', 'soporte_sesion', 'soporte_usuario'):
        op.drop_table(tabla)
    op.execute("DELETE FROM enlace_acceso WHERE tipo = 'rescate_2fa'")
    op.drop_constraint('ck_enlace_tipo', 'enlace_acceso', type_='check')
    op.create_check_constraint('ck_enlace_tipo', 'enlace_acceso', "tipo IN ('definir_clave','recuperar')")
    op.drop_table('reto_webauthn')
    op.drop_column('usuario_webauthn', 'ultimo_uso')
