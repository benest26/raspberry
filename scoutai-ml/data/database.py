"""
Modèles SQLAlchemy et gestion de la connexion PostgreSQL.
Stocke les équipes, les matchs historiques et les prédictions.
"""

import os
from datetime import datetime
from contextlib import contextmanager

from sqlalchemy import (
    create_engine, Column, Integer, Float, String,
    DateTime, UniqueConstraint, Index,
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session

Base = declarative_base()


class Team(Base):
    """Équipe de football avec son identifiant API-Football."""
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True, autoincrement=True)
    api_id = Column(Integer, unique=True, nullable=False)   # ID API-Football
    name = Column(String(120), nullable=False)
    country = Column(String(60))
    logo_url = Column(String(255))
    created_at = Column(DateTime, default=datetime.utcnow)


class Match(Base):
    """
    Match joué avec statistiques complètes.
    result : 'H' = victoire domicile, 'D' = match nul, 'A' = victoire extérieur.
    """
    __tablename__ = "matches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    fixture_id = Column(Integer, unique=True, nullable=False)   # ID API-Football
    league_id = Column(Integer, nullable=False)
    season = Column(Integer, nullable=False)
    match_date = Column(DateTime, nullable=False)

    # Identifiants des équipes (clé étrangère logique vers teams.api_id)
    home_team_id = Column(Integer, nullable=False)
    away_team_id = Column(Integer, nullable=False)
    home_team_name = Column(String(120))
    away_team_name = Column(String(120))

    # Résultat final
    home_goals = Column(Integer)
    away_goals = Column(Integer)
    result = Column(String(1))      # H / D / A — NULL si match non joué

    # Statistiques de jeu (NULL si non disponibles)
    home_shots = Column(Integer)
    away_shots = Column(Integer)
    home_shots_on_target = Column(Integer)
    away_shots_on_target = Column(Integer)
    home_possession = Column(Float)     # pourcentage (0-100)
    away_possession = Column(Float)
    home_corners = Column(Integer)
    away_corners = Column(Integer)
    home_fouls = Column(Integer)
    away_fouls = Column(Integer)
    home_yellow_cards = Column(Integer)
    away_yellow_cards = Column(Integer)

    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_matches_home_team", "home_team_id"),
        Index("ix_matches_away_team", "away_team_id"),
        Index("ix_matches_date", "match_date"),
        Index("ix_matches_league_season", "league_id", "season"),
    )


class Prediction(Base):
    """Prédiction enregistrée pour traçabilité et analyse des performances."""
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    home_team_id = Column(Integer, nullable=False)
    away_team_id = Column(Integer, nullable=False)
    league_id = Column(Integer)
    season = Column(Integer)

    # Probabilités sorties du modèle (somme = 1.0)
    home_win_prob = Column(Float, nullable=False)
    draw_prob = Column(Float, nullable=False)
    away_win_prob = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)   # max(probs) normalisé

    model_version = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_predictions_teams", "home_team_id", "away_team_id"),
    )


# ── Moteur et sessions ────────────────────────────────────────────────────────

def build_engine():
    """Crée le moteur SQLAlchemy depuis la variable d'environnement DATABASE_URL."""
    url = os.environ["DATABASE_URL"]
    return create_engine(
        url,
        pool_pre_ping=True,     # vérifie la connexion avant utilisation
        pool_size=5,
        max_overflow=10,
    )


_engine = None
_SessionFactory = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def get_session_factory():
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _SessionFactory


@contextmanager
def db_session() -> Session:
    """Gestionnaire de contexte pour une session avec commit/rollback automatique."""
    factory = get_session_factory()
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Crée toutes les tables si elles n'existent pas encore."""
    Base.metadata.create_all(get_engine())
