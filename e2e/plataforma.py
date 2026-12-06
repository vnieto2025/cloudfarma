"""Recorrido del bloque 2: el administrador activa el 2FA, crea un usuario, empareja esta terminal, cambia un parámetro y
revisa la auditoría; la cajera define su clave con el enlace y entra verificada en la terminal; una droguería nueva se
registra, confirma el correo, crea la clave y activa el 2FA; bodega recupera su clave."""
import re
from playwright.sync_api import sync_playwright, expect
from comun import APP, contexto, shot, abrir_navegador, ingresar, segundo_paso, ultimo_correo, enlace, terminar, digito_nit

with sync_playwright() as p:
    b = abrir_navegador(p)

    # Administradora: primer ingreso con 2FA obligatorio
    page = contexto(b)
    page.goto(f"{APP}/ingresar")
    page.get_by_label("Correo").fill("admin@lasalud.demo")
    page.get_by_label("Clave").fill("farmacia2026")
    page.get_by_role("button", name="Ingresar").click()
    expect(page.get_by_role("heading", name="Activa la verificación en dos pasos")).to_be_visible()
    expect(page.get_by_role("img", name="Código QR para la aplicación de autenticación")).to_be_visible()
    shot(page, "p01-activar-2fa")
    segundo_paso(page, "admin@lasalud.demo")
    expect(page.get_by_role("heading", name="así va tu droguería")).to_be_visible()

    # Usuarios y roles (boceto de Configuración)
    page.get_by_role("link", name="Configuración").click()
    expect(page.get_by_role("heading", name="Usuarios", exact=True)).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("Paula Gómez"))).to_contain_text("Administrador")
    shot(page, "p02-usuarios-y-roles")
    page.get_by_role("button", name="+ Nuevo usuario").click()
    dialogo = page.get_by_role("dialog")
    dialogo.get_by_label("Nombre").fill("Laura Gómez")
    dialogo.get_by_label("Correo").fill("laura@lasalud.demo")
    dialogo.get_by_label("Cargo").fill("Cajera")
    dialogo.get_by_label("Cajero").check()
    dialogo.get_by_role("button", name="Crear usuario").click()
    expect(page.get_by_role("dialog", name="Enlace para definir la clave")).to_be_visible()
    enlace_laura = page.get_by_role("dialog", name="Enlace para definir la clave").locator(".enlace-texto").inner_text()
    page.get_by_role("button", name="Listo").click()
    expect(page.get_by_role("row", name=re.compile("Laura Gómez"))).to_contain_text("Sin clave aún")

    # Permisos de un rol: el cajero anula ventas con supervisor
    page.get_by_role("button", name="Permisos de Cajero").click()
    expect(page.get_by_role("dialog").get_by_label("Anular una venta")).to_have_value("con_supervisor")
    shot(page, "p03-permisos-cajero")
    page.get_by_role("dialog").get_by_role("button", name="Cerrar").first.click()

    # Terminales: alta, código y emparejar este mismo navegador
    page.get_by_role("link", name="Terminales").click()
    page.get_by_role("button", name="+ Nueva terminal").click()
    page.get_by_role("dialog").get_by_label("Nombre").fill("Caja 1 · computador")
    page.get_by_role("dialog").get_by_role("button", name="Crear y generar código").click()
    ventana_codigo = page.get_by_role("dialog", name="Código para Caja 1 · computador")
    expect(ventana_codigo).to_be_visible()
    codigo = ventana_codigo.locator(".codigo-grande").inner_text()
    shot(page, "p04-codigo-terminal")
    page.get_by_role("button", name="Listo").click()
    page.get_by_label("Código de emparejamiento").fill(codigo)
    page.get_by_role("button", name="Emparejar este equipo").click()
    expect(page.get_by_text("Este navegador está emparejado como")).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("Caja 1 · computador"))).to_contain_text("Activa")
    shot(page, "p05-terminales")

    # Empresa: un parámetro con nueva vigencia
    page.get_by_role("link", name="Empresa").click()
    page.get_by_role("button", name="Cambiar Descuento manual sin supervisor hasta").click()
    page.get_by_role("dialog").get_by_label("Porcentaje").fill("15")
    page.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    expect(page.get_by_text("15 %")).to_be_visible()
    shot(page, "p06-empresa")

    # Auditoría
    page.get_by_role("link", name="Ver auditoría").click()
    expect(page.get_by_role("cell", name="Cambió un parámetro")).to_be_visible()
    expect(page.get_by_role("cell", name="Emparejó una terminal")).to_be_visible()
    shot(page, "p07-auditoria")
    page.get_by_role("button", name=re.compile("Sesiones activas")).click()
    expect(page.get_by_text("Esta sesión")).to_be_visible()

    # Cajera: define su clave; este navegador es la terminal, así que su sesión queda verificada
    page.get_by_role("button", name="Salir").click()
    page.goto(enlace_laura.replace("http://localhost:5173", APP))
    expect(page.get_by_role("heading", name="Crea tu clave")).to_be_visible()
    page.get_by_label("Clave nueva").fill("arepa con queso 2026")
    page.get_by_label("Repite la clave").fill("arepa con queso 2026")
    page.get_by_role("button", name="Guardar clave y entrar").click()
    # Su primera pantalla es la caja, en la terminal autorizada
    expect(page.get_by_text("Terminal autorizada")).to_be_visible()
    page.goto(f"{APP}/cuenta")
    expect(page.get_by_role("listitem").filter(has_text="Terminal")).to_contain_text("Caja 1 · computador")
    shot(page, "p08-cajera-terminal")
    page.context.close()

    # Registro de una droguería nueva
    page = contexto(b)
    page.goto(f"{APP}/registro")
    page.get_by_label("NIT").fill("800197268")
    dv = digito_nit("800197268")
    page.get_by_label("DV").fill(str((dv + 1) % 10))
    page.get_by_label("Razón social").fill("Droguería El Prado S.A.S.")
    page.get_by_label("Nombre comercial").fill("Droguería El Prado")
    page.get_by_label("Nombre de la primera sede").fill("Sede Prado")
    page.get_by_label("Nombre", exact=True).fill("Camilo Prado")
    page.get_by_label("Correo").fill("camilo@prado.demo")
    page.get_by_role("checkbox").check()
    page.get_by_role("button", name="Registrar").click()
    expect(page.get_by_role("alert")).to_contain_text("dígito de verificación")
    page.get_by_label("DV").fill(str(dv))
    shot(page, "p09-registro")
    page.get_by_role("button", name="Registrar").click()
    expect(page.get_by_role("heading", name="Revisa tu correo")).to_be_visible()
    page.goto(enlace(ultimo_correo("camilo@prado.demo")))
    page.get_by_label("Clave", exact=True).fill("el prado nos cuida")
    page.get_by_label("Repite la clave").fill("el prado nos cuida")
    page.get_by_role("button", name="Crear la droguería").click()
    expect(page.get_by_role("heading", name="Activa la verificación en dos pasos")).to_be_visible()
    segundo_paso(page, "camilo@prado.demo")
    expect(page.get_by_role("heading", name="así va tu droguería")).to_be_visible()
    expect(page.get_by_text("En prueba")).to_be_visible()
    shot(page, "p10-droguería-nueva")
    page.context.close()

    # Bodega recupera su clave
    page = contexto(b)
    page.goto(f"{APP}/ingresar")
    page.get_by_role("button", name="¿Olvidaste tu clave?").click()
    page.get_by_label("Correo").fill("bodega@lasalud.demo")
    page.get_by_role("button", name="Enviar enlace").click()
    expect(page.get_by_role("heading", name="Revisa tu correo")).to_be_visible()
    page.goto(enlace(ultimo_correo("bodega@lasalud.demo")))
    expect(page.get_by_role("heading", name="Crea una clave nueva")).to_be_visible()
    page.get_by_label("Clave nueva").fill("bodega sin desorden")
    page.get_by_label("Repite la clave").fill("bodega sin desorden")
    page.get_by_role("button", name="Guardar clave y entrar").click()
    expect(page.get_by_role("navigation", name="Menú principal")).to_be_visible()
    page.context.close()

    # Celular: usuarios y roles
    cel = contexto(b, 390, 844)
    ingresar(cel, "admin@lasalud.demo")
    cel.goto(f"{APP}/configuracion/usuarios")
    expect(cel.get_by_role("heading", name="Usuarios", exact=True)).to_be_visible()
    shot(cel, "p11-celular-usuarios")
    b.close()

terminar(esperados=("status of 400",))
