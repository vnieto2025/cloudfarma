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

## Arranque en desarrollo

Requiere PostgreSQL 16 o superior, Python 3.14 y Node 22.

```bash
# Backend
cd backend
python -m venv env
env/Scripts/pip install -r requirements-dev.txt
cp .env.example .env            # completar claves; DB_USER debe ser dueño de la base con BYPASSRLS (ADR-013)
env/Scripts/python seed.py --demo   # migraciones, rol cf_app, catálogo y dos droguerías de ejemplo
env/Scripts/python main.py          # http://localhost:8000

# Frontend (otra terminal)
cd frontend
pnpm install
pnpm dev                            # http://localhost:5173 (la API va por /api)
```

Usuarios de ejemplo (clave `farmacia2026`): `admin@lasalud.demo`, `regente@lasalud.demo`, `cajero@lasalud.demo`,
`bodega@lasalud.demo`, `admin@sanjorge.demo` y `contador@demo.co` (en las dos droguerías). Los administradores deben
activar la verificación en dos pasos en su primer ingreso (Google Authenticator, Microsoft Authenticator o Authy).

Sin `SMTP_HOST` en `.env`, los correos (enlaces para definir o recuperar la clave, confirmación del registro) no se
envían: quedan en `backend/correos_dev.jsonl`.

## Pruebas

```bash
cd backend && env/Scripts/python -m pytest tests -q     # usa la base DB_NAME_TEST, que se recrea en cada corrida
cd e2e && python correr_todo.py                          # recrea la base cloudfarma_e2e y levanta todo solo
```
