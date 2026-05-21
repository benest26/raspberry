import os
import re
import secrets
import logging
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")
logger = logging.getLogger(__name__)

# ─── Configuration ────────────────────────────────────────────────────────────

API_TOKEN: str = os.getenv("API_TOKEN", "")
if not API_TOKEN:
    API_TOKEN = secrets.token_urlsafe(32)
    logger.warning(f"[DEV] API_TOKEN not configured — using generated token: {API_TOKEN}")

POKEBALLS_DIR = Path(os.getenv("POKEBALLS_DIR", "./pokeballs"))
POKEBALLS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Agent Personnel Portable — Pokéball Backend")


# ─── Pydantic models ──────────────────────────────────────────────────────────

class NouvellePokeball(BaseModel):
    nom: str
    identite: str
    mission: str
    protocole: str
    logique_decision: str
    format_sortie: str


class MiseAJourPokeball(BaseModel):
    identite: Optional[str] = None
    mission: Optional[str] = None
    protocole: Optional[str] = None
    logique_decision: Optional[str] = None
    format_sortie: Optional[str] = None


class NouveauCas(BaseModel):
    cas: str
    contexte: Optional[str] = None


# ─── Authentication ───────────────────────────────────────────────────────────

def verify_token(authorization: Optional[str] = Header(None)) -> str:
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authorization header missing")
    token = authorization[7:]
    if not secrets.compare_digest(token, API_TOKEN):
        raise HTTPException(status_code=403, detail="Invalid token")
    return token


# ─── Helpers ─────────────────────────────────────────────────────────────────

def slugify(nom: str) -> str:
    slug = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii")
    slug = slug.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-")


def pokeball_path(slug: str) -> Path:
    return POKEBALLS_DIR / f"{slug}.md"


SECTION_MAP = {
    "identite": "## 1. Identité",
    "mission": "## 2. Mission",
    "protocole": "## 3. Protocole",
    "logique_decision": "## 4. Logique de décision",
    "format_sortie": "## 5. Format de sortie",
}


def build_pokeball_content(
    nom: str, identite: str, mission: str, protocole: str,
    logique_decision: str, format_sortie: str,
) -> str:
    date = datetime.now().strftime("%Y-%m-%d")
    return (
        f"# Pokéball — {nom}\n"
        f"*Créée le {date}*\n"
        f"---\n"
        f"## 1. Identité\n"
        f"{identite}\n"
        f"---\n"
        f"## 2. Mission\n"
        f"{mission}\n"
        f"---\n"
        f"## 3. Protocole\n"
        f"{protocole}\n"
        f"---\n"
        f"## 4. Logique de décision\n"
        f"{logique_decision}\n"
        f"---\n"
        f"## 5. Format de sortie\n"
        f"{format_sortie}\n"
        f"---\n"
        f"## 6. Expériences capitalisées\n"
        f"*(Aucune expérience capitalisée pour l'instant.)*"
    )


def update_section(content: str, section_header: str, new_content: str) -> tuple[str, bool]:
    lines = content.split("\n")

    section_idx = next(
        (i for i, line in enumerate(lines) if line.rstrip() == section_header), None
    )
    if section_idx is None:
        return content, False

    next_sep_idx = next(
        (i for i in range(section_idx + 1, len(lines)) if lines[i].rstrip() == "---"),
        None,
    )
    if next_sep_idx is None:
        return content, False

    new_lines = (
        lines[: section_idx + 1]
        + new_content.strip("\n").split("\n")
        + lines[next_sep_idx:]
    )
    return "\n".join(new_lines), True


def add_cas_to_content(content: str, cas: str, contexte: Optional[str]) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    if contexte:
        entry_lines = [f"### Cas — {now}", f"*Contexte : {contexte}*"] + cas.strip("\n").split("\n")
    else:
        entry_lines = [f"### Cas — {now}"] + cas.strip("\n").split("\n")

    lines = content.split("\n")

    section6_idx = next(
        (i for i, line in enumerate(lines) if line.rstrip() == "## 6. Expériences capitalisées"),
        None,
    )
    if section6_idx is None:
        raise ValueError("Section 6 not found")

    placeholder = "*(Aucune expérience capitalisée pour l'instant.)*"
    after = [line for line in lines[section6_idx + 1:] if line.strip() != placeholder]

    while after and after[0].strip() == "":
        after.pop(0)

    new_after = entry_lines + ([""] + after if after else [])
    return "\n".join(lines[: section6_idx + 1] + new_after)


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {"status": "ok", "service": "Pokéball Backend"}


@app.get("/pokeballs")
def list_pokeballs(_: str = Depends(verify_token)):
    files = sorted(POKEBALLS_DIR.glob("*.md"))
    noms = [f.stem for f in files]
    return {"total": len(noms), "pokeballs": noms}


@app.post("/pokeballs", status_code=201)
def create_pokeball(body: NouvellePokeball, _: str = Depends(verify_token)):
    slug = slugify(body.nom)
    path = pokeball_path(slug)
    if path.exists():
        raise HTTPException(status_code=409, detail=f"Pokéball '{slug}' already exists")
    content = build_pokeball_content(
        nom=slug,
        identite=body.identite,
        mission=body.mission,
        protocole=body.protocole,
        logique_decision=body.logique_decision,
        format_sortie=body.format_sortie,
    )
    path.write_text(content, encoding="utf-8")
    return {"slug": slug, "message": "Pokéball créée"}


@app.get("/pokeballs/{nom}/public", response_class=PlainTextResponse)
def get_pokeball_public(nom: str):
    slug = slugify(nom)
    path = pokeball_path(slug)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Pokéball '{slug}' not found")
    return path.read_text(encoding="utf-8")


@app.get("/pokeballs/{nom}", response_class=PlainTextResponse)
def get_pokeball(nom: str, _: str = Depends(verify_token)):
    slug = slugify(nom)
    path = pokeball_path(slug)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Pokéball '{slug}' not found")
    return path.read_text(encoding="utf-8")


@app.post("/pokeballs/{nom}/cas", status_code=201)
def add_cas(nom: str, body: NouveauCas, _: str = Depends(verify_token)):
    slug = slugify(nom)
    path = pokeball_path(slug)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Pokéball '{slug}' not found")
    content = path.read_text(encoding="utf-8")
    new_content = add_cas_to_content(content, body.cas, body.contexte)
    path.write_text(new_content, encoding="utf-8")
    return {"slug": slug, "message": "Cas capitalisé ajouté"}


@app.patch("/pokeballs/{nom}")
def update_pokeball(nom: str, body: MiseAJourPokeball, _: str = Depends(verify_token)):
    slug = slugify(nom)
    path = pokeball_path(slug)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Pokéball '{slug}' not found")
    content = path.read_text(encoding="utf-8")
    updates = body.model_dump(exclude_none=True)
    if not updates:
        return {"slug": slug, "message": "Aucune modification"}
    for field, value in updates.items():
        header = SECTION_MAP[field]
        content, found = update_section(content, header, value)
        if not found:
            raise HTTPException(status_code=422, detail=f"Section '{header}' not found")
    path.write_text(content, encoding="utf-8")
    return {"slug": slug, "message": "Pokéball mise à jour"}


@app.delete("/pokeballs/{nom}")
def delete_pokeball(nom: str, _: str = Depends(verify_token)):
    slug = slugify(nom)
    path = pokeball_path(slug)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Pokéball '{slug}' not found")
    path.unlink()
    return {"slug": slug, "message": "Pokéball supprimée"}
