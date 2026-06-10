"""
Script de réentraînement hebdomadaire du modèle XGBoost.
Peut être déclenché par :
  - Cloud Scheduler (recommandé sur GCP) → POST /retrain
  - Cron job : 0 3 * * 1 python -m model.retrain
  - APScheduler embarqué (démarré avec l'API via START_SCHEDULER=true)
"""

from __future__ import annotations

import os
from datetime import datetime

from loguru import logger

from data.fetch_matches import collect_season_data
from model.train import run_training_pipeline
from model.predict import reload_model


def retrain_pipeline(fetch_new_data: bool = True) -> dict:
    """
    Pipeline complet de réentraînement :
    1. Collecte des nouveaux matchs depuis API-Football
    2. Réentraînement du modèle XGBoost
    3. Rechargement du modèle en mémoire si on est dans l'API

    Retourne un résumé de l'opération.
    """
    started_at = datetime.utcnow()
    logger.info("=== Démarrage du réentraînement hebdomadaire ===")

    # Étape 1 — Collecte des nouvelles données
    if fetch_new_data:
        league_ids = [
            int(x) for x in os.getenv("LEAGUE_IDS", "39").split(",")
        ]
        season = int(os.getenv("CURRENT_SEASON", str(datetime.utcnow().year)))

        logger.info(f"Collecte des données pour les ligues : {league_ids}, saison {season}")
        for league_id in league_ids:
            try:
                # fetch_stats=False pour économiser les requêtes API (quota journalier)
                collect_season_data(league_id, season, fetch_stats=False)
            except Exception as e:
                logger.error(f"Erreur collecte ligue {league_id} : {e}")

    # Étape 2 — Réentraînement du modèle
    logger.info("Réentraînement du modèle XGBoost...")
    try:
        run_training_pipeline()
        training_success = True
    except Exception as e:
        logger.error(f"Erreur pendant l'entraînement : {e}")
        training_success = False

    # Étape 3 — Rechargement du modèle en mémoire (si API en cours d'exécution)
    if training_success:
        try:
            reload_model()
            logger.info("Modèle rechargé avec succès en mémoire")
        except Exception as e:
            logger.warning(f"Impossible de recharger le modèle : {e}")

    duration_seconds = (datetime.utcnow() - started_at).total_seconds()
    logger.info(f"=== Réentraînement terminé en {duration_seconds:.1f}s ===")

    return {
        "status": "success" if training_success else "error",
        "fetch_new_data": fetch_new_data,
        "duration_seconds": duration_seconds,
        "completed_at": datetime.utcnow().isoformat(),
    }


def setup_weekly_scheduler():
    """
    Configure APScheduler pour un réentraînement automatique tous les lundis à 3h.
    À appeler au démarrage de l'application si START_SCHEDULER=true.
    """
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        func=lambda: retrain_pipeline(fetch_new_data=True),
        trigger=CronTrigger(day_of_week="mon", hour=3, minute=0),
        id="weekly_retrain",
        name="Réentraînement hebdomadaire XGBoost",
        replace_existing=True,
        misfire_grace_time=3600,   # tolère 1h de retard
    )
    scheduler.start()
    logger.info("Planificateur démarré — réentraînement tous les lundis à 03:00 UTC")
    return scheduler


if __name__ == "__main__":
    # Exécution directe (cron job ou test manuel)
    import sys
    fetch = "--no-fetch" not in sys.argv
    result = retrain_pipeline(fetch_new_data=fetch)
    print(result)
    sys.exit(0 if result["status"] == "success" else 1)
