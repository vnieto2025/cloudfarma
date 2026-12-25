from Rules.campo import campo
from Models.metodo_pago_model import TIPOS_METODO


def uuid(nombre, valor, obligatorio=True):
    return campo("uuid", nombre, valor, obligatorio)


def dinero(nombre, valor, obligatorio=True):
    return campo("int", nombre, valor, obligatorio)


def val_lineas(params):
    reglas = [campo("list", "líneas", params["lineas"]), uuid("lista de precios", params.get("lista_precios_id"), False)]
    for i, l in enumerate(params.get("lineas") or [], start=1):
        if not isinstance(l, dict):
            reglas.append(campo("list", f"línea {i}", "x"))
            continue
        reglas += [uuid(f"presentación de la línea {i}", l.get("presentacion_id")), campo("int", f"cantidad de la línea {i}", l.get("cantidad")),
                   uuid(f"lote de la línea {i}", l.get("lote_id"), False), uuid(f"ubicación de la línea {i}", l.get("ubicacion_id"), False),
                   dinero(f"precio de la línea {i}", l.get("precio_manual"), False),
                   dinero(f"precio sin conexión de la línea {i}", l.get("precio_offline"), False)]
        po = l.get("promocion_offline")
        if po is not None:
            # Promoción con la que cobró la caja sin conexión (ADR-032)
            reglas += [dinero(f"promoción sin conexión de la línea {i}", po.get("descuento") if isinstance(po, dict) else "x"),
                       uuid(f"promoción de la línea {i}", po.get("promocion_id") if isinstance(po, dict) else None, False),
                       campo("list", f"promociones de la línea {i}", po.get("aplicadas") if isinstance(po, dict) else None, False)]
        d = l.get("descuento")
        if d:
            reglas += [campo("opcion", f"tipo de descuento de la línea {i}", d.get("tipo") if isinstance(d, dict) else "x", opciones=["porcentaje", "valor"]),
                       dinero(f"descuento de la línea {i}", d.get("valor") if isinstance(d, dict) else None, False)]
    d = params.get("descuento_total")
    if d:
        reglas += [campo("opcion", "tipo del descuento al total", d.get("tipo") if isinstance(d, dict) else "x", opciones=["porcentaje", "valor"]),
                   dinero("descuento al total", d.get("valor") if isinstance(d, dict) else None, False),
                   campo("string", "motivo del descuento", d.get("motivo") if isinstance(d, dict) else None, False, limite={"min": 1, "max": 200})]
    return reglas


def val_finalizar(params):
    reglas = [uuid("venta", params["venta_id"]), campo("list", "pagos", params.get("pagos"), False),
              dinero("total esperado", params.get("total_esperado"), False), campo("bool", "pide factura", params.get("pide_factura"), False),
              uuid("cliente", params.get("cliente_id"), False), uuid("vendedor", params.get("vendedor_id"), False)] + val_lineas(params)
    for i, p in enumerate(params.get("pagos") or [], start=1):
        reglas += [uuid(f"método del pago {i}", p.get("metodo_pago_id") if isinstance(p, dict) else "x"),
                   dinero(f"valor del pago {i}", p.get("valor") if isinstance(p, dict) else None),
                   campo("string", f"referencia del pago {i}", p.get("referencia") if isinstance(p, dict) else None, False, limite={"min": 1, "max": 60})]
    credito = params.get("credito")
    if credito is not None:
        credito = credito if isinstance(credito, dict) else {"plan": "x"}
        reglas += [campo("opcion", "plan del crédito", credito.get("plan"), False, opciones=["cuotas", "libre"]),
                   campo("int", "número de cuotas", credito.get("cuotas"), False),
                   campo("opcion", "periodicidad", credito.get("periodicidad"), False, opciones=["semanal", "quincenal", "mensual"]),
                   campo("date", "primera cuota", credito.get("primera_cuota"), False), campo("date", "fecha límite", credito.get("vence_en"), False),
                   campo("string", "interés", str(credito["interes_pct"]) if credito.get("interes_pct") not in (None, "") else None, False,
                         limite={"min": 1, "max": 6})]
    reglas += [campo("bool", "sin conexión", params.get("sin_conexion"), False),
               campo("int", "segundos de atención", params.get("segundos_atencion"), False),
               campo("string", "hora de la venta", params.get("vendida_en"), False, limite={"min": 10, "max": 40}),
               campo("string", "enlace del comprobante", params.get("token_publico"), False, limite={"min": 24, "max": 64})]
    reservado = params.get("numero_reservado")
    if reservado is not None:
        reservado = reservado if isinstance(reservado, dict) else {}
        reglas += [uuid("reserva de numeración", reservado.get("reserva_id")), campo("int", "número reservado", reservado.get("numero"))]
    formulas = params.get("formulas")
    if formulas is not None and not isinstance(formulas, list):
        reglas.append(campo("list", "fórmulas", "x"))
    for i, f in enumerate(formulas or [], start=1):
        if not isinstance(f, dict):
            reglas.append(campo("list", f"fórmula {i}", "x"))
            continue
        paciente = f.get("paciente") if isinstance(f.get("paciente"), dict) else {}
        reglas += [campo("string", f"documento del paciente (fórmula {i})", paciente.get("documento"), False, limite={"min": 3, "max": 24}),
                   campo("string", f"nombre del paciente (fórmula {i})", paciente.get("nombre"), False, limite={"min": 2, "max": 120}),
                   campo("string", f"teléfono del paciente (fórmula {i})", paciente.get("telefono"), False, limite={"min": 7, "max": 20}),
                   uuid(f"médico (fórmula {i})", f.get("medico_id"), False),
                   campo("string", f"número de la fórmula {i}", f.get("numero"), False, limite={"min": 1, "max": 40}),
                   campo("date", f"fecha de la fórmula {i}", f.get("fecha"), False),
                   campo("string", f"entidad de la fórmula {i}", f.get("entidad"), False, limite={"min": 1, "max": 80}),
                   campo("list", f"líneas de la fórmula {i}", f.get("lineas"))]
        medico = f.get("medico")
        if medico is not None:
            medico = medico if isinstance(medico, dict) else {}
            reglas += [campo("string", f"nombre del médico (fórmula {i})", medico.get("nombre"), False, limite={"min": 3, "max": 120}),
                       campo("string", f"registro del médico (fórmula {i})", medico.get("registro_profesional"), limite={"min": 3, "max": 30})]
        for j, c in enumerate(f.get("lineas") or [], start=1):
            c = c if isinstance(c, dict) else {}
            reglas += [campo("int", f"línea {j} de la fórmula {i}", c.get("linea")), campo("int", f"cantidad formulada (fórmula {i}, línea {j})", c.get("formulada")),
                       campo("string", f"recetario (fórmula {i}, línea {j})", c.get("recetario"), False, limite={"min": 1, "max": 40})]
    comprobante = params.get("comprobante")
    if comprobante is not None and not isinstance(comprobante, dict):
        reglas.append(campo("list", "comprobante", "x"))
    elif comprobante:
        reglas.append(campo("string", "destino del comprobante", comprobante.get("destino"), False, limite={"min": 3, "max": 120}))
    return reglas


def val_abierta(params):
    return [uuid("venta", params["venta_id"]), campo("opcion", "estado", params["estado"], opciones=["borrador", "en_espera"]),
            campo("string", "nombre", params.get("nombre"), False, limite={"min": 1, "max": 40}), uuid("cliente", params.get("cliente_id"), False)]


def val_turno_cerrar(params):
    reglas = [uuid("turno", params.get("turno_id"), False), campo("list", "conteos", params.get("conteos"), False),
              campo("string", "nota", params.get("nota"), False, limite={"min": 1, "max": 500})]
    for i, c in enumerate(params.get("conteos") or [], start=1):
        reglas += [uuid(f"método del conteo {i}", c.get("metodo_pago_id") if isinstance(c, dict) else "x"),
                   dinero(f"valor contado {i}", c.get("contado") if isinstance(c, dict) else None, False)]
    return reglas


def val_filtro_turnos(p):
    return [uuid("sede", p.get("sede_id"), False), uuid("caja", p.get("caja_id"), False),
            campo("opcion", "estado", p.get("estado"), False, opciones=["abierto", "por_cerrar", "cerrado"]),
            campo("date", "desde", p.get("desde"), False), campo("date", "hasta", p.get("hasta"), False),
            campo("bool", "solo con diferencia", p.get("solo_diferencia"), False), campo("int", "límite", p.get("limite"), False)]


def val_metodo(params):
    return [uuid("método de pago", params.get("metodo_pago_id"), False), campo("string", "nombre", params["nombre"], limite={"min": 2, "max": 40}),
            campo("opcion", "tipo", params["tipo"], opciones=TIPOS_METODO), campo("bool", "requiere referencia", params.get("requiere_referencia"), False),
            campo("bool", "conteo manual", params.get("conteo_manual"), False), campo("int", "orden", params.get("orden"), False)]


RULES = {
    "/turno/abrir": lambda p: [dinero("base", p["base"]), campo("string", "nota", p.get("nota"), False, limite={"min": 1, "max": 300})],
    "/turno/resumen": lambda p: [uuid("turno", p.get("turno_id"), False)],
    "/turno/movimiento": lambda p: [campo("opcion", "tipo", p["tipo"], opciones=["ingreso", "retiro", "apertura_cajon"]),
                                    dinero("valor", p.get("valor"), False), campo("string", "motivo", p["motivo"], limite={"min": 3, "max": 200})],
    "/turno/cerrar": val_turno_cerrar,
    "/turno/list": lambda p: val_filtro_turnos(p),
    "/turno/indicadores": lambda p: [uuid("sede", p.get("sede_id"), False)],
    "/turno/ventas": lambda p: [uuid("turno", p["turno_id"])],
    "/turno/anular_cierre": lambda p: [uuid("turno", p["turno_id"]), campo("string", "motivo", p["motivo"], limite={"min": 5, "max": 300}),
                                       campo("string", "código", p["codigo"], limite={"min": 6, "max": 8})],
    "/turno/exportar": lambda p: val_filtro_turnos(p),
    "/venta/cotizar": lambda p: val_lineas(p) + [campo("bool", "pide factura", p.get("pide_factura"), False)],
    "/venta/abiertas": lambda p: [campo("opcion", "estado", p.get("estado"), False, opciones=["borrador", "en_espera"])],
    "/venta/guardar_abierta": val_abierta,
    "/venta/retomar": lambda p: [uuid("venta", p["venta_id"])],
    "/venta/descartar": lambda p: [uuid("venta", p["venta_id"]), campo("string", "motivo", p.get("motivo"), False, limite={"min": 1, "max": 200})],
    "/venta/finalizar": val_finalizar,
    "/venta/comprobante": lambda p: [uuid("venta", p["venta_id"])],
    "/metodo_pago/save": val_metodo,
    "/metodo_pago/change_status": lambda p: [uuid("método de pago", p["metodo_pago_id"]), campo("bool", "activo", p["activo"])],
    "/facturacion/documento_previsto": lambda p: [dinero("total", p.get("total"), False), campo("bool", "pide factura", p.get("pide_factura"), False)],
    "/caja/venta_perdida": lambda p: [uuid("producto", p["producto_id"]), uuid("presentación", p.get("presentacion_id"), False),
                                      campo("int", "cantidad", p.get("cantidad"), False),
                                      campo("opcion", "resultado", p["resultado"], opciones=["nada", "equivalente", "parcial"]),
                                      uuid("equivalente", p.get("equivalente_id"), False)],
    "/comprobante/ver": lambda p: [campo("string", "comprobante", p["token"], limite={"min": 16, "max": 64})],
}
