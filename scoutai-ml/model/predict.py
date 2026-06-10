"""
Module de prédiction : charge le modèle XGBoost et calcule les probabilités
pour un match donné (victoire domicile / nul / victoire extérieur).
"""

from __future__ import annotations

import os
from datetime import datetime
from functools import lru_cache

import numpy as np
from loguru import logger
from xgboost import XGBClassifier

from data.database import Prediction, db_session
from data.preprocess import build_feature_vector
from model.train import load_latest_model


# ── Chargement paresseux du modèle (singleton) ───────────────────────────────

_model: XGBClassifier | None = None


def get_model() -> XGBClassifier:
    """Retourne le modèle en mémoire, le charge si nécessaire."""
    global _model
    if _model is None:
        _model = load_latest_model()
    return _model


def reload_model() -> None:
    """Force le rechargement du modèle (utile après réentraînement)."""
    global _model
    _model = None
    get_model()
    logger.info("Modèle rechargé en mémoire")


# ── Calcul de la confiance ────────────────────────────────────────────────────

def compute_confidence(probs: np.ndarray) -> float:
    """
    Mesure de confiance normalisée entre 0 et 1.
    Une proba uniforme (1/3, 1/3, 1/3) donne confiance=0,
    une proba certaine (1, 0, 0) donne confiance=1.
    """
    max_prob = float(np.max(probs))
    # Normalisation : (max - chance_level) / (1 - chance_level)
    confidence = (max_prob - 1 / 3) / (2 / 3)
    return float(np.clip(confidence, 0.0, 1.0))


# ── Prédiction principale ─────────────────────────────────────────────────────

def predict_match(
    home_team_id: int,
    away_team_id: int,
    league_id: int | None = None,
    season: int | None = None,
    reference_date: datetime | None = None,
    store: bool = True,
) -> dict[str, float]:
    """
    Prédit les probabilités de résultat pour un match.

    Retourne un dictionnaire avec :
    - homeWin  : probabilité de victoire de l'équipe à domicile (0-1)
    - draw     : probabilité de match nul (0-1)
    - awayWin  : probabilité de victoire de l'équipe extérieure (0-1)
    - confidence : indice de confiance de la prédiction (0-1)
    """
    if reference_date is None:
        reference_date = datetime.utcnow()

    if season is None:
        season = int(os.getenv("CURRENT_SEASON", str(reference_date.year)))

    # Construction des caractéristiques
    with db_session() as session:
        features = build_feature_vector(
            home_team_id=home_team_id,
            away_team_id=away_team_id,
            reference_date=reference_date,
            session=session,
            league_id=league_id,
        )

    # Prédiction XGBoost
    model = get_model()
    X = features.reshape(1, -1)
    probs = model.predict_proba(X)[0]   # [P(A), P(D), P(H)] — classes 0, 1, 2

    away_win_prob = float(probs[0])
    draw_prob = float(probs[1])
    home_win_prob = float(probs[2])
    confidence = compute_confidence(probs)

    result = {
        "homeWin": round(home_win_prob, 4),
        "draw": round(draw_prob, 4),
        "awayWin": round(away_win_prob, 4),
        "confidence": round(confidence, 4),
    }

    logger.info(
        f"Prédiction {home_team_id} vs {away_team_id} : "
        f"Domicile={home_win_prob:.1%} | Nul={draw_prob:.1%} | "
        f"Extérieur={away_win_prob:.1%} | Confiance={confidence:.1%}"
    )

    # Enregistrement de la prédiction en base pour le suivi
    if store:
        _store_prediction(
            home_team_id, away_team_id, league_id, season,
            home_win_prob, draw_prob, away_win_prob, confidence,
        )

    return result


def _store_prediction(
    home_team_id: int,
    away_team_id: int,
    league_id: int | None,
    season: int,
    home_win_prob: float,
    draw_prob: float,
    away_win_prob: float,
    confidence: float,
) -> None:
    """Persiste la prédiction en base pour l'analyse des performances ultérieure."""
    try:
        from pathlib import Path
        import re

        # Récupération de la version du modèle actif
        latest = Path(os.getenv("MODEL_DIR", "model/artifacts")) / "latest.joblib"
        version = "unknown"
        if latest.is_symlink():
            target = latest.resolve().name
            match = re.search(r"xgboost_(.+)\.joblib", target)
            if match:
                version = match.group(1)

        with db_session() as session:
            session.add(Prediction(
                home_team_id=home_team_id,
                away_team_id=away_team_id,
                league_id=league_id,
                season=season,
                home_win_prob=home_win_prob,
                draw_prob=draw_prob,
                away_win_prob=away_win_prob,
                confidence=confidence,
                model_version=version,
            ))
    except Exception as e:
        # La sauvegarde de la prédiction ne doit pas bloquer la réponse
        logger.warning(f"Impossible de sauvegarder la prédiction : {e}")
