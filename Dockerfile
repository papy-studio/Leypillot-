# Étape 1 : compiler l'interface React (web/).
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
RUN npm run build

# Étape 2 : l'API, qui sert aussi l'interface compilée.
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY leypilot ./leypilot
COPY openfisca_leypilot ./openfisca_leypilot
COPY alembic.ini ./alembic.ini
COPY migrations ./migrations
# Clients fictifs et documents du fil rouge, lus par « python -m leypilot.taches.demo ».
COPY donnees_exemple ./donnees_exemple
# Site source-demo (textes fictifs déposés pendant la démonstration), service à part.
COPY source_demo ./source_demo
# Installation en mode éditable : le code lit donnees_exemple/ à côté de leypilot/.
RUN pip install --no-cache-dir -e .
COPY --from=web /web/dist ./web/dist

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn leypilot.api.main:app --host 0.0.0.0 --port 8000"]
