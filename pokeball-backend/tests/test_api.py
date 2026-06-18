import pytest
from fastapi.testclient import TestClient

import main

TEST_TOKEN = "test-token-secure-12345"
AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}
BAD_AUTH = {"Authorization": "Bearer wrong-token"}

SAMPLE_CONTENT = """\
# Pokéball — test-ball
*Créée le 2026-05-21*
---
## 1. Identité
Test identity content
---
## 2. Mission
Test mission content
---
## 3. Protocole
Test protocole content
---
## 4. Logique de décision
Test logique content
---
## 5. Format de sortie
Test format content
---
## 6. Expériences capitalisées
*(Aucune expérience capitalisée pour l'instant.)*"""


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "API_TOKEN", TEST_TOKEN)
    monkeypatch.setattr(main, "POKEBALLS_DIR", tmp_path)
    return TestClient(main.app)


@pytest.fixture
def client_with_ball(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "API_TOKEN", TEST_TOKEN)
    monkeypatch.setattr(main, "POKEBALLS_DIR", tmp_path)
    (tmp_path / "test-ball.md").write_text(SAMPLE_CONTENT, encoding="utf-8")
    return TestClient(main.app), tmp_path


# ── Test 1 ────────────────────────────────────────────────────────────────────
def test_root(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# ── Test 2 ────────────────────────────────────────────────────────────────────
def test_list_no_token(client):
    r = client.get("/pokeballs")
    assert r.status_code == 401


# ── Test 3 ────────────────────────────────────────────────────────────────────
def test_list_bad_token(client):
    r = client.get("/pokeballs", headers=BAD_AUTH)
    assert r.status_code == 403


# ── Test 4 ────────────────────────────────────────────────────────────────────
def test_list_ok(client):
    r = client.get("/pokeballs", headers=AUTH)
    assert r.status_code == 200
    data = r.json()
    assert "pokeballs" in data
    assert "total" in data


# ── Test 5 ────────────────────────────────────────────────────────────────────
def test_create_pokeball(client, tmp_path):
    body = {
        "nom": "Test Création Ball",
        "identite": "Agent test",
        "mission": "Tester",
        "protocole": "Étape 1, Étape 2",
        "logique_decision": "Si OK → valide",
        "format_sortie": "RÉSULTAT : [OK/KO]",
    }
    r = client.post("/pokeballs", json=body, headers=AUTH)
    assert r.status_code == 201
    slug = r.json()["slug"]
    assert slug == "test-creation-ball"
    assert (tmp_path / f"{slug}.md").exists()


# ── Test 6 ────────────────────────────────────────────────────────────────────
def test_create_duplicate(client):
    body = {
        "nom": "Dupe Ball",
        "identite": "i",
        "mission": "m",
        "protocole": "p",
        "logique_decision": "l",
        "format_sortie": "f",
    }
    client.post("/pokeballs", json=body, headers=AUTH)
    r = client.post("/pokeballs", json=body, headers=AUTH)
    assert r.status_code == 409


# ── Test 7 ────────────────────────────────────────────────────────────────────
def test_get_pokeball(client_with_ball):
    c, _ = client_with_ball
    r = c.get("/pokeballs/test-ball", headers=AUTH)
    assert r.status_code == 200
    assert "# Pokéball" in r.text


# ── Test 8 ────────────────────────────────────────────────────────────────────
def test_get_public_no_token(client_with_ball):
    c, _ = client_with_ball
    r = c.get("/pokeballs/test-ball/public")
    assert r.status_code == 200
    assert "# Pokéball" in r.text


# ── Test 9 ────────────────────────────────────────────────────────────────────
def test_get_not_found(client):
    r = client.get("/pokeballs/inexistant", headers=AUTH)
    assert r.status_code == 404


# ── Test 10 ───────────────────────────────────────────────────────────────────
def test_add_cas(client_with_ball):
    c, tmp_path = client_with_ball
    body = {
        "cas": "Type d'écart : Soudeur non qualifié\nLeçon apprise : Vérifier les habilitations en amont",
    }
    r = c.post("/pokeballs/test-ball/cas", json=body, headers=AUTH)
    assert r.status_code == 201
    content = (tmp_path / "test-ball.md").read_text(encoding="utf-8")
    assert "### Cas —" in content
    assert "Vérifier les habilitations en amont" in content
    assert "*(Aucune expérience capitalisée pour l'instant.)*" not in content


# ── Test 11 ───────────────────────────────────────────────────────────────────
def test_add_cas_with_contexte(client_with_ball):
    c, tmp_path = client_with_ball
    body = {"cas": "Contenu du cas", "contexte": "Chantier DN100"}
    r = c.post("/pokeballs/test-ball/cas", json=body, headers=AUTH)
    assert r.status_code == 201
    content = (tmp_path / "test-ball.md").read_text(encoding="utf-8")
    assert "*Contexte : Chantier DN100*" in content


# ── Test 12 ───────────────────────────────────────────────────────────────────
def test_patch_pokeball(client_with_ball):
    c, tmp_path = client_with_ball
    r = c.patch(
        "/pokeballs/test-ball",
        json={"identite": "Identité mise à jour"},
        headers=AUTH,
    )
    assert r.status_code == 200
    content = (tmp_path / "test-ball.md").read_text(encoding="utf-8")
    assert "Identité mise à jour" in content
    assert "Test identity content" not in content


# ── Test 13 ───────────────────────────────────────────────────────────────────
def test_delete_pokeball(client_with_ball):
    c, tmp_path = client_with_ball
    r = c.delete("/pokeballs/test-ball", headers=AUTH)
    assert r.status_code == 200
    assert not (tmp_path / "test-ball.md").exists()


# ── Test 14 ───────────────────────────────────────────────────────────────────
def test_delete_not_found(client):
    r = client.delete("/pokeballs/inexistant", headers=AUTH)
    assert r.status_code == 404
