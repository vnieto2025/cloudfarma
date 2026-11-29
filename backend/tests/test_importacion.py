""" Importación de productos (F1-03 §8): relación de columnas, validación con errores claros y aplicación por lotes """
import base64
import io
from openpyxl import Workbook, load_workbook
from conftest import post, token_de
from Utils import codigos


def datos(r):
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


def xlsx(filas):
    libro = Workbook()
    hoja = libro.active
    for fila in filas:
        hoja.append(fila)
    salida = io.BytesIO()
    libro.save(salida)
    return base64.b64encode(salida.getvalue()).decode()


def ean(n: int) -> str:
    cuerpo = f"7709{n:08d}"
    return cuerpo + str(codigos.digito_control(cuerpo))


def test_plantilla_descargable(client):
    admin = token_de(client, "admin@lasalud.demo")
    r = post(client, "/importacion/plantilla", token=admin)
    assert r.status_code == 200 and "plantilla-productos.xlsx" in r.headers["content-disposition"]
    hoja = load_workbook(io.BytesIO(r.content)).active
    assert hoja["B1"].value == "Nombre"


def test_mil_filas_con_tres_malas_importa_novecientas_noventa_y_siete(client):
    admin = token_de(client, "admin@lasalud.demo")
    # Columnas en otro orden y con otros nombres
    filas = [["PVP", "Descripción", "EAN", "Molécula", "Forma", "Grupo", "Laboratorio", "Invima"]]
    for n in range(1000):
        filas.append([f"{1000 + n}", f"Producto importado {n:04d}", ean(n), f"Sustancia{n} 10 mg", "tableta", "Populares",
                      "Lab. Importado", f"INVIMA {n}"])
    filas[11][2] = "7709000000001"          # dígito de control equivocado
    filas[21][2] = filas[22][2]             # repetido en el archivo (la segunda aparición es la mala)
    filas[31][0] = "doce mil"               # precio que no es número
    cargado = datos(post(client, "/importacion/cargar", {"archivo": xlsx(filas), "nombre_archivo": "inventario.xlsx"}, token=admin))
    assert cargado["filas_total"] == 1000
    mapeo = cargado["mapeo"]
    assert mapeo == {"0": "precio", "1": "nombre", "2": "codigo", "3": "principios", "4": "forma", "5": "categoria",
                     "6": "laboratorio", "7": "registro_invima"}

    validado = datos(post(client, "/importacion/validar", {"importacion_id": cargado["id"], "mapeo": mapeo}, token=admin))
    assert (validado["correctas"], validado["con_error"]) == (997, 3)
    assert len(validado["vista_previa"]) == 50
    assert validado["se_crearan"] == ["Lab. Importado"]
    errores = client.get(f"/media/{validado['errores_url']}").content.decode("utf-8-sig")
    assert "dígito de control" in errores and "repetido en el archivo" in errores and "no es un número" in errores

    # Todo o nada no aplica con errores
    r = post(client, "/importacion/aplicar", {"importacion_id": cargado["id"], "todo_o_nada": True}, token=admin)
    assert r.status_code == 400
    aplicado = datos(post(client, "/importacion/aplicar", {"importacion_id": cargado["id"]}, token=admin))
    assert aplicado["aplicadas"] == 997
    assert datos(post(client, "/producto/list", {"q": "Producto importado"}, token=admin))["total"] == 997
    ficha = datos(post(client, "/producto/resolver_codigo", {"codigo": ean(500)}, token=admin))
    assert ficha["producto"] == "Producto importado 0500" and ficha["presentacion"]["precio"] == 1500
    # Una segunda vez no se aplica
    assert post(client, "/importacion/aplicar", {"importacion_id": cargado["id"]}, token=admin).status_code == 400


def test_csv_con_punto_y_coma_categoria_nueva_y_medicamento_sin_invima(client):
    admin = token_de(client, "admin@lasalud.demo")
    contenido = ("Nombre;Principio activo;Forma farmacéutica;Categoría;Precio de venta\n"
                 "Clotrimazol crema 1 %;Clotrimazol 1 %;crema;Dermatológicos;12.500\n"
                 "Ranitidina 150 mg;Ranitidina 150 mg;tableta;Éticos;$8.000\n"
                 "Sin forma;Ibuprofeno 400 mg;;Populares;100\n")
    cargado = datos(post(client, "/importacion/cargar", {"archivo": base64.b64encode(contenido.encode("cp1252")).decode(),
                                                          "nombre_archivo": "productos.csv"}, token=admin))
    validado = datos(post(client, "/importacion/validar", {"importacion_id": cargado["id"], "mapeo": cargado["mapeo"]}, token=admin))
    assert validado["con_error"] == 1 and validado["se_crearan"] == ["Dermatológicos"]
    advertencias = {v["datos"]["nombre"]: v["advertencias"] for v in validado["vista_previa"]}
    assert any("INVIMA" in a for a in advertencias["Ranitidina 150 mg"])
    datos(post(client, "/importacion/aplicar", {"importacion_id": cargado["id"]}, token=admin))
    lista = datos(post(client, "/producto/list", {"q": "Ranitidina", "filtro": "sin_invima"}, token=admin))
    assert lista["total"] == 1 and lista["productos"][0]["precio"] == 8000


def test_sin_permiso_no_importa(client):
    cajero = token_de(client, "cajero@lasalud.demo")
    assert post(client, "/importacion/list", token=cajero).status_code == 403
