# Strate

**Retrouver la page, la diapositive ou la séquence vidéo qui justifie une réponse.**

Strate transforme des documents et des vidéos en une bibliothèque interrogeable. Chaque utilisateur peut corriger les passages extraits et décider lesquels rendre accessibles à l’assistant. Les réponses citent les passages validés et permettent de remonter au fichier original.

[Installation](#installation-sous-windows) · [Premier essai](#premier-essai) · [Modèles](#choisir-un-modèle) · [Architecture](#architecture) · [MCP](#connecter-un-assistant-par-mcp) · [Tests](#tests)

![Tableau de bord React de Strate avec une source de démonstration](docs/dashboard.png)

## Installation sous Windows

Strate fonctionne sur un poste local, sans Docker. Le lanceur PowerShell prépare les dépendances, démarre PostgreSQL et FastAPI, puis sert l’interface React avec Vite.

| Prérequis | Configuration testée |
| --- | --- |
| Python | 3.12 avec `py -3.12` ou `python` |
| Node.js et npm | Node.js 22.14.0 |
| PostgreSQL | Binaires de PostgreSQL 18 dans `C:\Program Files\PostgreSQL\18\bin` |
| FFmpeg | `ffmpeg` et `ffprobe` accessibles dans le PATH |

Depuis la racine du dépôt, ouvrir PowerShell et exécuter

```powershell
.\start.ps1
```

Ouvrir **[Strate sur 127.0.0.1:3010](http://127.0.0.1:3010)**. La [documentation de l’API](http://127.0.0.1:8010/docs) et [l’état du serveur](http://127.0.0.1:8010/api/health) sont accessibles sur le port 8010.

Le premier démarrage nécessite Internet pour installer les dépendances. La première transcription audio télécharge le modèle Whisper si son cache est vide. Dans la configuration par défaut, chaque compte doit fournir sa propre clé Google AI Studio, même si l’analyse est assurée par un autre modèle.

| Commande | Effet |
| --- | --- |
| `.\start.ps1` | Démarre les services et Vite avec rechargement du frontend |
| `.\stop.ps1` | Arrête les services locaux gérés par le projet et conserve les données |
| `.\start.ps1 -Production` | Compile React puis sert le résultat en prévisualisation locale avec Vite |

Arrêter les services avant de changer de mode ou de modifier la configuration du serveur. La prévisualisation compilée est destinée à un usage local.

## Premier essai

1. **Créer un compte** avec un nom, une adresse e-mail et un mot de passe d’au moins 10 caractères. L’adresse sert d’identifiant local. Aucun e-mail de confirmation ou de récupération n’est envoyé.
2. **Vérifier et enregistrer** sa clé personnelle [Google AI Studio](https://aistudio.google.com/apikey). Un court texte de vérification est envoyé à Gemini Embedding 2. Une clé refusée ne remplace jamais la précédente.
3. Dans **Importer des fichiers**, choisir [Relevé topographique.pdf](examples/Relevé%20topographique.pdf). Le bouton **Charger les exemples** importe les quatre fichiers de démonstration.
4. Dans **Validation**, ouvrir le document. Comparer le texte à la page affichée, corriger les passages si nécessaire, puis choisir **Valider et indexer**.
5. Dans **Assistant**, demander « À quelle altitude culmine le col des Aulnes ? ». La première page indique **1 840 m**. Ouvrir la citation pour vérifier la réponse.
6. Choisir **Rouvrir la validation**. La source disparaît immédiatement des recherches et des outils MCP jusqu’à sa prochaine validation.

**Raccourcis** — `Ctrl K` recherche un fichier et `Ctrl B` replie le menu latéral.

### Formats acceptés

La limite est de **256 Mio par fichier**.

| Source | Découpage et repères |
| --- | --- |
| PDF | Texte, aperçu et numéro de page |
| Word `.docx` | Sections logiques, tableaux et images intégrées |
| PowerPoint `.pptx` | Diapositives, notes, tableaux, graphiques et images |
| MP4, MOV, MKV, M4V, WebM | Séquences de 16 secondes, transcription locale et horodatage |

Les scans et les images sans texte nécessitent un modèle de vision ou une description manuelle. La validation exige un texte pour chaque passage.

## Choisir un modèle

**Paramètres → Google AI Studio** permet de remplacer ou retirer la clé personnelle. Les anciennes variables GEMINI_API_KEY et GOOGLE_API_KEY ne servent plus de clé commune. Après suppression de la clé, le compte doit en enregistrer une autre. Les documents et les vecteurs existants sont conservés.

**Paramètres → Modèle d’analyse** permet de choisir un fournisseur, de lister ses modèles et de tester un identifiant avec une phrase sans document. Les tests peuvent être facturés. Le modèle doit accepter les réponses JSON structurées. Activer les images uniquement si le modèle les prend en charge.

| Fournisseur d’analyse | Configuration |
| --- | --- |
| Google AI Studio, présélectionné | Même clé personnelle que pour Gemini Embedding 2 |
| OpenAI GPT | Clé personnelle ou `OPENAI_API_KEY` |
| Anthropic Claude | Clé personnelle ou `ANTHROPIC_API_KEY` |
| Ollama | Modèle chargé sur `127.0.0.1:11434` |
| LM Studio | Serveur compatible OpenAI sur `127.0.0.1:1234` |
| Extraction sans LLM | Extraction et transcription sur le poste, réponses sous forme d’extraits |

Le choix est propre au compte. Il s’applique aux nouveaux imports, aux relances, aux synthèses et aux réponses de l’assistant et de MCP. Une tâche déjà lancée conserve le modèle choisi à sa mise en file.

**Indexation et confidentialité** — En fonctionnement normal, Gemini Embedding 2 reçoit les passages validés, leurs médias et les requêtes de recherche, y compris avec un LLM local. La recherche combine les vecteurs LanceDB et le texte PostgreSQL. Changer de fournisseur ne nécessite aucune réindexation des vecteurs existants. Pour vectoriser une ancienne source uniquement textuelle, rouvrir sa validation puis l’approuver à nouveau. Le fournisseur d’analyse reçoit les contenus nécessaires au traitement, avec des clips vidéo pour Gemini ou des captures JPEG pour les autres modèles de vision.

### Variables d’environnement

Le serveur lit le fichier `.env` à la racine. Pour le créer sans écraser une configuration existante, utiliser

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

| Variable | Rôle |
| --- | --- |
| `STRATE_MODE` | `auto` et `gemini` imposent une clé personnelle. Le mode serveur hors ligne `local` désactive le cloud et les embeddings pour toute l’installation, notamment pour les tests. Il ne se choisit pas depuis le compte. |
| `GEMINI_MODEL` | Modèle de génération Gemini par défaut |
| `GEMINI_REQUESTS_PER_MINUTE` | Cadence de génération par modèle, 15 par défaut |
| `WHISPER_MODEL` | Modèle multilingue `base` par défaut ou chemin vers un modèle CTranslate2 local |
| `STRATE_PG_BIN` | Chemin du dossier contenant les exécutables PostgreSQL |
| `STRATE_DATABASE_URL` | Connexion à une base PostgreSQL gérée séparément, avec droit de créer un schéma |
| `STRATE_DATA_DIR` | Dossier des fichiers et des vecteurs, par défaut `data/` |

Seules les clés serveur OpenAI et Anthropic peuvent être communes. Les clés personnelles ont priorité. Ne jamais placer une clé dans une variable frontend `VITE_*` qui serait accessible depuis le navigateur.

## Architecture

```mermaid
flowchart LR
  UI[React · Vite] --> API[FastAPI]
  MCP[Assistant MCP] --> API
  API --> PG[(PostgreSQL)]
  API --> W[File de traitement]
  W --> E[Extraction et transcription]
  E --> A[Structuration et synthèse]
  A --> R[Relecture humaine]
  R -->|Validation| PG
  R -->|Gemini| V[(LanceDB)]
  PG --> Q[Recherche des passages validés]
  V --> Q
  Q --> C[Réponse avec citations]
```

| Emplacement | Responsabilité |
| --- | --- |
| [frontend/src](frontend/src) | Application React et TypeScript, thème Shadcn Admin, composants Radix et Tailwind CSS |
| [main.py](backend/atelier/main.py) · [auth.py](backend/atelier/auth.py) | API, comptes, sessions et accès aux fichiers |
| [db.py](backend/atelier/db.py) · [workflow.py](backend/atelier/workflow.py) | Catalogue PostgreSQL, file de traitement, reprise et validation versionnée |
| [extraction.py](backend/atelier/extraction.py) · [extractors](backend/atelier/extractors) | PyMuPDF, python-docx, python-pptx, FFmpeg et faster-whisper |
| [agents.py](backend/atelier/agents.py) · [providers.py](backend/atelier/providers.py) | Deux agents LangChain pour Gemini et adaptateurs JSON pour les autres modèles |
| [retrieval.py](backend/atelier/retrieval.py) · [mcp_server.py](backend/atelier/mcp_server.py) | Recherche textuelle, vecteurs de 768 dimensions, citations et outils MCP |

Un seul worker traite les fichiers. Après une interruption, il reprend les tâches enregistrées. Les passages structurés sont réutilisés si le contenu et les réglages du modèle correspondent. La recherche filtre les sources du compte avant d’interroger LanceDB.

## Connecter un assistant par MCP

Dans **Paramètres → Connexion MCP**, générer un jeton personnel et le copier immédiatement. Dans un client compatible Streamable HTTP, utiliser l’URL `http://127.0.0.1:8010/mcp/` avec la barre oblique finale et l’en-tête `Authorization: Bearer <jeton>`.

| Outil | Résultat |
| --- | --- |
| `list_sources` | Sources validées et synthèses relues |
| `search_passages` | Passages pertinents avec leurs repères |
| `read_passage` | Passage désigné par `source_id` et `position` |
| `ask_sources` | Réponse sourcée avec filtre facultatif par source |

Un nouveau jeton remplace le précédent. La déconnexion du navigateur laisse le jeton MCP actif. Utiliser **Révoquer le jeton** pour bloquer cet accès.

## Données et sauvegarde

- Le lanceur crée une instance PostgreSQL dédiée dans `%LOCALAPPDATA%\Strate\postgres`, liée à `127.0.0.1:55432`. Conserver `.runtime/postgres-password`. Avec `STRATE_DATABASE_URL`, le lanceur laisse la gestion de la base à son administrateur.
- Sauvegarder ensemble PostgreSQL, les originaux, les aperçus et les vecteurs de `data/`. Conserver séparément la clé de chiffrement `data/models.key` si des clés personnelles ont été enregistrées. Le chemin absolu du dossier de données détermine le schéma PostgreSQL. Un déplacement nécessite de transférer aussi le schéma.
- Les mots de passe utilisent Argon2id. Les sessions expirent après sept jours. Les comptes applicatifs ne protègent pas les fichiers contre une personne ayant accès au même compte Windows.
- Lors d’une migration depuis SQLite, Strate lit une seule fois l’ancien catalogue. Pour retrouver cette bibliothèque, ouvrir **Créer un compte → Récupérer la bibliothèque existante** et saisir le code privé de `data/activation.txt` avant de confirmer. Il est à usage unique.

## Tests

Laisser Strate démarré et exécuter ces commandes à la racine. Les tests utilisent des catalogues temporaires et des fichiers de démonstration.

```powershell
.\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
Push-Location backend
..\.venv\Scripts\python -m pytest -q
Pop-Location

Push-Location frontend
npm.cmd run typecheck
npx.cmd playwright install chromium
Pop-Location
.\.venv\Scripts\python scripts\test_ui.py
.\.venv\Scripts\python scripts\test_ui.py --onboarding
```

Le test Chromium couvre l’inscription, l’import PDF, la correction, la validation, la citation, le changement de compte, les paramètres et la navigation mobile. Les tests des adaptateurs externes utilisent des réponses simulées. Pour vérifier un fournisseur en direct, utiliser **Tester le modèle** dans les paramètres.

## Dépannage

| Symptôme | Vérification |
| --- | --- |
| Un service ne démarre pas | Lire les journaux `.runtime/*.err.log` et vérifier les ports 3010, 8010 et 55432. |
| Un modèle apparaît dans la liste mais refuse la requête | Tester un autre identifiant et vérifier les droits de la clé et la prise en charge du JSON. |
| Gemini limite les appels | La file attend le délai annoncé pour une limite temporaire. Pour un quota journalier épuisé, relancer après renouvellement. |
| Une source manque dans une réponse | Vérifier le compte, le filtre de recherche et le statut **Indexée**. Une source en relecture reste exclue. |

## Crédits

Strate combine les lecteurs de documents issus de `extraction-source.zip` et le parcours vidéo inspiré de `video-rag-source.zip`. L’interface adapte le modèle React Shadcn Admin de Sat Naing et conserve les licences des composants repris dans [Shadcn Admin](frontend/LICENSE-shadcn-admin) et [Shadcn UI Sidebar](frontend/LICENSE-shadcn-ui-sidebar).
