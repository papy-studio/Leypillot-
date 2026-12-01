FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY leypilot ./leypilot
COPY openfisca_leypilot ./openfisca_leypilot
COPY alembic.ini ./alembic.ini
COPY migrations ./migrations
RUN pip install --no-cache-dir .

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn leypilot.api.main:app --host 0.0.0.0 --port 8000"]
