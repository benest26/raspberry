# ── Étape 1 : image de base légère pour Python ──────────────────────────────
FROM python:3.12-slim AS base

# Variables d'environnement pour Python et pip
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Dépendances système nécessaires pour psycopg2 et XGBoost
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ── Étape 2 : installation des dépendances Python ───────────────────────────
FROM base AS deps

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Étape 3 : image finale de production ────────────────────────────────────
FROM deps AS production

# Copie du code source
COPY data/ ./data/
COPY model/ ./model/
COPY api/ ./api/

# Création du dossier pour les artefacts du modèle (volume monté en production)
RUN mkdir -p model/artifacts

# Utilisateur non-root pour la sécurité (bonne pratique Cloud Run)
RUN useradd --create-home --shell /bin/bash appuser && \
    chown -R appuser:appuser /app
USER appuser

# Port exposé (Cloud Run utilise la variable PORT, défaut 8080)
EXPOSE 8080

# Health check pour Cloud Run
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD python -c "import httpx; httpx.get('http://localhost:8080/health').raise_for_status()"

# Démarrage avec uvicorn (Cloud Run définit $PORT automatiquement)
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --log-level info"]
