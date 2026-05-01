# L'IA Pratique – Newsletter Automation Pipeline

Pipeline Python qui, chaque **lundi à 07h00 (Europe/Paris)** :

1. Lit les articles depuis **Google Sheets**
2. Rédige la newsletter avec **Claude (Anthropic)**
3. Sauvegarde la newsletter dans la colonne **H** du sheet
4. Envoie la newsletter par **email Gmail**
5. Génère 5 posts sociaux et les publie dans **Buffer**

---

## Structure du projet

```
raspberry/
├── main.py                  # Orchestration + APScheduler
├── config.py                # Chargement des variables d'env
├── sheets_client.py         # Lecture / écriture Google Sheets
├── newsletter_generator.py  # Génération newsletter & posts via Claude
├── email_sender.py          # Envoi Gmail (SMTP + App Password)
├── social_publisher.py      # Publication Buffer
├── requirements.txt
├── .env.example             # Template des variables d'environnement
└── credentials/
    └── service_account.json # Clé de service Google (à créer manuellement)
```

---

## Prérequis

- Python **3.11+**
- Un compte **Google Cloud** avec l'API Sheets activée
- Un **App Password** Gmail (2FA requis)
- Un token d'accès **Buffer**
- Une clé API **Anthropic**

---

## Installation

### 1. Cloner le repo et créer l'environnement virtuel

```bash
git clone <repo-url>
cd raspberry
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configurer les variables d'environnement

```bash
cp .env.example .env
# Éditez .env avec vos vraies valeurs
```

Variables obligatoires :

| Variable | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Clé API Anthropic (console.anthropic.com) |
| `GMAIL_APP_PASSWORD` | App Password Gmail (16 caractères) |
| `BUFFER_ACCESS_TOKEN` | Token Buffer (buffer.com/developers) |
| `BUFFER_PROFILE_IDS` | IDs des profils Buffer séparés par des virgules |

### 3. Service Account Google

1. Ouvrir [Google Cloud Console](https://console.cloud.google.com/)
2. Créer un projet → activer l'**API Google Sheets**
3. Créer un **compte de service** → télécharger la clé JSON
4. Copier le fichier JSON dans `credentials/service_account.json`
5. **Partager** le Google Sheet avec l'email du service account (accès Éditeur)

```bash
mkdir -p credentials
# Copier votre fichier JSON ici :
cp ~/Downloads/mon-projet-xxxx.json credentials/service_account.json
```

### 4. App Password Gmail

1. Compte Google → Sécurité → **Validation en deux étapes** (activer si nécessaire)
2. Sécurité → **Mots de passe des applications** → créer un mot de passe "Mail"
3. Copier les 16 caractères dans `.env` → `GMAIL_APP_PASSWORD`

### 5. Buffer Access Token

1. Aller sur [buffer.com/developers/apps](https://buffer.com/developers/apps)
2. Créer une application → copier l'**Access Token**
3. Récupérer vos **Profile IDs** via l'API Buffer :

```bash
curl "https://api.bufferapp.com/1/profiles.json?access_token=VOTRE_TOKEN"
```

Copier les `id` des profils souhaités dans `BUFFER_PROFILE_IDS` (séparés par des virgules).

---

## Structure du Google Sheet

Le sheet `Feuille 1` doit avoir **les colonnes suivantes (ligne 1 = en-têtes)** :

| A | B | C | D | E | F | G | **H** |
|---|---|---|---|---|---|---|---|
| titre | url | source | date | resume | categorie | tags | **newsletter** ← écrit automatiquement |

---

## Utilisation

### Lancer le scheduler (lundi 07h00)

```bash
python main.py
```

Le processus tourne en continu. Logs dans `newsletter_pipeline.log` et dans la console.

### Tester immédiatement

```bash
python main.py --run-now
```

### Lancer en arrière-plan (Linux/Mac)

```bash
nohup python main.py > newsletter_pipeline.log 2>&1 &
echo $! > pipeline.pid   # sauvegarder le PID
```

Pour arrêter :

```bash
kill $(cat pipeline.pid)
```

### Lancer avec systemd (Raspberry Pi / serveur Linux)

Créer `/etc/systemd/system/newsletter-pipeline.service` :

```ini
[Unit]
Description=L'IA Pratique – Newsletter Pipeline
After=network.target

[Service]
User=pi
WorkingDirectory=/home/pi/raspberry
ExecStart=/home/pi/raspberry/.venv/bin/python main.py
Restart=on-failure
RestartSec=30
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable newsletter-pipeline
sudo systemctl start newsletter-pipeline
sudo journalctl -u newsletter-pipeline -f   # suivi des logs
```

---

## Logs

Chaque étape du pipeline est loguée avec horodatage :

```
2026-05-04 07:00:00,123 [INFO] __main__ – Pipeline started at 2026-05-04 07:00:00 CEST
2026-05-04 07:00:00,124 [INFO] __main__ – [1/5] Reading articles from Google Sheets…
2026-05-04 07:00:01,345 [INFO] sheets_client – Fetched 8 articles from Google Sheets
2026-05-04 07:00:01,346 [INFO] __main__ – [2/5] Generating newsletter with Claude…
2026-05-04 07:00:07,891 [INFO] newsletter_generator – Newsletter generated (743 chars, stop_reason=end_turn)
...
2026-05-04 07:00:18,002 [INFO] __main__ – Pipeline completed successfully in 17.9s.
```

---

## Troubleshooting

| Erreur | Solution |
|---|---|
| `Required environment variable ... is not set` | Vérifier le fichier `.env` |
| `FileNotFoundError: credentials/service_account.json` | Créer le dossier `credentials/` et y déposer la clé JSON |
| `HttpError 403 PERMISSION_DENIED` | Partager le Sheet avec l'email du service account |
| `SMTPAuthenticationError` | Vérifier l'App Password Gmail (pas le mot de passe normal) |
| `Buffer HTTP error 401` | Renouveler le `BUFFER_ACCESS_TOKEN` |
| `Expected 5 social posts, got N` | Log de warning uniquement – les posts disponibles sont quand même publiés |
