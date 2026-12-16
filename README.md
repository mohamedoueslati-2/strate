# Strate

**Posez une question à vos documents et vidéos, puis ouvrez la page, la diapositive ou la séquence qui justifie la réponse.**

Strate extrait et synthétise des PDF, des documents Word, des présentations PowerPoint et des vidéos. Chaque utilisateur dispose de sa propre bibliothèque et choisit son modèle d’analyse. Seuls les contenus validés sont accessibles à l’assistant et aux clients MCP.

[Démarrage](#démarrage-avec-docker-compose) · [Premier essai](#premier-essai) · [Modèles](#choisir-un-modèle) · [Architecture](#architecture) · [MCP](#connecter-un-assistant-par-mcp) · [Sauvegarde](#données-et-sauvegarde) · [Tests](#tests)

![Tableau de bord React de Strate avec une source de démonstration](docs/dashboard.png)

## Démarrage avec Docker Compose

Sous Windows, démarrer Docker Desktop en mode conteneurs Linux. Docker Compose v2 suffit pour exécuter Strate. Les images incluent les dépendances de l’application.

Depuis la racine du dépôt, vérifier que le fichier [docker-compose.yml](docker-compose.yml) est présent. Pour télécharger la version Docker depuis GitHub dans un nouveau dossier, utiliser Git et PowerShell.

```powershell
git clone --branch codex/strate-compose https://github.com/mohamedoueslati-2/strate.git
Set-Location strate
```

**1. Préparer la configuration** au premier démarrage uniquement.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Renseigner `LOCAL_DB_PASSWORD` dans `.env` avant de créer la base. Conserver ce mot de passe lors des redémarrages. Il sert uniquement à PostgreSQL. Chaque utilisateur crée son propre compte dans Strate.

Pour essayer Strate **sans clé API**, régler `STRATE_MODE=local` avant le démarrage. Ce réglage concerne tous les comptes. La recherche utilise alors le texte des passages et renvoie des extraits. Avec le réglage par défaut `auto`, chaque utilisateur saisit sa clé Google AI Studio dans l’interface.

**2. Construire et démarrer les trois services.**

```console
docker compose up -d --build --wait
docker compose ps
```

Quand les trois services affichent `healthy`, ouvrir **[Strate](http://127.0.0.1:3010)**.

| Service | Accès par défaut depuis le PC | Rôle |
| --- | --- | --- |
| `frontend` | [127.0.0.1:3010](http://127.0.0.1:3010) | Interface React servie par Nginx |
| `backend` | [Swagger](http://127.0.0.1:8010/docs) · [État de l’API](http://127.0.0.1:8010/api/health) | Extraction, validation, recherche et MCP |
| `postgres` | `127.0.0.1:15432` | Base `postgres`, utilisateur `strate`, mot de passe défini dans `.env` |

La construction initiale nécessite Internet. La première transcription audio télécharge aussi le modèle Whisper si le cache est vide, même en mode local.

**3. Consulter les journaux ou arrêter la pile.**

| Commande | Effet |
| --- | --- |
| `docker compose logs -f backend` | Affiche les journaux de FastAPI |
| `docker compose down` | Arrête et retire les conteneurs en gardant les volumes |
| `docker compose up -d --wait` | Redémarre avec les images existantes |
| `docker compose exec postgres psql -U strate -d postgres` | Ouvre la console SQL |

Après une modification du code ou des ports, relancer la commande de construction de l’étape 2. Les ports sont liés à la boucle locale du PC.

## Premier essai

1. **Créer un compte** avec un nom, une adresse e-mail et un mot de passe d’au moins 10 caractères. L’adresse sert d’identifiant local. Aucun e-mail de confirmation ou de récupération n’est envoyé.
2. En mode `auto`, **Vérifier et enregistrer** sa clé personnelle [Google AI Studio](https://aistudio.google.com/apikey). Strate envoie un court texte de vérification à Gemini Embedding 2. En mode `local`, passer directement à l’import.
3. Dans **Importer des fichiers**, choisir [Relevé topographique.pdf](examples/Relevé%20topographique.pdf). Le bouton **Charger les exemples** importe les quatre fichiers de démonstration.
4. Dans **Validation**, ouvrir le document. Comparer le texte à la page affichée, corriger les passages si nécessaire, puis choisir **Valider et indexer**.
5. Dans **Assistant**, demander « À quelle altitude culmine le col des Aulnes ? ». La première page indique **1 840 m**. Ouvrir la citation pour vérifier la réponse.

### Modifier une source après validation

Dans **Bibliothèque**, ouvrir la source à corriger.

| Action | Effet |
| --- | --- |
| **Renommer** | Met à jour le nom dans la bibliothèque et les prochaines citations. L’extension reste inchangée. |
| **Modifier le contenu** | Replace la source en validation et la retire des recherches et de MCP. Corriger les titres, les textes et la synthèse, puis choisir **Valider et indexer** pour la rendre à nouveau accessible. |
| **Supprimer le passage** | Retire le passage à l’enregistrement et conserve le fichier original. Vérifier aussi la synthèse avant de valider. |
| **Supprimer la source** | Supprime définitivement de Strate le fichier, ses passages et son index après confirmation. |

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
| Ollama | Modèle chargé sur le PC, accessible via `host.docker.internal:11434` |
| LM Studio | Serveur compatible OpenAI sur le PC via `host.docker.internal:1234` |
| Extraction sans LLM | Extraction et transcription sur le poste, réponses sous forme d’extraits |

Le choix est propre au compte. Il s’applique aux nouveaux imports, aux relances, aux synthèses et aux réponses de l’assistant et de MCP. Une tâche déjà lancée conserve le modèle choisi à sa mise en file.

**Indexation et confidentialité** — En fonctionnement normal, Gemini Embedding 2 reçoit les passages validés, leurs médias et les requêtes de recherche, y compris avec un LLM local. La recherche combine les vecteurs LanceDB et le texte PostgreSQL. Changer de fournisseur ne nécessite aucune réindexation des vecteurs existants. Pour vectoriser une ancienne source uniquement textuelle, rouvrir sa validation puis l’approuver à nouveau. Le fournisseur d’analyse reçoit les contenus nécessaires au traitement, avec des clips vidéo pour Gemini ou des captures JPEG pour les autres modèles de vision.

### Variables d’environnement

Compose lit `.env` à la racine. Seule l’adresse publique de l’API est fournie à la compilation React.

| Variable | Rôle |
| --- | --- |
| `STRATE_MODE` | `auto` et `gemini` imposent une clé personnelle. Le mode serveur hors ligne `local` désactive le cloud et les embeddings pour toute l’installation, notamment pour les tests. Il ne se choisit pas depuis le compte. |
| `GEMINI_MODEL` | Modèle de génération Gemini par défaut |
| `GEMINI_REQUESTS_PER_MINUTE` | Cadence de génération par modèle, 15 par défaut |
| `WHISPER_MODEL` | Modèle multilingue `base` par défaut ou chemin vers un modèle CTranslate2 local |
| `LOCAL_DB_PORT` | Port PostgreSQL local, 15432 par défaut. |
| `LOCAL_DB_PASSWORD` | Mot de passe PostgreSQL du rôle `strate`. Modifier le fichier seul ne change pas le mot de passe d’une base déjà initialisée. |
| `FRONTEND_PORT` et `API_PORT` | Ports locaux de React et FastAPI, 3010 et 8010 par défaut. |

Seules les clés serveur OpenAI et Anthropic peuvent être communes. Les clés personnelles ont priorité. Ne jamais placer une clé dans une variable frontend `VITE_*` qui serait accessible depuis le navigateur.

## Architecture

```mermaid
flowchart LR
  UI[React · Nginx] --> API[FastAPI]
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
| [config.py](backend/atelier/config.py) · [quota.py](backend/atelier/quota.py) | Configuration et gestion des limites des requêtes IA |
| [docker-compose.yml](docker-compose.yml) | Ports, configuration, volumes et ordre de démarrage |
| [frontend](frontend/Dockerfile) · [backend](backend/Dockerfile) · [postgres](postgres/Dockerfile) | Images Nginx avec React, FastAPI avec FFmpeg et PostgreSQL 18 |
| [backend/tests](backend/tests) · [scripts/test_ui.py](scripts/test_ui.py) · [frontend/tests](frontend/tests) | Tests de l’API et des parcours utilisateur dans Chromium |
| [examples](examples) · [docs](docs) | Fichiers du bouton **Charger les exemples** et capture du tableau de bord |

Un seul worker traite les fichiers. Après une interruption, il reprend les tâches enregistrées. Les passages structurés sont réutilisés si le contenu et les réglages du modèle correspondent. La recherche filtre les sources du compte avant d’interroger LanceDB.

## Connecter un assistant par MCP

Dans **Paramètres → Connexion MCP**, générer un jeton personnel et le copier immédiatement. Dans un client compatible Streamable HTTP, utiliser l’URL `http://127.0.0.1:8010/mcp/` avec la barre oblique finale et l’en-tête `Authorization: Bearer <jeton>`.

Cette adresse fonctionne pour un client exécuté sur le même PC. Un assistant hébergé à distance ne peut pas joindre directement le serveur local via `127.0.0.1`.

| Outil | Résultat |
| --- | --- |
| `list_sources` | Sources validées et synthèses relues |
| `search_passages` | Passages pertinents avec leurs repères |
| `read_passage` | Passage désigné par `source_id` et `position` |
| `ask_sources` | Réponse sourcée avec filtre facultatif par source |

Un nouveau jeton remplace le précédent. La déconnexion du navigateur laisse le jeton MCP actif. Utiliser **Révoquer le jeton** pour bloquer cet accès.

## Données et sauvegarde

- Le volume `strate_postgres` contient les comptes, les réglages et les passages. Le volume `strate_documents` contient les originaux, les aperçus, LanceDB et la clé de chiffrement `/data/models.key`.
- Pour une sauvegarde cohérente, attendre la fin des traitements, lancer `docker compose stop`, sauvegarder les deux volumes ensemble, puis relancer `docker compose up -d --wait`. Conserver le fichier `.env` et les sauvegardes dans un emplacement privé.
- **Éviter `docker compose down -v`** car cette commande supprime les volumes. Une installation neuve ne récupère pas automatiquement une ancienne base Windows. Pour migrer, transférer aussi les fichiers et adapter le nom du schéma PostgreSQL au chemin `/data`.
- Les mots de passe utilisent Argon2id. Les sessions expirent après sept jours. Les comptes applicatifs ne protègent pas les fichiers contre une personne ayant accès au même compte Windows.
- Lors d’une migration depuis SQLite, Strate lit une seule fois l’ancien catalogue. Pour retrouver cette bibliothèque, ouvrir **Créer un compte → Récupérer la bibliothèque existante** et saisir le code privé de `/data/activation.txt` du conteneur backend avant de confirmer. Il est à usage unique.

## Tests

Les tests sont facultatifs. Pour vérifier rapidement le déploiement depuis PowerShell, exécuter ces deux commandes. Les trois services doivent être `healthy` et le champ `status` doit valoir `ok`.

```powershell
docker compose ps
Invoke-RestMethod http://127.0.0.1:8010/api/health
```

Pour les tests de développement, installer Python 3.12, Node.js 22 et FFmpeg sur le PC. Laisser les conteneurs démarrés et exécuter ces commandes à la racine. Les tests utilisent des catalogues temporaires et des fichiers de démonstration.

```powershell
python -m venv .venv
npm --prefix frontend ci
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
| Un service ne démarre pas | Lire la sortie du terminal et vérifier les ports 3010, 8010 et le port de PostgreSQL. |
| Un modèle apparaît dans la liste mais refuse la requête | Tester un autre identifiant et vérifier les droits de la clé et la prise en charge du JSON. |
| Gemini limite les appels | La file attend le délai annoncé pour une limite temporaire. Pour un quota journalier épuisé, relancer après renouvellement. |
| Une source manque dans une réponse | Vérifier le compte, le filtre de recherche et le statut **Indexée**. Une source en relecture reste exclue. |

## Crédits

Strate combine les lecteurs de documents issus de `extraction-source.zip` et le parcours vidéo inspiré de `video-rag-source.zip`. L’interface adapte le modèle React Shadcn Admin de Sat Naing et conserve les licences des composants repris dans [Shadcn Admin](frontend/LICENSE-shadcn-admin) et [Shadcn UI Sidebar](frontend/LICENSE-shadcn-ui-sidebar).
