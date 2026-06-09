"""
Entraînement du modèle XGBoost pour la prédiction de résultats de matchs.
Sortie : probabilités pour victoire domicile, nul, victoire extérieur.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
from loguru import logger
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.preprocessing import label_binarize
from xgboost import XGBClassifier

from data.preprocess import FEATURE_NAMES, build_training_dataset

# Dossier de sauvegarde des artefacts (modèle + métadonnées)
MODEL_DIR = Path(os.getenv("MODEL_DIR", "model/artifacts"))
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# Hyperparamètres XGBoost optimisés pour la prédiction football
XGBOOST_PARAMS = {
    "n_estimators": 400,
    "max_depth": 5,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "min_child_weight": 10,
    "gamma": 0.1,
    "reg_alpha": 0.1,
    "reg_lambda": 1.0,
    "objective": "multi:softprob",   # sortie probabiliste pour 3 classes
    "num_class": 3,
    "eval_metric": "mlogloss",
    "use_label_encoder": False,
    "random_state": 42,
    "n_jobs": -1,
}


def train_model(
    X: np.ndarray,
    y: np.ndarray,
    version: str | None = None,
) -> tuple[XGBClassifier, dict]:
    """
    Entraîne le modèle XGBoost et retourne le modèle + les métriques.
    Effectue une validation croisée 5-fold pour estimer la performance réelle.
    """
    if version is None:
        version = datetime.utcnow().strftime("%Y%m%d_%H%M%S")

    logger.info(f"Démarrage entraînement v{version} — {X.shape[0]} exemples, {X.shape[1]} features")

    # Validation croisée stratifiée pour garder la distribution des classes
    model = XGBClassifier(**XGBOOST_PARAMS)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    logger.info("Validation croisée 5-fold en cours...")
    cv_scores = cross_val_score(model, X, y, cv=cv, scoring="accuracy", n_jobs=-1)
    cv_logloss = cross_val_score(model, X, y, cv=cv, scoring="neg_log_loss", n_jobs=-1)

    logger.info(
        f"CV Accuracy : {cv_scores.mean():.4f} ± {cv_scores.std():.4f} | "
        f"CV LogLoss : {-cv_logloss.mean():.4f} ± {cv_logloss.std():.4f}"
    )

    # Entraînement final sur tout le dataset
    logger.info("Entraînement final sur l'ensemble du dataset...")
    model.fit(
        X, y,
        eval_set=[(X, y)],
        verbose=False,
    )

    # Calcul de l'importance des features
    importances = dict(zip(FEATURE_NAMES, model.feature_importances_.tolist()))
    top_features = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:5]
    logger.info(f"Top 5 features : {top_features}")

    # Distribution des classes dans les prédictions
    y_pred = model.predict(X)
    train_accuracy = float(np.mean(y_pred == y))

    metrics = {
        "version": version,
        "n_samples": int(X.shape[0]),
        "n_features": int(X.shape[1]),
        "cv_accuracy_mean": float(cv_scores.mean()),
        "cv_accuracy_std": float(cv_scores.std()),
        "cv_logloss_mean": float(-cv_logloss.mean()),
        "cv_logloss_std": float(cv_logloss.std()),
        "train_accuracy": train_accuracy,
        "feature_importances": importances,
        "class_distribution": {
            "away_win": int(np.sum(y == 0)),
            "draw": int(np.sum(y == 1)),
            "home_win": int(np.sum(y == 2)),
        },
        "trained_at": datetime.utcnow().isoformat(),
    }

    return model, metrics


def save_model(model: XGBClassifier, metrics: dict) -> Path:
    """
    Sauvegarde le modèle et ses métriques, puis met à jour le lien symbolique 'latest'.
    """
    version = metrics["version"]
    model_path = MODEL_DIR / f"xgboost_{version}.joblib"
    metrics_path = MODEL_DIR / f"xgboost_{version}_metrics.json"
    latest_path = MODEL_DIR / "latest.joblib"

    # Sauvegarde du modèle
    joblib.dump(model, model_path)
    logger.info(f"Modèle sauvegardé : {model_path}")

    # Sauvegarde des métriques
    import json
    with open(metrics_path, "w") as f:
        json.dump(metrics, f, indent=2)

    # Mise à jour du pointeur vers la dernière version
    if latest_path.exists() or latest_path.is_symlink():
        latest_path.unlink()
    latest_path.symlink_to(model_path.name)
    logger.info(f"Lien 'latest' mis à jour → {model_path.name}")

    return model_path


def load_latest_model() -> XGBClassifier:
    """Charge le dernier modèle entraîné depuis le dossier des artefacts."""
    latest_path = MODEL_DIR / "latest.joblib"
    if not latest_path.exists():
        raise FileNotFoundError(
            f"Aucun modèle trouvé dans {MODEL_DIR}. "
            "Lancez d'abord l'entraînement avec : python -m model.train"
        )
    model = joblib.load(latest_path)
    logger.info(f"Modèle chargé depuis {latest_path.resolve()}")
    return model


def run_training_pipeline() -> None:
    """Pipeline complet : chargement des données, entraînement et sauvegarde."""
    min_matches = int(os.getenv("MIN_MATCHES_FOR_TRAINING", "500"))

    # Construction du dataset depuis la base de données
    X, y = build_training_dataset()

    if len(X) < min_matches:
        logger.warning(
            f"Seulement {len(X)} matchs disponibles (minimum requis : {min_matches}). "
            "Collectez plus de données avant d'entraîner."
        )
        return

    # Entraînement et sauvegarde
    model, metrics = train_model(X, y)
    save_model(model, metrics)

    logger.info(
        f"Pipeline terminé — Accuracy CV : {metrics['cv_accuracy_mean']:.4f} | "
        f"Version : {metrics['version']}"
    )


if __name__ == "__main__":
    run_training_pipeline()
