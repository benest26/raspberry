"""
API FastAPI pour la prédiction de résultats de matchs de football.
Endpoint principal : POST /predict
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, BackgroundTasks, status
from loguru import logger

from api.schemas import (
    HealthResponse, PredictRequest, PredictResponse, RetrainResponse,
)
from data.database import init_db
from model.predict import get_model, predict_match


# ── Démarrage et arrêt de l'application ──────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialise la base de données et pré-charge le modèle au démarrage."""
    logger.info("Démarrage de ScoutAI ML API...")

    # Création des tables si elles n'existent pas
    try:
        init_db()
        logger.info("Base de données initialisée")
    except Exception as e:
        logger.error(f"Erreur d'initialisation de la base : {e}")

    # Pré-chargement du modèle pour éviter la latence à la première requête
    try:
        get_model()
        logger.info("Modèle XGBoost chargé en mémoire")
    except FileNotFoundError:
        logger.warning(
            "Aucun modèle trouvé. Lancez l'entraînement avec : "
            "docker exec <container> python -m model.train"
        )
    except Exception as e:
        logger.error(f"Erreur de chargement du modèle : {e}")

    # Démarrage du planificateur de réentraînement si activé
    scheduler = None
    if os.getenv("START_SCHEDULER", "false").lower() == "true":
        from model.retrain import setup_weekly_scheduler
        scheduler = setup_weekly_scheduler()

    yield  # L'application est en cours d'exécution

    # Arrêt propre
    if scheduler:
        scheduler.shutdown()
    logger.info("API arrêtée")


# ── Application FastAPI ───────────────────────────────────────────────────────

app = FastAPI(
    title="ScoutAI ML",
    description=(
        "API de prédiction de matchs de football basée sur XGBoost. "
        "Retourne les probabilités de victoire, nul et défaite."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse, tags=["Monitoring"])
async def health_check() -> HealthResponse:
    """Vérifie l'état de l'API, du modèle et de la base de données."""
    model_loaded = False
    db_connected = False

    try:
        get_model()
        model_loaded = True
    except Exception:
        pass

    try:
        from data.database import db_session, Match
        with db_session() as session:
            session.query(Match).limit(1).all()
        db_connected = True
    except Exception:
        pass

    return HealthResponse(
        status="ok" if (model_loaded and db_connected) else "degraded",
        model_loaded=model_loaded,
        db_connected=db_connected,
        version=app.version,
    )


@app.post(
    "/predict",
    response_model=PredictResponse,
    status_code=status.HTTP_200_OK,
    tags=["Prédiction"],
    summary="Prédire le résultat d'un match",
)
async def predict(request: PredictRequest) -> PredictResponse:
    """
    Prédit les probabilités de résultat pour un match de football.

    Les probabilités `homeWin + draw + awayWin` somment toujours à 1.0.
    Le champ `confidence` mesure à quel point le modèle est certain
    de sa prédiction (0 = incertain, 1 = très confiant).
    """
    try:
        result = predict_match(
            home_team_id=request.home_team_id,
            away_team_id=request.away_team_id,
            league_id=request.league_id,
            season=request.season,
            reference_date=request.match_date,
            store=True,
        )
    except FileNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Modèle non disponible. Contactez l'administrateur pour lancer l'entraînement.",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )
    except Exception as e:
        logger.exception(f"Erreur inattendue lors de la prédiction : {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur interne lors du calcul de la prédiction.",
        )

    return PredictResponse(
        homeWin=result["homeWin"],
        draw=result["draw"],
        awayWin=result["awayWin"],
        confidence=result["confidence"],
        home_team_id=request.home_team_id,
        away_team_id=request.away_team_id,
        predicted_at=datetime.utcnow(),
    )


@app.post(
    "/retrain",
    response_model=RetrainResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Administration"],
    summary="Déclencher un réentraînement manuel du modèle",
)
async def trigger_retrain(
    background_tasks: BackgroundTasks,
    fetch_new_data: bool = True,
) -> RetrainResponse:
    """
    Lance le pipeline de réentraînement en arrière-plan.
    fetch_new_data=true : récupère aussi les nouveaux matchs depuis API-Football.
    """
    from model.retrain import retrain_pipeline

    started_at = datetime.utcnow()
    # Exécution en arrière-plan pour ne pas bloquer la réponse HTTP
    background_tasks.add_task(retrain_pipeline, fetch_new_data=fetch_new_data)
    logger.info(f"Réentraînement déclenché manuellement (fetch={fetch_new_data})")

    return RetrainResponse(
        status="accepted",
        message="Réentraînement lancé en arrière-plan. Consultez les logs pour le suivi.",
        started_at=started_at,
    )


@app.post(
    "/collect",
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Administration"],
    summary="Déclencher la collecte de données API-Football",
)
async def trigger_collect(
    background_tasks: BackgroundTasks,
    league_id: int = 39,
    season: int | None = None,
) -> dict:
    """Lance la collecte des données d'une ligue en arrière-plan."""
    from data.fetch_matches import collect_season_data

    if season is None:
        season = int(os.getenv("CURRENT_SEASON", str(datetime.utcnow().year)))

    background_tasks.add_task(collect_season_data, league_id, season)
    return {
        "status": "accepted",
        "message": f"Collecte ligue {league_id} saison {season} lancée en arrière-plan.",
    }


# ── Point d'entrée ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "api.main:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("API_PORT", "8080")),
        reload=os.getenv("ENV", "production") == "development",
        log_level="info",
    )
