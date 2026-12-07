from dataclasses import dataclass


@dataclass(frozen=True)
class ResultadoEmision:
    """ Respuesta del proveedor traducida a lo que entiende CloudFarma (F2-00 §5.1) """
    estado: str                         # "validado" | "rechazado" | "error_temporal"
    cufe_cude: str = None
    qr_dian: str = None
    xml_url: str = None
    mensaje: str = None                 # mensaje del proveedor o la DIAN
    codigo_error: str = None            # para traducirlo a lenguaje claro
    referencia_proveedor: str = None


class ConexionCaida(Exception):
    """ El proveedor o la DIAN no responden: el documento entra en contingencia (F2-00 §6.2) """
