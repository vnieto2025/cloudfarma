from Utils.validator import Validator
from Rules import auth, registro, plataforma, catalogo, inventario, caja, cliente, formula, devolucion, facturacion, compras, credito, cartera, gasto, promocion, tablero, controlado, temperatura, sismed, reportes, soporte, puesta_en_marcha

# Cada módulo declara sus reglas en Rules/<modulo>.py como RULES = {path: función}
MODULES = [auth, registro, plataforma, catalogo, inventario, caja, cliente, formula, devolucion, facturacion, compras, credito, cartera, gasto, promocion, tablero, controlado, temperatura, sismed, reportes, soporte, puesta_en_marcha]

PATHS = {}
for module in MODULES:
    PATHS.update(module.RULES)


class Rules:
    """ Valida los datos de entrada de la API según la ruta; si hay un error, lanza una excepción """

    val = Validator()

    def __init__(self, path: str, params: dict):
        func = PATHS.get(path, None)
        if func:
            self.val.validacion_datos_entrada(func(params))
