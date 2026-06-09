"""
Schémas Pydantic pour la validation des entrées/sorties de l'API.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class PredictRequest(BaseModel):
    """Corps de la requête POST /predict."""

    home_team_id: int = Field(
        ...,
        description="Identifiant API-Football de l'équipe à domicile",
        example=33,
    )
    away_team_id: int = Field(
        ...,
        description="Identifiant API-Football de l'équipe à l'extérieur",
        example=40,
    )
    league_id: int | None = Field(
        None,
        description="Identifiant de la ligue (optionnel, pour contexte)",
        example=39,
    )
    season: int | None = Field(
        None,
        description="Année de la saison (optionnel, défaut : saison courante)",
        example=2024,
    )
    match_date: datetime | None = Field(
        None,
        description="Date du match en UTC (optionnel, défaut : maintenant)",
    )

    @field_validator("home_team_id", "away_team_id")
    @classmethod
    def team_id_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("L'identifiant d'équipe doit être un entier positif")
        return v

    @field_validator("away_team_id")
    @classmethod
    def teams_different(cls, v: int, info) -> int:
        if "home_team_id" in info.data and v == info.data["home_team_id"]:
            raise ValueError("L'équipe à domicile et l'équipe extérieure doivent être différentes")
        return v


class PredictResponse(BaseModel):
    """Réponse de l'endpoint POST /predict."""

    homeWin: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Probabilité de victoire de l'équipe à domicile",
        example=0.4812,
    )
    draw: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Probabilité de match nul",
        example=0.2631,
    )
    awayWin: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Probabilité de victoire de l'équipe extérieure",
        example=0.2557,
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Indice de confiance de la prédiction (0=incertain, 1=très confiant)",
        example=0.2218,
    )
    home_team_id: int = Field(..., description="ID de l'équipe à domicile")
    away_team_id: int = Field(..., description="ID de l'équipe à l'extérieur")
    predicted_at: datetime = Field(..., description="Horodatage UTC de la prédiction")


class HealthResponse(BaseModel):
    """Réponse de l'endpoint GET /health."""
    status: str
    model_loaded: bool
    db_connected: bool
    version: str


class RetrainResponse(BaseModel):
    """Réponse de l'endpoint POST /retrain."""
    status: str
    message: str
    started_at: datetime
