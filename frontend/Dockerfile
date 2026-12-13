# Multi-stage: build the static Vite bundle, then serve it with nginx. No SPA fallback
# routing needed — App.tsx has no client-side router (screen transitions are plain React
# state), so there are no deep routes for nginx to 404 on.
FROM node:20-slim AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Baked in at build time (Vite inlines import.meta.env.* into the bundle) — override with
# --build-arg or docker-compose's build.args to point at a non-default backend URL.
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL

RUN npm run build

FROM nginx:1.27-alpine

COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
