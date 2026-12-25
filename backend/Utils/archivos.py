import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from fastapi.responses import Response
from Utils.tools import CustomException

TIPOS = {
    "csv": "text/csv; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}
# Una hoja de cálculo ejecuta como fórmula el texto que empieza así: un cliente llamado "=HYPERLINK(...)" no debe poder hacerlo
INICIOS_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")
ANCHO_MAXIMO = 45


MILES = re.compile(r"\d{1,3}([.,])\d{3}(\1\d{3})*")


def leer_pesos(valor):
    """ Dinero escrito como «$ 1.850.000», «1850000», «8.900,50» o «8900.50». None si no es un número. Un solo separador seguido de
        grupos de tres cifras es de miles; si hay de los dos, el último es el decimal """
    limpio = re.sub(r"[$\s]", "", str(valor if valor is not None else ""))
    signo, limpio = (-1, limpio[1:]) if limpio.startswith("-") else (1, limpio)
    if MILES.fullmatch(limpio):
        limpio = re.sub(r"[.,]", "", limpio)
    elif "." in limpio and "," in limpio:
        decimal = max(limpio.rfind("."), limpio.rfind(","))
        limpio = re.sub(r"[.,]", "", limpio[:decimal]) + "." + limpio[decimal + 1:]
    else:
        limpio = limpio.replace(",", ".")
    return signo * Decimal(limpio) if re.fullmatch(r"\d+(\.\d+)?", limpio) else None


def pesos_enteros(valor):
    numero = leer_pesos(valor)
    return None if numero is None else int(numero.to_integral_value(ROUND_HALF_UP))


def texto_csv(valor):
    """ Valor como lo espera un Excel en español con separador ";": coma decimal y texto que no se ejecuta """
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, (int, Decimal, float)):
        return str(valor).replace(".", ",")
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d %H:%M")
    if isinstance(valor, date):
        return valor.isoformat()
    texto = str(valor)
    return f"'{texto}" if texto.startswith(INICIOS_DE_FORMULA) else texto


def generar_csv(titulos: list, filas: list):
    salida = io.StringIO(newline="")
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(titulos)
    for fila in filas:
        escritor.writerow([texto_csv(valor) for valor in fila])
    # La marca BOM hace que Excel reconozca las tildes
    return ("﻿" + salida.getvalue()).encode("utf-8")


def celda_excel(hoja, valor):
    if isinstance(valor, bool):
        valor = "Sí" if valor else "No"
    elif isinstance(valor, Decimal):
        valor = float(valor)
    celda = WriteOnlyCell(hoja)
    if isinstance(valor, str):
        # Tipo texto explícito: lo que empiece por "=" se guarda como texto, nunca como fórmula
        celda._value, celda.data_type = ILLEGAL_CHARACTERS_RE.sub("", valor), "s"
        return celda
    celda.value = valor
    if isinstance(valor, datetime):
        celda.number_format = "yyyy-mm-dd hh:mm"
    elif isinstance(valor, date):
        celda.number_format = "yyyy-mm-dd"
    return celda


def generar_xlsx(titulo_hoja: str, titulos: list, filas: list):
    return generar_libro([(titulo_hoja, titulos, filas)])


def generar_libro(hojas: list):
    """ Un Excel con varias hojas: [(nombre, títulos, filas)] """
    libro = Workbook(write_only=True)
    for titulo_hoja, titulos, filas in hojas:
        _escribir_hoja(libro, titulo_hoja, titulos, filas)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _escribir_hoja(libro, titulo_hoja: str, titulos: list, filas: list):
    hoja = libro.create_sheet(titulo_hoja[:31])
    hoja.freeze_panes = "A2"
    anchos = [len(titulo) for titulo in titulos]
    for fila in filas[:200]:
        for posicion, valor in enumerate(fila):
            anchos[posicion] = max(anchos[posicion], len(texto_csv(valor)))
    for posicion, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(posicion)].width = min(ancho + 2, ANCHO_MAXIMO)
    encabezado = []
    for titulo in titulos:
        celda = celda_excel(hoja, titulo)
        celda.font = Font(bold=True)
        encabezado.append(celda)
    hoja.append(encabezado)
    for fila in filas:
        hoja.append([celda_excel(hoja, valor) for valor in fila])


def leer_libro(contenido: bytes, max_filas: int) -> list:
    """ Todas las hojas de un Excel: [(nombre, títulos, filas no vacías con el número que ve la persona)]. Las vacías no salen """
    try:
        libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        crudas = [(h.title, list(enumerate(_hasta_el_limite(h.iter_rows(values_only=True), max_filas), start=1))) for h in libro.worksheets]
    except CustomException:
        raise
    except Exception:
        raise CustomException("No se pudo leer el archivo de Excel. Guárdalo de nuevo como .xlsx o usa la plantilla.")
    return [(nombre, list(filas[0][1]), _con_datos(filas[1:])) for nombre, filas in crudas if filas]


def _con_datos(crudas) -> list:
    return [(numero, list(fila)) for numero, fila in crudas if any(str(v).strip() for v in fila if v is not None)]


def leer_tabla(contenido: bytes, formato: str, max_filas: int):
    """ Títulos y filas no vacías de un CSV o de la primera hoja de un Excel, con el número de fila que ve la persona """
    if formato == "xlsx":
        try:
            # read_only no carga el libro entero; data_only trae el valor calculado, nunca la fórmula
            libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
            crudas = list(enumerate(_hasta_el_limite(libro.worksheets[0].iter_rows(values_only=True), max_filas), start=1))
        except CustomException:
            raise
        except Exception:
            raise CustomException("No se pudo leer el archivo de Excel. Guárdalo de nuevo como .xlsx o usa la plantilla.")
    else:
        crudas = list(enumerate(_hasta_el_limite(_filas_csv(contenido), max_filas), start=1))
    if not crudas:
        raise CustomException("El archivo está vacío.")
    return list(crudas[0][1]), _con_datos(crudas[1:])


def _hasta_el_limite(filas, max_filas):
    # Las filas vacías (Excel guarda muchas con formato) no cuentan, pero tampoco se leen sin fin
    con_datos = 0
    for posicion, fila in enumerate(filas):
        con_datos += any(str(v).strip() for v in fila if v is not None)
        # La primera con datos son los títulos
        if con_datos > max_filas + 1 or posicion > max_filas * 50:
            raise CustomException(f"El archivo tiene más de {max_filas} filas. Súbelo por partes.")
        yield fila


def _filas_csv(contenido: bytes):
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Excel en español guarda los CSV en Windows-1252
        texto = contenido.decode("cp1252", errors="replace")
    primera = texto.split("\n", 1)[0]
    separador = ";" if primera.count(";") >= primera.count(",") else ","
    return csv.reader(io.StringIO(texto, newline=""), delimiter=separador)


def respuesta_archivo(nombre: str, formato: str, contenido: bytes):
    return Response(content=contenido, media_type=TIPOS[formato],
                    headers={"Content-Disposition": f'attachment; filename="{nombre}.{formato}"'})
