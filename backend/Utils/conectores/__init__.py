""" Conectores de facturación electrónica (F2-00 §5). La lógica de negocio solo ve ResultadoEmision y el documento normalizado """
from Utils.conectores.base import ResultadoEmision, ConexionCaida
from Utils.conectores.simulado import ConectorSimulado

CONECTORES = {"simulado": ConectorSimulado}
NOMBRES_CONECTOR = {"simulado": "Proveedor simulado (pruebas)"}


def crear(codigo: str, credenciales: dict):
    clase = CONECTORES.get(codigo)
    if not clase:
        raise ValueError(f"Conector desconocido: {codigo}")
    return clase(credenciales or {})


__all__ = ["ResultadoEmision", "ConexionCaida", "crear", "CONECTORES", "NOMBRES_CONECTOR"]
