# Importa todos los modelos para que BASE.metadata conozca todas las tablas
from Models.empresa_model import EmpresaModel  # noqa: F401
from Models.sede_model import SedeModel  # noqa: F401
from Models.caja_model import CajaModel  # noqa: F401
from Models.terminal_model import TerminalModel  # noqa: F401
from Models.usuario_model import UsuarioModel  # noqa: F401
from Models.usuario_webauthn_model import UsuarioWebauthnModel  # noqa: F401
from Models.usuario_sede_model import UsuarioSedeModel  # noqa: F401
from Models.permiso_model import PermisoModel  # noqa: F401
from Models.rol_model import RolModel  # noqa: F401
from Models.rol_permiso_model import RolPermisoModel  # noqa: F401
from Models.usuario_rol_model import UsuarioRolModel  # noqa: F401
from Models.sesion_model import SesionModel  # noqa: F401
from Models.autorizacion_supervisor_model import AutorizacionSupervisorModel  # noqa: F401
from Models.auditoria_model import AuditoriaModel  # noqa: F401
from Models.parametro_model import ParametroModel  # noqa: F401
from Models.idempotencia_model import IdempotenciaModel  # noqa: F401
from Models.enlace_acceso_model import EnlaceAccesoModel  # noqa: F401
from Models.registro_pendiente_model import RegistroPendienteModel  # noqa: F401
from Models.producto_maestro_model import ProductoMaestroModel  # noqa: F401
from Models.categoria_model import CategoriaModel  # noqa: F401
from Models.laboratorio_model import LaboratorioModel  # noqa: F401
from Models.impuesto_model import ImpuestoModel  # noqa: F401
from Models.principio_activo_model import PrincipioActivoModel  # noqa: F401
from Models.producto_model import ProductoModel  # noqa: F401
from Models.producto_principio_model import ProductoPrincipioModel  # noqa: F401
from Models.presentacion_model import PresentacionModel  # noqa: F401
from Models.codigo_barras_model import CodigoBarrasModel  # noqa: F401
from Models.lista_precios_model import ListaPreciosModel  # noqa: F401
from Models.precio_lista_model import PrecioListaModel  # noqa: F401
from Models.historial_precio_model import HistorialPrecioModel  # noqa: F401
from Models.equivalencia_manual_model import EquivalenciaManualModel  # noqa: F401
from Models.foto_producto_model import FotoProductoModel  # noqa: F401
from Models.documento_producto_model import DocumentoProductoModel  # noqa: F401
from Models.importacion_model import ImportacionModel  # noqa: F401
from Models.secuencia_model import SecuenciaModel  # noqa: F401
from Models.ubicacion_model import UbicacionModel  # noqa: F401
from Models.lote_model import LoteModel  # noqa: F401
from Models.existencia_model import ExistenciaModel  # noqa: F401
from Models.movimiento_inventario_model import MovimientoInventarioModel  # noqa: F401
from Models.costo_promedio_model import CostoPromedioModel  # noqa: F401
from Models.ajuste_model import AjusteModel  # noqa: F401
from Models.traslado_model import TrasladoModel  # noqa: F401
from Models.conteo_model import ConteoModel  # noqa: F401
from Models.conteo_linea_model import ConteoLineaModel  # noqa: F401
from Models.metodo_pago_model import MetodoPagoModel  # noqa: F401
from Models.turno_model import TurnoModel  # noqa: F401
from Models.movimiento_caja_model import MovimientoCajaModel  # noqa: F401
from Models.arqueo_model import ArqueoModel  # noqa: F401
from Models.venta_model import VentaModel  # noqa: F401
from Models.venta_linea_model import VentaLineaModel  # noqa: F401
from Models.venta_linea_lote_model import VentaLineaLoteModel  # noqa: F401
from Models.pago_model import PagoModel  # noqa: F401
from Models.config_facturacion_model import ConfigFacturacionModel  # noqa: F401
from Models.historial_modo_facturacion_model import HistorialModoFacturacionModel  # noqa: F401
from Models.declaracion_regimen_model import DeclaracionRegimenModel  # noqa: F401
from Models.numeracion_model import NumeracionModel  # noqa: F401
from Models.documento_venta_model import DocumentoVentaModel  # noqa: F401
from Models.envio_documento_model import EnvioDocumentoModel  # noqa: F401
from Models.cliente_model import ClienteModel  # noqa: F401
from Models.autorizacion_datos_model import AutorizacionDatosModel  # noqa: F401
from Models.venta_perdida_model import VentaPerdidaModel  # noqa: F401
from Models.medico_model import MedicoModel  # noqa: F401
from Models.formula_model import FormulaModel  # noqa: F401
from Models.formula_linea_model import FormulaLineaModel  # noqa: F401
from Models.devolucion_model import DevolucionModel  # noqa: F401
from Models.devolucion_linea_model import DevolucionLineaModel  # noqa: F401
from Models.reserva_numeracion_model import ReservaNumeracionModel  # noqa: F401
from Models.proveedor_model import ProveedorModel  # noqa: F401
from Models.compra_borrador_model import CompraBorradorModel  # noqa: F401
from Models.compra_model import CompraModel  # noqa: F401
from Models.compra_linea_model import CompraLineaModel  # noqa: F401
from Models.devolucion_proveedor_model import DevolucionProveedorModel, DevolucionProveedorLineaModel  # noqa: F401
from Models.producto_proveedor_model import ProductoProveedorModel  # noqa: F401
from Models.credito_model import CreditoModel, CuotaModel, AbonoModel, AbonoAnulacionModel, SaldoFavorModel  # noqa: F401
from Models.cartera_model import CuentaBancariaModel, MovimientoBancarioModel, CuentaPorPagarModel, PagoProveedorModel, PagoProveedorAnulacionModel  # noqa: F401
from Models.gasto_model import CategoriaGastoModel, CajaMenorModel, GastoModel, GastoAnulacionModel, MovimientoCajaMenorModel, CierreAnulacionModel  # noqa: F401
from Models.promocion_model import PromocionModel  # noqa: F401
from Models.alerta_model import AlertaModel  # noqa: F401
from Models.libro_cierre_model import LibroCierreModel  # noqa: F401
from Models.area_condicion_model import AreaCondicionModel  # noqa: F401
from Models.toma_condicion_model import TomaCondicionModel, TomaAnulacionModel  # noqa: F401
from Models.sismed_model import SismedExclusionModel, SismedArchivoModel  # noqa: F401
from Models.reporte_favorito_model import ReporteFavoritoModel  # noqa: F401
from Models.reto_webauthn_model import RetoWebauthnModel  # noqa: F401
from Models.soporte_model import SoporteUsuarioModel, SoporteSesionModel, SoporteAuditoriaModel, EventoErrorModel  # noqa: F401
