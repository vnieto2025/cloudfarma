# Backend de CloudFarma. Dos imágenes: «app» (la API) y «respaldos» (la misma, con pg_dump 18 y rclone)
FROM python:3.14-slim AS app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
RUN useradd --create-home --uid 1000 cloudfarma && mkdir -p /datos/media /datos/privado

ENV MEDIA_DIR=/datos/media \
    PRIVADO_DIR=/datos/privado

EXPOSE 8001

# Arranca como root solo para ajustar el dueño de los volúmenes; migra y sirve sin privilegios.
# Un solo proceso: el límite por IP, los tiempos y la cola de facturación viven en memoria (ADR-046).
# Solo Caddy llega a este puerto, por la red interna: por eso se confía en su X-Forwarded-For.
CMD ["sh", "-c", "find /datos ! -user cloudfarma -exec chown cloudfarma: {} + && exec setpriv --reuid=1000 --regid=1000 --init-groups sh -c 'python seed.py && exec uvicorn main:app --host 0.0.0.0 --port 8001 --proxy-headers --forwarded-allow-ips=\"*\" --no-server-header'"]


FROM app AS respaldos
# pg_dump debe ser de la misma versión que el servidor: Debian trae otra, se usa el repositorio oficial de PostgreSQL
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-common ca-certificates rclone \
    && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
    && apt-get install -y --no-install-recommends postgresql-client-18 \
    && rm -rf /var/lib/apt/lists/*
ENV RESPALDOS_DIR=/respaldos
CMD ["python", "respaldo.py", "diario"]
