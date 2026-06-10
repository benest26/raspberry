"""
Ingénierie des caractéristiques (feature engineering) pour le modèle XGBoost.
Pour chaque match, on calcule des statistiques glissantes sur les N derniers matchs
des deux équipes, ainsi que les statistiques face-à-face (H2H).
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd
from loguru import logger
from sqlalchemy.orm import Session

from data.database import Match, db_session

# Nombre de matchs précédents utilisés pour calculer la forme
LOOKBACK = 5

# Colonnes du vecteur de caractéristiques (dans l'ordre)
FEATURE_NAMES = [
    # Forme domicile (N derniers matchs toutes compétitions)
    "home_form_win_rate",
    "home_form_draw_rate",
    "home_form_goals_scored_avg",
    "home_form_goals_conceded_avg",
    "home_form_shots_avg",
    "home_form_shots_on_target_avg",
    # Forme extérieur
    "away_form_win_rate",
    "away_form_draw_rate",
    "away_form_goals_scored_avg",
    "away_form_goals_conceded_avg",
    "away_form_shots_avg",
    "away_form_shots_on_target_avg",
    # Forme domicile uniquement à domicile
    "home_home_win_rate",
    "home_home_goals_scored_avg",
    "home_home_goals_conceded_avg",
    # Forme extérieur uniquement en déplacement
    "away_away_win_rate",
    "away_away_goals_scored_avg",
    "away_away_goals_conceded_avg",
    # Face-à-face (H2H)
    "h2h_home_win_rate",
    "h2h_draw_rate",
    "h2h_goals_avg",
    "h2h_matches_count",
]


# ── Calcul des statistiques de forme ─────────────────────────────────────────

def _compute_form(
    matches: list[Match],
    team_id: int,
    home_only: bool = False,
    away_only: bool = False,
    n: int = LOOKBACK,
) -> dict[str, float]:
    """
    Calcule les statistiques de forme pour une équipe sur les N derniers matchs.
    home_only / away_only filtre les matchs à domicile ou en déplacement.
    """
    relevant = []
    for m in sorted(matches, key=lambda x: x.match_date, reverse=True):
        if m.result is None:
            continue
        is_home = m.home_team_id == team_id
        is_away = m.away_team_id == team_id
        if home_only and not is_home:
            continue
        if away_only and not is_away:
            continue
        if not (is_home or is_away):
            continue
        relevant.append(m)
        if len(relevant) >= n:
            break

    if not relevant:
        # Valeurs neutres si pas d'historique disponible
        return {
            "win_rate": 1 / 3,
            "draw_rate": 1 / 3,
            "goals_scored_avg": 1.3,
            "goals_conceded_avg": 1.3,
            "shots_avg": 12.0,
            "shots_on_target_avg": 4.5,
        }

    wins = draws = 0
    goals_scored: list[float] = []
    goals_conceded: list[float] = []
    shots: list[float] = []
    shots_on_target: list[float] = []

    for m in relevant:
        is_home = m.home_team_id == team_id
        if is_home:
            scored = m.home_goals or 0
            conceded = m.away_goals or 0
            result = m.result
            shot_val = m.home_shots
            sot_val = m.home_shots_on_target
        else:
            scored = m.away_goals or 0
            conceded = m.home_goals or 0
            result = "H" if m.result == "A" else ("A" if m.result == "H" else "D")
            shot_val = m.away_shots
            sot_val = m.away_shots_on_target

        goals_scored.append(scored)
        goals_conceded.append(conceded)
        if result == "H":
            wins += 1
        elif result == "D":
            draws += 1
        if shot_val is not None:
            shots.append(shot_val)
        if sot_val is not None:
            shots_on_target.append(sot_val)

    n_played = len(relevant)
    return {
        "win_rate": wins / n_played,
        "draw_rate": draws / n_played,
        "goals_scored_avg": float(np.mean(goals_scored)),
        "goals_conceded_avg": float(np.mean(goals_conceded)),
        "shots_avg": float(np.mean(shots)) if shots else 12.0,
        "shots_on_target_avg": float(np.mean(shots_on_target)) if shots_on_target else 4.5,
    }


def _compute_h2h(
    matches: list[Match],
    home_team_id: int,
    away_team_id: int,
    n: int = LOOKBACK,
) -> dict[str, float]:
    """
    Calcule les statistiques face-à-face entre deux équipes.
    Les confrontations sont orientées du point de vue de home_team_id.
    """
    h2h = []
    for m in sorted(matches, key=lambda x: x.match_date, reverse=True):
        if m.result is None:
            continue
        both = {m.home_team_id, m.away_team_id} == {home_team_id, away_team_id}
        if both:
            h2h.append(m)
        if len(h2h) >= n:
            break

    if not h2h:
        return {"home_win_rate": 1 / 3, "draw_rate": 1 / 3, "goals_avg": 2.5, "count": 0.0}

    wins = draws = 0
    total_goals: list[float] = []

    for m in h2h:
        total_goals.append((m.home_goals or 0) + (m.away_goals or 0))
        if m.home_team_id == home_team_id:
            if m.result == "H":
                wins += 1
            elif m.result == "D":
                draws += 1
        else:
            if m.result == "A":
                wins += 1
            elif m.result == "D":
                draws += 1

    n_played = len(h2h)
    return {
        "home_win_rate": wins / n_played,
        "draw_rate": draws / n_played,
        "goals_avg": float(np.mean(total_goals)),
        "count": float(n_played),
    }


# ── Construction du vecteur de caractéristiques ───────────────────────────────

def build_feature_vector(
    home_team_id: int,
    away_team_id: int,
    reference_date: datetime,
    session: Session,
    league_id: int | None = None,
) -> np.ndarray:
    """
    Construit le vecteur de caractéristiques pour un match (home vs away)
    en utilisant uniquement les données antérieures à reference_date.
    """
    # Récupération des matchs passés pour les deux équipes
    home_matches = (
        session.query(Match)
        .filter(
            Match.match_date < reference_date,
            Match.result.isnot(None),
            (Match.home_team_id == home_team_id) | (Match.away_team_id == home_team_id),
        )
        .order_by(Match.match_date.desc())
        .limit(50)   # 50 derniers matchs suffisent pour calculer les stats
        .all()
    )

    away_matches = (
        session.query(Match)
        .filter(
            Match.match_date < reference_date,
            Match.result.isnot(None),
            (Match.home_team_id == away_team_id) | (Match.away_team_id == away_team_id),
        )
        .order_by(Match.match_date.desc())
        .limit(50)
        .all()
    )

    # Calcul des statistiques de forme
    home_form = _compute_form(home_matches, home_team_id)
    away_form = _compute_form(away_matches, away_team_id)
    home_home_form = _compute_form(home_matches, home_team_id, home_only=True)
    away_away_form = _compute_form(away_matches, away_team_id, away_only=True)
    h2h = _compute_h2h(home_matches + away_matches, home_team_id, away_team_id)

    # Assemblage du vecteur
    features = np.array([
        home_form["win_rate"],
        home_form["draw_rate"],
        home_form["goals_scored_avg"],
        home_form["goals_conceded_avg"],
        home_form["shots_avg"],
        home_form["shots_on_target_avg"],
        away_form["win_rate"],
        away_form["draw_rate"],
        away_form["goals_scored_avg"],
        away_form["goals_conceded_avg"],
        away_form["shots_avg"],
        away_form["shots_on_target_avg"],
        home_home_form["win_rate"],
        home_home_form["goals_scored_avg"],
        home_home_form["goals_conceded_avg"],
        away_away_form["win_rate"],
        away_away_form["goals_scored_avg"],
        away_away_form["goals_conceded_avg"],
        h2h["home_win_rate"],
        h2h["draw_rate"],
        h2h["goals_avg"],
        h2h["count"],
    ], dtype=np.float32)

    return features


# ── Construction du dataset d'entraînement ────────────────────────────────────

LABEL_MAP = {"H": 2, "D": 1, "A": 0}   # classe 2=domicile, 1=nul, 0=extérieur


def build_training_dataset(
    min_matches_per_team: int = 5,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Itère sur tous les matchs terminés et génère les features + labels.
    On utilise uniquement les données disponibles AVANT chaque match (pas de fuite).
    """
    with db_session() as session:
        # Récupération de tous les matchs terminés triés par date
        all_matches = (
            session.query(Match)
            .filter(Match.result.isnot(None))
            .order_by(Match.match_date.asc())
            .all()
        )

    logger.info(f"Construction du dataset : {len(all_matches)} matchs disponibles")

    X_rows: list[np.ndarray] = []
    y_labels: list[int] = []
    skipped = 0

    with db_session() as session:
        for i, match in enumerate(all_matches):
            if i % 200 == 0:
                logger.debug(f"Traitement match {i}/{len(all_matches)}")

            try:
                features = build_feature_vector(
                    home_team_id=match.home_team_id,
                    away_team_id=match.away_team_id,
                    reference_date=match.match_date,
                    session=session,
                    league_id=match.league_id,
                )
                label = LABEL_MAP[match.result]
                X_rows.append(features)
                y_labels.append(label)
            except Exception as e:
                logger.warning(f"Match {match.fixture_id} ignoré : {e}")
                skipped += 1

    logger.info(
        f"Dataset prêt : {len(X_rows)} exemples, {skipped} ignorés. "
        f"Distribution : {pd.Series(y_labels).value_counts().to_dict()}"
    )
    return np.array(X_rows, dtype=np.float32), np.array(y_labels, dtype=np.int32)
