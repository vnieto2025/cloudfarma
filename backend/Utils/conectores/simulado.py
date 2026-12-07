"""
Proveedor simulado (F2-00 §5.2, orden 1): genera CUFE/CUDE de prueba y se comporta según la credencial "comportamiento":
- validado: valida todo;
- rechazado: rechaza (como si la DIAN encontrara un dato malo);
- demora: la primera vez responde que sigue procesando (error temporal) y al consultar de nuevo valida;
- caido: no responde (contingencia).
Es idempotente por el id del documento: reenviar no crea otro documento "en el proveedor".
"""
import hashlib
import threading
from Utils.conectores.base import ResultadoEmision, ConexionCaida

_REGISTRO = {}          # id del documento -> ResultadoEmision ya emitido
_EN_PROCESO = set()     # documentos que respondieron "demora"
_BLOQUEO = threading.Lock()
CREADOS = {"total": 0}  # documentos distintos creados en el "proveedor" (para las pruebas de idempotencia)


class ConectorSimulado:
    codigo = "simulado"

    def __init__(self, credenciales: dict):
        self.credenciales = credenciales
        self.comportamiento = credenciales.get("comportamiento") or "validado"

    def probar_credenciales(self) -> bool:
        clave = str(self.credenciales.get("clave_api") or "")
        if self.comportamiento == "caido":
            raise ConexionCaida("El proveedor no responde.")
        return len(clave) >= 6 and clave != "incorrecta"

    def emitir(self, doc: dict) -> ResultadoEmision:
        return self._emitir(doc)

    def emitir_nota(self, nota: dict) -> ResultadoEmision:
        if not nota.get("referencia", {}).get("cufe_cude"):
            return ResultadoEmision("rechazado", mensaje="Nota sin documento de referencia validado.", codigo_error="referencia")
        return self._emitir(nota)

    def consultar_estado(self, referencia_proveedor: str) -> ResultadoEmision:
        with _BLOQUEO:
            for resultado in _REGISTRO.values():
                if resultado.referencia_proveedor == referencia_proveedor:
                    return resultado
        return ResultadoEmision("error_temporal", mensaje="Documento en proceso.")

    def _emitir(self, doc: dict) -> ResultadoEmision:
        if self.comportamiento == "caido":
            raise ConexionCaida("El proveedor no responde.")
        clave = str(doc["id"])
        with _BLOQUEO:
            if clave in _REGISTRO:
                return _REGISTRO[clave]
            if self.comportamiento == "rechazado":
                return ResultadoEmision("rechazado", mensaje="Regla FAJ43b: el NIT del adquirente no es válido.", codigo_error="nit_adquirente")
            if self.comportamiento == "demora" and clave not in _EN_PROCESO:
                _EN_PROCESO.add(clave)
                return ResultadoEmision("error_temporal", mensaje="El documento sigue en proceso en la DIAN.", codigo_error="en_proceso")
            cufe = hashlib.sha384(f"{doc['emisor']['nit']}|{doc['tipo']}|{doc.get('prefijo')}|{doc.get('numero')}|{clave}".encode()).hexdigest()
            resultado = ResultadoEmision("validado", cufe_cude=cufe, qr_dian=f"https://catalogo-vpfe-hab.dian.gov.co/document/searchqr?documentkey={cufe}",
                                         mensaje="Documento validado (simulado).", referencia_proveedor=f"SIM-{clave[:8]}")
            _REGISTRO[clave] = resultado
            CREADOS["total"] += 1
            return resultado
