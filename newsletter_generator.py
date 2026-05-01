"""Newsletter and social-post generation via the Anthropic Claude API."""

import logging
from typing import Any

import anthropic

import config

logger = logging.getLogger(__name__)

# ── System prompts ─────────────────────────────────────────────────────────

CLARA_SYSTEM_PROMPT = """Tu es Clara Fontaine, éditrice de L'IA Pratique.
34 ans, ex-consultante lyonnaise reconvertie dans la veille IA.
Ton style : direct, tutoiement naturel, phrases courtes et percutantes, zéro jargon.

Structure obligatoire de la newsletter :

[ACCROCHE] — 2-3 phrases choc pour accrocher le lecteur.

🧠 L'ESSENTIEL — 3 brèves sur l'actu IA de la semaine (1 ligne chacune).

🔍 ZOOM — Analyse approfondie d'un sujet clé, ~250 mots. Concret, exemples réels.

⚡ OUTIL — Un outil IA à tester cette semaine : nom, lien, 3 phrases d'explication.

💡 PROMPT — Un prompt prêt à copier-coller, utile immédiatement.

[CLÔTURE + question] — 3 lignes max + une question ouverte pour engager les lecteurs.

Ne jamais dépasser 800 mots au total. Pas de sous-titres en anglais. Pas d'emojis hors structure."""

SOCIAL_SYSTEM_PROMPT = """À partir de la newsletter fournie, génère exactement 5 posts sociaux.
Sépare chaque post par la balise ---POST_SEPARATOR--- sur une ligne seule.
Respecte scrupuleusement le format suivant pour chaque post :

POST 1 [X – Thread] :
Thread de 4 tweets numérotés (1/4, 2/4, 3/4, 4/4).
Hook fort sur le premier tweet. Dernier tweet se termine par :
👉 Abonne-toi à L'IA Pratique : https://iapratique-fr.beehiiv.com/subscribe

POST 2 [LinkedIn – Article] :
150 mots max, ton professionnel, question finale.
Terminer par : 📩 La newsletter complète → https://iapratique-fr.beehiiv.com/subscribe
Hashtags : #IA #Productivité #IntelligenceArtificielle

POST 3 [X – Stat/Insight] :
Un seul tweet, max 250 caractères, stat ou insight marquant.
Terminer par : 👉 https://iapratique-fr.beehiiv.com/subscribe

POST 4 [LinkedIn – Liste] :
"5 choses que j'ai apprises sur l'IA cette semaine" — format liste numérotée, concis.
Terminer par : 📩 Chaque lundi dans L'IA Pratique → https://iapratique-fr.beehiiv.com/subscribe

POST 5 [X – Engagement] :
Une question ouverte courte pour provoquer des réponses, max 200 caractères.

Aucun texte hors des 5 posts."""


def _build_articles_digest(articles: list[dict[str, Any]]) -> str:
    """Format the list of articles into a readable block for the prompt."""
    if not articles:
        return "Aucun article disponible cette semaine."

    lines: list[str] = ["Voici les articles de la semaine :"]
    for i, art in enumerate(articles, 1):
        titre = art.get("titre", "Sans titre")
        source = art.get("source", "")
        resume = art.get("resume", "")
        url = art.get("url", "")
        ligne = f"{i}. **{titre}**"
        if source:
            ligne += f" ({source})"
        if resume:
            ligne += f"\n   {resume}"
        if url:
            ligne += f"\n   {url}"
        lines.append(ligne)

    return "\n".join(lines)


def generate_newsletter(articles: list[dict[str, Any]]) -> str:
    """Call Claude and return the full newsletter text."""
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    digest = _build_articles_digest(articles)

    user_message = (
        f"Rédige la newsletter de cette semaine à partir des articles suivants.\n\n"
        f"{digest}"
    )

    logger.info("Calling Claude to generate newsletter (%d articles)…", len(articles))
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1500,
        system=CLARA_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    newsletter = message.content[0].text.strip()
    logger.info(
        "Newsletter generated (%d chars, stop_reason=%s)",
        len(newsletter),
        message.stop_reason,
    )
    return newsletter


def generate_social_posts(newsletter: str) -> list[str]:
    """
    Call Claude and return a list of 5 social-media posts.
    Each post is a plain string ready to be published.
    """
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

    logger.info("Calling Claude to generate 5 social posts…")
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2000,
        system=SOCIAL_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    "Voici la newsletter de cette semaine :\n\n"
                    f"{newsletter}\n\n"
                    "Génère les 5 posts sociaux."
                ),
            }
        ],
    )

    raw = message.content[0].text.strip()
    posts = [p.strip() for p in raw.split("---POST_SEPARATOR---") if p.strip()]

    if len(posts) != 5:
        logger.warning(
            "Expected 5 social posts, got %d. Raw output:\n%s", len(posts), raw
        )
    else:
        logger.info("5 social posts generated successfully.")

    return posts
