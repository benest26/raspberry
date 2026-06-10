"""
Collecteur de données via l'API-Football (apisports.io).
Tier gratuit : 100 requêtes / jour — on optimise en mettant en cache.
"""

import os
import time
from datetime import datetime, timezone
from typing import Any

import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from data.database import Match, Team, db_session, init_db

# ── Configuration API ─────────────────────────────────────────────────────────

API_HOST = os.getenv("API_FOOTBALL_HOST", "v3.football.api-sports.io")
API_KEY = os.environ["API_FOOTBALL_KEY"]
BASE_URL = f"https://{API_HOST}"

# Délai entre requêtes pour respecter les limites de l'API gratuite
REQUEST_DELAY_SECONDS = 1.2


class APIFootballClient:
    """Client HTTP pour l'API-Football avec gestion des erreurs et retry."""

    def __init__(self):
        self.headers = {
            "x-apisports-key": API_KEY,
            "x-apisports-host": API_HOST,
        }
        self.client = httpx.Client(headers=self.headers, timeout=30.0)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def get(self, endpoint: str, params: dict[str, Any] | None = None) -> dict:
        """Effectue une requête GET avec retry automatique en cas d'erreur."""
        url = f"{BASE_URL}/{endpoint}"
        logger.debug(f"GET {url} | params={params}")
        response = self.client.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        # Pause pour ne pas dépasser les limites de débit
        time.sleep(REQUEST_DELAY_SECONDS)
        return data

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


# ── Fonctions de collecte ─────────────────────────────────────────────────────

def fetch_and_store_teams(client: APIFootballClient, league_id: int, season: int) -> None:
    """Récupère et sauvegarde les équipes d'une ligue pour une saison donnée."""
    data = client.get("teams", {"league": league_id, "season": season})
    teams = data.get("response", [])
    logger.info(f"Ligue {league_id}/{season} : {len(teams)} équipes récupérées")

    with db_session() as session:
        for entry in teams:
            t = entry["team"]
            existing = session.query(Team).filter_by(api_id=t["id"]).first()
            if existing is None:
                session.add(Team(
                    api_id=t["id"],
                    name=t["name"],
                    country=t.get("country", ""),
                    logo_url=t.get("logo", ""),
                ))
    logger.info("Équipes sauvegardées en base")


def fetch_fixtures_for_season(
    client: APIFootballClient, league_id: int, season: int
) -> list[dict]:
    """Récupère tous les matchs terminés d'une ligue pour une saison."""
    data = client.get("fixtures", {
        "league": league_id,
        "season": season,
        "status": "FT",   # uniquement les matchs terminés (Full Time)
    })
    fixtures = data.get("response", [])
    logger.info(f"Ligue {league_id}/{season} : {len(fixtures)} matchs récupérés")
    return fixtures


def fetch_fixture_statistics(client: APIFootballClient, fixture_id: int) -> dict:
    """Récupère les statistiques détaillées d'un match (tirs, possession, etc.)."""
    data = client.get("fixtures/statistics", {"fixture": fixture_id})
    stats_list = data.get("response", [])

    # L'API retourne une liste de stats par équipe — on les indexe par équipe
    stats_by_team: dict[int, dict] = {}
    for team_stats in stats_list:
        team_id = team_stats["team"]["id"]
        stats_by_team[team_id] = {
            item["type"]: item["value"]
            for item in team_stats.get("statistics", [])
        }
    return stats_by_team


def _safe_int(value) -> int | None:
    """Convertit une valeur en entier, retourne None si impossible."""
    try:
        return int(value) if value is not None else None
    except (ValueError, TypeError):
        return None


def _safe_float(value) -> float | None:
    """Convertit une valeur (ex: '54%') en flottant, retourne None si impossible."""
    try:
        if value is None:
            return None
        if isinstance(value, str) and "%" in value:
            return float(value.replace("%", ""))
        return float(value)
    except (ValueError, TypeError):
        return None


def _determine_result(home_goals: int | None, away_goals: int | None) -> str | None:
    """Calcule le résultat : H (domicile), D (nul), A (extérieur)."""
    if home_goals is None or away_goals is None:
        return None
    if home_goals > away_goals:
        return "H"
    if home_goals == away_goals:
        return "D"
    return "A"


def store_fixture(
    fixture: dict, stats_by_team: dict[int, dict] | None = None
) -> bool:
    """
    Sauvegarde un match en base de données.
    Retourne True si le match est nouveau, False s'il existait déjà.
    """
    f = fixture["fixture"]
    league = fixture["league"]
    teams = fixture["teams"]
    goals = fixture["goals"]

    fixture_id = f["id"]
    home_id = teams["home"]["id"]
    away_id = teams["away"]["id"]
    home_goals = goals.get("home")
    away_goals = goals.get("away")

    # Extraction des statistiques si disponibles
    home_stats = (stats_by_team or {}).get(home_id, {})
    away_stats = (stats_by_team or {}).get(away_id, {})

    with db_session() as session:
        existing = session.query(Match).filter_by(fixture_id=fixture_id).first()
        if existing is not None:
            return False

        # Conversion de la date ISO en objet datetime
        match_date = datetime.fromisoformat(f["date"].replace("Z", "+00:00"))
        match_date = match_date.astimezone(timezone.utc).replace(tzinfo=None)

        session.add(Match(
            fixture_id=fixture_id,
            league_id=league["id"],
            season=league["season"],
            match_date=match_date,
            home_team_id=home_id,
            away_team_id=away_id,
            home_team_name=teams["home"]["name"],
            away_team_name=teams["away"]["name"],
            home_goals=_safe_int(home_goals),
            away_goals=_safe_int(away_goals),
            result=_determine_result(_safe_int(home_goals), _safe_int(away_goals)),
            home_shots=_safe_int(home_stats.get("Total Shots")),
            away_shots=_safe_int(away_stats.get("Total Shots")),
            home_shots_on_target=_safe_int(home_stats.get("Shots on Goal")),
            away_shots_on_target=_safe_int(away_stats.get("Shots on Goal")),
            home_possession=_safe_float(home_stats.get("Ball Possession")),
            away_possession=_safe_float(away_stats.get("Ball Possession")),
            home_corners=_safe_int(home_stats.get("Corner Kicks")),
            away_corners=_safe_int(away_stats.get("Corner Kicks")),
            home_fouls=_safe_int(home_stats.get("Fouls")),
            away_fouls=_safe_int(away_stats.get("Fouls")),
            home_yellow_cards=_safe_int(home_stats.get("Yellow Cards")),
            away_yellow_cards=_safe_int(away_stats.get("Yellow Cards")),
        ))
    return True


def collect_season_data(
    league_id: int,
    season: int,
    fetch_stats: bool = True,
    stats_sample_size: int = 50,
) -> None:
    """
    Pipeline complet : récupère et stocke tous les matchs d'une ligue/saison.
    fetch_stats=True collecte aussi les statistiques détaillées (coûte des requêtes).
    stats_sample_size limite le nombre de matchs avec stats (économise le quota journalier).
    """
    init_db()

    with APIFootballClient() as client:
        fetch_and_store_teams(client, league_id, season)
        fixtures = fetch_fixtures_for_season(client, league_id, season)

        nouveaux = 0
        stats_fetches = 0

        for fixture in fixtures:
            stats_by_team = None

            # On récupère les stats uniquement pour les N premiers matchs nouveaux
            if fetch_stats and stats_fetches < stats_sample_size:
                try:
                    fixture_id = fixture["fixture"]["id"]
                    stats_by_team = fetch_fixture_statistics(client, fixture_id)
                    stats_fetches += 1
                except Exception as e:
                    logger.warning(f"Erreur stats fixture {fixture_id}: {e}")

            if store_fixture(fixture, stats_by_team):
                nouveaux += 1

        logger.info(
            f"Ligue {league_id}/{season} : {nouveaux} nouveaux matchs stockés "
            f"({stats_fetches} avec statistiques détaillées)"
        )


if __name__ == "__main__":
    # Collecte de données pour les ligues configurées
    league_ids = [
        int(x) for x in os.getenv("LEAGUE_IDS", "39").split(",")
    ]
    season = int(os.getenv("CURRENT_SEASON", "2024"))

    for lid in league_ids:
        logger.info(f"=== Collecte ligue {lid}, saison {season} ===")
        collect_season_data(lid, season)
