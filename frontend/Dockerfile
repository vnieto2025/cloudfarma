# Interfaz de CloudFarma: se compila con Vite y la sirve Caddy, que también da HTTPS y pasa /api al backend (mismo origen, ADR-016)
FROM node:24-alpine AS build
WORKDIR /app
RUN npm install -g pnpm@11.20.0
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
# Enlace del botón «Hablar con soporte» (WhatsApp o correo)
ARG VITE_SOPORTE_URL=
ENV VITE_SOPORTE_URL=$VITE_SOPORTE_URL
RUN pnpm build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
