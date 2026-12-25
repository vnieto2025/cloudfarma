# CloudFarma

SaaS para droguerías y farmacias de Colombia. Especificación en [cloudfarma/docs](cloudfarma/docs/00-indice.md);
reglas de trabajo en [CLAUDE.md](CLAUDE.md); decisiones en [21-decisiones.md](cloudfarma/docs/21-decisiones.md).

## Estructura

| Carpeta | Contenido |
|---|---|
| `backend/` | FastAPI: `Router` → `Class` → `Querys` → `Rules`, modelos SQLAlchemy en `Models`, migraciones Alembic en `migrations` |
| `frontend/` | Vue 3 (JavaScript) + Pinia + Vue Router, sin librerías de interfaz; tokens en `src/assets/main.css` |
| `e2e/` | Recorridos de interfaz con Playwright |
| `imagenes/` | Bocetos aprobados de la interfaz |

## Producción

Docker Compose con HTTPS y respaldos cifrados: [F4-02](cloudfarma/docs/fase-4/F4-02-despliegue-y-respaldos.md).

## Arranque en desarrollo

Requiere PostgreSQL 16 o superior, Python 3.14 y Node 22.

```bash
# Backend
cd backend
python -m venv env
env/Scripts/pip install -r requirements-dev.txt
cp .env.example .env            # completar claves; DB_USER debe ser dueño de la base con BYPASSRLS (ADR-013)
env/Scripts/python seed.py --demo   # migraciones, rol cf_app, catálogo y dos droguerías de ejemplo
env/Scripts/python main.py          # http://localhost:8001

# Frontend (otra terminal)
cd frontend
pnpm install
pnpm dev --host                     # http://localhost:5174 y http://IP-DEL-PC:5174 (la API va por /api)
```

Guía para probar a mano (usuarios, caja, recorridos): [GUIA-PRUEBAS-MANUALES.md](GUIA-PRUEBAS-MANUALES.md).

Usuarios de ejemplo (clave `farmacia2026`): `admin@lasalud.demo`, `regente@lasalud.demo`, `cajero@lasalud.demo`,
`bodega@lasalud.demo`, `admin@sanjorge.demo` y `contador@demo.co` (en las dos droguerías). Los administradores deben
activar la verificación en dos pasos en su primer ingreso (Google Authenticator, Microsoft Authenticator o Authy).

Sin `SMTP_HOST` en `.env`, los correos (enlaces para definir o recuperar la clave, confirmación del registro) no se
envían: quedan en `backend/correos_dev.jsonl`.

O todo de una vez con **`iniciar.bat`** (aplica migraciones, abre backend y frontend en su ventana y el navegador).
Los puertos 8001 y 5174 no chocan con RestaurantERP (8000 y 5173). Para que otros equipos de la red entren, abren
`http://IP-DEL-PC:5174`; en `backend/.env` pon esa misma dirección en `PUBLIC_URL` (la usan los enlaces de los correos)
y, si Windows lo pregunta, permite el acceso en redes privadas.

## Pruebas

```bash
cd backend && env/Scripts/python probar.py              # todas, en partes al mismo tiempo
cd backend && env/Scripts/python -m pytest tests -q     # usa la base DB_NAME_TEST, que se recrea en cada corrida
cd e2e && python correr_todo.py                          # en 4 partes, cada una con su base; --compilado prueba la versión de producción
cd e2e && python -m playwright install webkit             # una vez: el motor de Safari para tablet_webkit (iPad)
cd backend && env/Scripts/python pruebas_carga.py         # 6.000 productos y 20.000 lotes en cloudfarma_carga; mide tiempos
```

El proceso nocturno del inventario (consistencia y lotes vencidos) corre solo a las 00:05 dentro del servidor; a mano:
`env/Scripts/python nocturno.py`. El estado de la fase 1 está en
[F1-06-cierre-de-fase.md](cloudfarma/docs/fase-1/F1-06-cierre-de-fase.md).
