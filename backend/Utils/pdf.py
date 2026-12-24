"""
PDF mínimo para listados (F3-01 tarea 7.8: el pedido sugerido en PDF para mandarle al proveedor). Sin dependencias: una o
varias páginas carta horizontales con título, subtítulo y una tabla. Helvetica con codificación WinAnsi (tildes y ñ).
"""
from datetime import datetime

ANCHO, ALTO = 792, 612  # carta horizontal, en puntos
MARGEN = 36
FILA = 16
# Ancho promedio de un carácter de Helvetica en proporción al tamaño (suficiente para recortar celdas)
PROPORCION = 0.52


def _texto(valor) -> str:
    t = "" if valor is None else str(valor)
    t = t.encode("cp1252", "replace").decode("cp1252")
    return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _recortar(valor, ancho: float, tamano: float) -> str:
    t = "" if valor is None else str(valor)
    maximo = max(int(ancho / (tamano * PROPORCION)), 1)
    return t if len(t) <= maximo else t[:max(maximo - 1, 1)] + "…"


def _ancho(t: str, tamano: float) -> float:
    return len(t) * tamano * PROPORCION


def generar_pdf(titulo: str, subtitulo: str, columnas: list, filas: list, anchos: list = None, numericas: set = None,
                vacio: str = "Nada para pedir.", notas: list = None) -> bytes:
    """ columnas: títulos; anchos: proporciones (por defecto iguales); numericas: índices que se alinean a la derecha;
        notas: líneas al final de la tabla en la última página (por ejemplo, la firma del libro de controlados) """
    numericas = numericas or set()
    notas = notas or []
    util = ANCHO - 2 * MARGEN
    proporciones = anchos or [1] * len(columnas)
    total = sum(proporciones)
    anchos_pt = [util * p / total for p in proporciones]
    por_pagina = int((ALTO - 2 * MARGEN - 70) / FILA) - (len(notas) + 1 if notas else 0)
    paginas = [filas[i:i + por_pagina] for i in range(0, len(filas), por_pagina)] or [[]]
    contenidos = []
    for n, pagina in enumerate(paginas, start=1):
        c = []
        y = ALTO - MARGEN - 14
        c.append(f"BT /F2 15 Tf {MARGEN} {y} Td ({_texto(titulo)}) Tj ET")
        y -= 18
        c.append(f"BT /F1 9 Tf 0.35 0.35 0.35 rg {MARGEN} {y} Td ({_texto(subtitulo)}) Tj ET")
        pie = f"Página {n} de {len(paginas)} · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        c.append(f"BT /F1 8 Tf 0.45 0.45 0.45 rg {ANCHO - MARGEN - _ancho(pie, 8)} {MARGEN - 14} Td ({_texto(pie)}) Tj ET")
        y -= 26
        # Encabezado de la tabla
        c.append(f"0.93 0.95 0.94 rg {MARGEN} {y - 5} {util} {FILA} re f")
        x = MARGEN
        for i, titulo_col in enumerate(columnas):
            t = _recortar(titulo_col, anchos_pt[i] - 8, 8.5)
            dx = x + anchos_pt[i] - 4 - _ancho(t, 8.5) if i in numericas else x + 4
            c.append(f"BT /F2 8.5 Tf 0.1 0.1 0.1 rg {dx:.1f} {y} Td ({_texto(t)}) Tj ET")
            x += anchos_pt[i]
        for fila in pagina:
            y -= FILA
            c.append(f"0.85 0.87 0.86 RG 0.5 w {MARGEN} {y - 5} m {MARGEN + util} {y - 5} l S")
            x = MARGEN
            for i, valor in enumerate(fila):
                t = _recortar(valor, anchos_pt[i] - 8, 9)
                dx = x + anchos_pt[i] - 4 - _ancho(t, 9) if i in numericas else x + 4
                c.append(f"BT /F1 9 Tf 0.1 0.1 0.1 rg {dx:.1f} {y} Td ({_texto(t)}) Tj ET")
                x += anchos_pt[i]
        if not filas:
            c.append(f"BT /F1 10 Tf {MARGEN} {y - FILA} Td ({_texto(vacio)}) Tj ET")
            y -= FILA
        if n == len(paginas):
            y -= FILA
            for nota in notas:
                y -= FILA
                c.append(f"BT /F1 9 Tf 0.1 0.1 0.1 rg {MARGEN} {y} Td ({_texto(nota)}) Tj ET")
        contenidos.append("\n".join(c).encode("cp1252", "replace"))

    objetos = []  # (número, bytes)
    n_paginas = len(contenidos)
    # 1 catálogo, 2 páginas, 3 y 4 fuentes, luego (página, contenido) por cada página
    kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(n_paginas))
    objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objetos.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_paginas} >>".encode())
    objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    for i, contenido in enumerate(contenidos):
        objetos.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {ANCHO} {ALTO}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                       f"/Contents {6 + 2 * i} 0 R >>".encode())
        objetos.append(f"<< /Length {len(contenido)} >>\nstream\n".encode() + contenido + b"\nendstream")
    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    posiciones = []
    for numero, cuerpo in enumerate(objetos, start=1):
        posiciones.append(len(salida))
        salida += f"{numero} 0 obj\n".encode() + cuerpo + b"\nendobj\n"
    inicio_xref = len(salida)
    salida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    for p in posiciones:
        salida += f"{p:010d} 00000 n \n".encode()
    salida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio_xref}\n%%EOF\n".encode()
    return bytes(salida)
