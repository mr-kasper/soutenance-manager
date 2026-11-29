# Soutenance Manager — Rapport de projet

**Plateforme de gestion des soutenances assistée par IA.**
Pile technique : FastAPI, Next.js 14, PostgreSQL et Docker Compose.

Ce document est le livrable du Membre 3 (qualité, tests et livrables). Il complète `rapport_technique_complet.md` et `MEMBER1_AI.md`. La traçabilité exigence → test est dans [`specifications.md`](specifications.md).

---

## Sommaire

1. [Besoins](#1-besoins)
2. [Conception](#2-conception)
3. [Réalisation](#3-réalisation)
4. [Tests](#4-tests)
5. [Évaluation](#5-évaluation)
6. [Limites et perspectives](#6-limites-et-perspectives)
7. [Annexe : commandes](#annexe--commandes)

---

## 1. Besoins

### 1.1 Contexte

La gestion des soutenances de fin d'études se fait souvent par e-mails et tableurs. Les dépôts sont dispersés, les jurys sont composés à la main, les salles et les jurés subissent des conflits d'horaires, et les décisions ne sont pas tracées. Soutenance Manager centralise ce cycle complet : dépôt du rapport, validation, composition du jury, planification et évaluation. L'IA ajoute un résumé du rapport, une vérification du domaine déclaré et une mesure de similarité.

### 1.2 Acteurs

| Acteur (documentation) | Rôle technique (code / BDD) | Objectifs principaux |
|---|---|---|
| Étudiant | `student` | S'inscrire, déposer son rapport PDF, suivre l'état de sa demande. |
| Professeur | `professor` | Consulter les soutenances qui lui sont confiées, lire le rapport, évaluer. |
| Responsable | `manager` | Valider les comptes, accepter ou refuser les demandes, gérer les salles et les disponibilités, composer les jurys, planifier, suivre les statistiques. |

### 1.3 Besoins fonctionnels (résumé)

L'inscription d'un étudiant doit être validée par le responsable avant que le compte soit utilisable. L'étudiant dépose ensuite une demande (titre, domaine, PDF). Le système résume le rapport, estime son domaine et le compare aux rapports précédents du même étudiant. Le responsable fait avancer la demande selon une machine à états. Il compose le jury avec l'aide de suggestions IA et planifie la soutenance sans conflit de salle, de jury ni de disponibilité. Le professeur juré évalue (note sur 20 et commentaire). Toutes les décisions sont historisées. La liste complète (F-01 à F-21) se trouve dans `specifications.md`.

### 1.4 Besoins non fonctionnels

- **Sécurité** : authentification JWT, contrôle d'accès par rôle, validation stricte des fichiers déposés, confidentialité des rapports.
- **Robustesse** : pas de fichier orphelin, messages d'erreur exploitables par l'interface et sans fuite d'information.
- **Résilience de l'IA** : l'application reste utilisable sans fournisseur externe.
- **Qualité** : tests automatisés reproductibles et intégration continue.
- **Portabilité** : déploiement par Docker Compose.

Ces exigences sont détaillées de NF-01 à NF-13 dans `specifications.md`.

---

## 2. Conception

### 2.1 Architecture

```mermaid
flowchart LR
  subgraph Client
    UI[Next.js 14<br/>App Router, Tailwind, shadcn/ui]
  end
  subgraph Backend[FastAPI]
    AUTH[auth / users]
    STU[students]
    MGR[manager]
    TD[thesis-defenses<br/>machine à états]
    PROF[professors]
    REP[reports<br/>accès authentifié]
    AI[services/ai.py<br/>services/jury_ai.py]
  end
  DB[(PostgreSQL)]
  FS[[storage/reports<br/>non exposé]]
  OR[(OpenRouter<br/>openrouter/free)]
  HF[(Hugging Face<br/>paraphrase-multilingual-MiniLM-L12-v2<br/>exécuté en local)]

  UI -- "JWT Bearer / JSON / multipart" --> AUTH & STU & MGR & TD & PROF & REP
  STU --> AI
  TD --> AI
  AI -. "si clé + réseau" .-> OR
  AI -. "si modèle disponible" .-> HF
  Backend --> DB
  STU --> FS
  REP --> FS
  PROF --> FS
```

La pile IA a été vérifiée dans le code : il n'y a **aucun appel à Gemini**. `MEMBER1_AI.md` précise d'ailleurs que ce fournisseur n'est pas nécessaire. Les trois briques sont les suivantes.

| Fonction | Méthode principale | Méthode de repli (sans réseau ou sans clé) |
|---|---|---|
| Résumé | OpenRouter `openrouter/free`, 3 phrases | Résumé extractif : 3 phrases d'au moins 35 caractères, classées selon les mots-clés « method », « result », « conclusion », etc. |
| Domaine | OpenRouter (JSON de scores, normalisé) | `{domaine déclaré : 0.85, "Other" : 0.15}` |
| Similarité | Cosinus sur les embeddings MiniLM (local) | Jaccard sur les bigrammes de mots |
| Suggestion de jury | OpenRouter (spécialités) | Correspondance de mots-clés entre domaine et spécialité |

### 2.2 Modèle de données

Les tables principales sont `users`, `students`, `professors` et `managers` (une table par rôle, en relation 1-1 avec `users`), puis `reports`, `thesis_defenses`, `jury_members` (clé composite soutenance + professeur, avec un rôle `president`/`member`/`secretary`/`examiner`), `professor_evaluations`, `rooms`, `professor_availabilities`, `defense_decision_history`, `notifications` et `report_access_logs`. Rooms, disponibilités, historique et machine à états viennent du Membre 2.

### 2.3 Machine à états d'une soutenance

```mermaid
stateDiagram-v2
  [*] --> pending : dépôt étudiant
  pending --> accepted : responsable
  pending --> refused : responsable
  accepted --> scheduled : date + heure + salle (+ jury*)
  accepted --> refused
  refused --> pending : nouvelle soumission
  scheduled --> pending : annulation
  scheduled --> refused
  scheduled --> evaluated : évaluation
  evaluated --> [*]
```

\* Le jury non vide est une exigence (F-12) qui **n'est pas encore appliquée** (BUG-08). Trois autres chemins contournent aujourd'hui ce diagramme (BUG-08) :

- `POST /reschedule` place directement en `scheduled` une soutenance `pending` ou `evaluated` ;
- l'évaluation d'un professeur passe en `evaluated` depuis n'importe quel état ;
- ce passage en `evaluated` ne crée aucune ligne d'historique.

### 2.4 Sécurité

- **Authentification** : JWT HS256 avec les claims `sub` (e-mail), `role`, `id`, `iat` et `exp` (30 min par défaut). Mots de passe hachés avec bcrypt via passlib.
- **Autorisation** : `require_min_role` est une hiérarchie (`student` < `professor` < `manager`), et `require_role` une liste exacte. Le Membre 3 ajoute `require_student_only = require_role([student])` pour les créations de données appartenant à un étudiant (BUG-06).
- **Fichiers** : les rapports ne sont plus servis en statique. `GET /api/v1/reports/{report_id}/file` applique les règles suivantes : le responsable a accès à tout, l'étudiant à ses propres rapports, le professeur seulement s'il siège au jury de la soutenance liée. Le nom de fichier est résolu dans le répertoire de stockage (anti-traversée), et l'en-tête `Cache-Control: private, no-store` est envoyé.

### 2.5 Conception du dépôt sécurisé (Membre 3)

```mermaid
sequenceDiagram
  participant E as Étudiant (UI)
  participant API as POST /students/soutenance-requests
  participant V as core/pdf_validation
  participant FS as storage/reports
  participant AI as services/ai
  participant DB as Base de données

  E->>API: titre, domaine, PDF (multipart)
  API->>API: require_student_only (sinon 403)
  API->>V: normalize_title (vide ou > 350 → 400)
  API->>V: check_declared_type (.pdf + MIME, sinon 415)
  API->>V: stream_to_file(.part) par blocs de 64 Ko (> 10 Mo → 413)
  API->>V: validate_pdf_file (%PDF-, %%EOF, parseur, chiffrement, pages ≥ 1, sinon 400)
  API->>FS: os.replace(.part → report_student_{id}_{slug}_{uuid12}.pdf)
  API->>AI: résumé, domaine, similarité (code du Membre 1, inchangé)
  API->>DB: Report + ThesisDefense + Student.major dans une seule transaction
  alt échec à n'importe quelle étape
    API->>DB: rollback
    API->>FS: suppression .part et fichier final
    API-->>E: 500 "Could not save the soutenance request…" (chaîne, sans chemin)
  else succès
    API-->>E: 200 ThesisDefense (avec report.id)
  end
```

Choix de conception :

- `pdf_validation.py` ne dépend **ni de FastAPI ni de SQLAlchemy**. Ses erreurs typées (`PDFTooLargeError` 413, `UnsupportedPDFTypeError` 415, `InvalidPDFError` 400) portent un `status_code` et un `detail` de type chaîne, que le routeur convertit en `HTTPException`. Le module est donc testable seul.
- Le motif historique de nom de fichier, `report_student_{id}_{slug}_{uuid}.pdf`, est conservé : les enregistrements existants restent compatibles. Le slug est en ASCII, limité à 60 caractères, et l'UUID passe à 12 caractères hexadécimaux.
- `app/core/storage.py` centralise le répertoire de stockage. Il est surchargeable par la variable `REPORTS_DIR` (utilisée par les tests) et vaut par défaut `backend/storage/reports`, ce qui correspond à l'ancien chemin quand uvicorn tourne depuis `backend/`, comme dans Docker.

---

## 3. Réalisation

### 3.1 Répartition

| Membre | Périmètre | Livrables existants |
|---|---|---|
| Membre 1 | IA (OpenRouter, MiniLM, replis) | `services/ai.py`, `services/jury_ai.py`, 10 tests `unittest`, `evaluate_member1.py` (6 rapports, 3 paires) |
| Membre 2 | Workflow (salles, disponibilités, historique, machine à états) | `api/thesis_defense.py`, `api/manager.py`, vérifications manuelles par `curl` |
| **Membre 3** | **Qualité, tests, livrables** | Ce rapport, corrections de sécurité, suites de tests, CI |

### 3.2 Politique de correction (option 1)

- **Corrigé par le Membre 3** (sécurité, dans son périmètre) : BUG-02, 03, 04, 05 et 06. BUG-12 a aussi été corrigé (infrastructure triviale et réversible).
- **Non modifié** : la logique IA du Membre 1 et le workflow du Membre 2. Leurs défauts (BUG-01, 07, 08, 09, 10, 11, NEW-01) sont **prouvés** par des tests exécutables marqués `xfail(strict=True)`. La suite reste verte, et chaque correction future fera échouer le test correspondant (XPASS), ce qui obligera à retirer le marqueur.

### 3.3 Fichiers créés ou modifiés

**Backend**

| Fichier | Nature |
|---|---|
| `app/core/pdf_validation.py` | **Nouveau.** Validation par flux, erreurs typées, slug, nom de fichier, anti-traversée. |
| `app/core/storage.py` | **Nouveau.** Répertoire de stockage unique (`REPORTS_DIR`). |
| `app/api/reports.py` | **Nouveau.** `GET /api/v1/reports/{id}/file`, accès authentifié. |
| `app/api/student.py` | Endpoint de dépôt réécrit (validation, transaction unique, nettoyage, `require_student_only`). Les autres endpoints sont inchangés. `_sanitize_filename` (inutilisée) et l'import `shutil` sont supprimés. |
| `app/api/professor.py` | Téléchargement : même répertoire de stockage, anti-traversée, plus de nom de fichier dans le message 404. |
| `app/dependencies.py` | Ajout de `require_student_only`. |
| `app/main.py` | Suppression des montages publics `/reports` et `/uploads`, enregistrement du routeur `reports`. |
| `Dockerfile`, `../docker-compose.yml` | `"torch>=2.2"` entre guillemets, `postgres:18` épinglé, healthcheck, `depends_on: service_healthy`. |
| `pytest.ini`, `requirements-dev.txt` | Configuration des tests. |
| `tests/conftest.py`, `tests/api/conftest.py`, `tests/integration/conftest.py`, `tests/factories.py`, `tests/pdf_factory.py` | Harnais de test. |
| `tests/unit/*`, `tests/api/*`, `tests/integration/*` | Suites de tests. |

**Frontend**

| Fichier | Nature |
|---|---|
| `services/api.ts` | `fetchReportBlob` / `openReportFile` (blob authentifié). `reportId` remplace l'URL publique. |
| `components/RequestHistory.tsx`, `components/SoutenanceRequestForm.tsx`, `types/soutenance.ts` | « View Report » passe par l'endpoint authentifié. |
| `package.json`, `tsconfig.json` | Scripts `test`, `e2e`, dépendances de test. Les dossiers de tests sont exclus du type-check de `next build`. |
| `vitest.config.mts`, `tests/setup.ts`, `tests/helpers.ts`, `tests/unit/*.test.ts(x)` | Vitest et React Testing Library. |
| `playwright.config.ts`, `e2e/*.spec.ts`, `e2e/fixtures.ts` | Tests E2E Playwright. |

**Projet** : `.github/workflows/ci.yml`, `docs/specifications.md`, `docs/rapport.md`, `docs/presentation.md`, et des entrées ajoutées au `.gitignore`.

> ⚠️ **Action requise** : `package-lock.json` n'a pas pu être régénéré (pas d'accès au registre npm dans l'environnement du Membre 3). Lancez `cd frontend && npm install` une fois, puis committez le nouveau `package-lock.json`. Sans cela, `npm ci` (Dockerfile du frontend et CI) échoue avec « package.json and package-lock.json are not in sync ».

---

## 4. Tests

### 4.1 Stratégie

| Niveau | Outil | Ce qui est vérifié |
|---|---|---|
| Unitaire backend | pytest | Validation PDF, JWT et hachage, table de transitions. |
| API backend | pytest et `TestClient` | Authentification, matrice RBAC, dépôt, workflow du responsable, endpoints professeur. |
| Intégration | pytest | Parcours HTTP complet à 3 rôles. |
| Unitaire / composant frontend | Vitest, RTL et jsdom | Service d'authentification, `useAuth`, matrice `withAuth`, `PDFUpload`, formulaire de demande, formulaire d'évaluation, redirections de connexion, service API. |
| E2E | Playwright (Chromium) sur docker compose | Connexion par rôle et gardes de routes, dépôts invalides, parcours étudiant → responsable → professeur. |

### 4.2 Harnais backend (`tests/conftest.py`)

- **Environnement forcé avant tout import de `app`** : `DATABASE_URL=sqlite://`, `SECRET_KEY` de test, `OPENROUTER_API_KEY=""` (définie mais vide, donc jamais écrasée par `load_dotenv`), `REPORTS_DIR` temporaire, et `HF_HUB_OFFLINE=1`. PostgreSQL n'est jamais contacté.
- **Base de données** : un moteur SQLite en mémoire par test (`StaticPool`), avec `PRAGMA foreign_keys=ON` via un listener `connect`. Une fonction SQL `concat()` est enregistrée, car SQLite antérieur à 3.44 ne la fournit pas alors que les endpoints professeur utilisent `func.concat`.
- **Les deux dépendances `get_db` sont surchargées** : `app.dependencies.get_db` (utilisée par `get_current_user`) et `app.db.session.get_db` (utilisée par les routeurs).
- **bcrypt à 4 tours** (`pwd_context.update(bcrypt__rounds=4)`).
- **Stockage** : un `tmp_path` par test (fixture `reports_dir`, autouse).
- **IA déterministe** : seuls `ai._openrouter_request` (et la référence importée par `jury_ai`) et `ai._get_embedding_model` sont bouchonnés. Les **vrais replis** s'exécutent donc : résumé extractif, domaine déclaré à 0,85, Jaccard et correspondance de mots-clés.
- **Tests du Membre 1** : ils tournent tels quels, sans bouchon. `test_local_embedding_similarity_distinguishes_topics`, qui télécharge le modèle Hugging Face, est ignoré sauf avec `RUN_LIVE_AI=1`.
- **PostgreSQL** : les tests marqués `postgres` (`/stats/` avec `to_char`) s'exécutent contre `TEST_POSTGRES_URL` (job CI `backend-postgres`) et sont ignorés sinon.

### 4.3 Inventaire

| Fichier | Fonctions de test | xfail strict | Remarque |
|---|---|---|---|
| `unit/test_pdf_validation.py` | 19 (50 cas après paramétrage) | 0 | **exécuté : 50/50** |
| `unit/test_jwt.py` | 9 | 0 | |
| `unit/test_state_machine.py` | 6 (dont la matrice 5×5) | 0 | |
| `api/test_auth.py` | 17 | 5 (BUG-01 ×2, BUG-10 ×3) | |
| `api/test_rbac_matrix.py` | 8 (dont 58 cas de matrice) | 0 | BUG-05 et BUG-06 corrigés ; 1 test `postgres` |
| `api/test_upload.py` | 14 | 0 | BUG-02, 03 et 04 corrigés |
| `api/test_manager_workflow.py` | 26 | 5 (BUG-08 ×2, BUG-09 ×3) | |
| `api/test_professor.py` | 19 | 6 (BUG-07 ×3, BUG-08 ×2, NEW-01) | |
| `integration/test_three_roles_flow.py` | 1 | 0 | |
| `test_ai_member1.py` (Membre 1) | 10 | 0 | **exécuté : 9 passés, 1 ignoré (live HF)** |
| Frontend `tests/unit/*` | 8 fichiers, ~45 cas | 6 `it.fails` (BUG-11) | |
| `e2e/*.spec.ts` | 14 | 3 `test.fail` (BUG-01, BUG-07, BUG-11) | |

### 4.4 Résultats réellement exécutés (règle des métriques honnêtes)

L'environnement du Membre 3 (Python 3.13, Node 22, **sans accès réseau aux registres pip et npm**) ne contenait ni FastAPI, ni SQLAlchemy, ni python-jose, ni passlib, ni les paquets npm du projet. Seuls les éléments suivants ont pu être exécutés :

| Commande | Résultat |
|---|---|
| `pytest tests/unit/test_pdf_validation.py tests/test_ai_member1.py` | **59 passés, 1 ignoré** (le test live Hugging Face), en 0,21 s |
| Pipeline de repli IA sur le PDF de test (`extract_pdf_text`, `summarize`, `classify_domain`, `similarity_score`, OpenRouter et HF bouchonnés) | Texte extrait correctement. Résumé = 3 phrases sur 4. Domaine `{"Security": 0.85, "Other": 0.15}`. Jaccard (même document comparé à son propre résumé) = **0,69** |
| Validation du PDF généré par `e2e/fixtures.ts::minimalPdf` avec `validate_pdf_file` et pdfplumber | 1 page, texte extrait |
| `ruff check` (règles E9, F63, F7, F82, F401, F811, F841) sur les fichiers modifiés et les tests | Aucune erreur dans le code du Membre 3. Seuls des imports inutilisés **préexistants** sont signalés. |
| Vérification syntaxique TypeScript (`ts.transpileModule`) des 20 fichiers TS/TSX créés ou modifiés | OK |

**Non exécutés dans l'environnement du Membre 3** :

- les tests API, d'intégration, JWT et de machine à états (FastAPI absent) ;
- Vitest ;
- Playwright ;
- les jobs CI ;
- tout appel live à OpenRouter ou au modèle Hugging Face.

Le nombre exact de tests collectés et passés sera celui de la première exécution CI ou locale, avec les commandes de l'annexe. Comme les marqueurs `xfail` sont **stricts**, toute hypothèse de défaut erronée apparaît immédiatement sous la forme d'un XPASS en échec. C'est en particulier le cas de NEW-01, déduit de l'analyse du code.

### 4.5 Matrice RBAC (attendu)

| Endpoint | anonyme | étudiant | professeur | responsable |
|---|---|---|---|---|
| `GET /users/me` | 401 | ✓ | ✓ | ✓ |
| `GET /manager/*` | 401 | 403 | 403 | ✓ |
| `GET /thesis-defenses/` et `/history`, `/jury-suggestions` | 401 | 403 | 403 | ✓ |
| `GET /stats/` | 401 | 403 | 403 | ✓ (PostgreSQL) |
| `GET /professors/` | 401 | 403 | ✓ | ✓ (rôle minimum) |
| `GET /professors/soutenances/{id}` | 401 | 403 | ✓ si juré | 403 (pas juré) |
| `POST /students/soutenance-requests` | 401 | ✓ | **403** (avant : 500) | **403** (avant : 500) |
| `GET /reports/{id}/file` | 401 | ✓ si propriétaire | ✓ si juré | ✓ |
| `GET /reports/<fichier>` (ancien accès statique) | **404** (avant : 200) | 404 | 404 | 404 |

---

## 5. Évaluation

### 5.1 Sécurité : avant et après

| Scénario | Avant | Après (Membre 3) |
|---|---|---|
| Fichier de 50 Mo renommé `.pdf` | Accepté et écrit sur disque | **413**, lecture arrêtée au premier bloc au-delà de 10 Mo, rien de conservé |
| PNG renommé `rapport.pdf` | Accepté (seuls l'extension et le MIME déclaré étaient vérifiés) | **400** « missing %PDF- header » |
| PDF chiffré, tronqué ou sans page | Accepté, IA appliquée sur du vide | **400** avec message précis |
| `.txt` ou MIME `text/plain` | 400 générique | **415** |
| Titre `../../etc/passwd` ou de 400 caractères | 500 avec chemin serveur dans `detail` | Nom de fichier sûr (`…_etc_passwd_…`) ; titre > 350 → **400** |
| Panne de base au commit | Fichier orphelin et éventuel rapport sans soutenance | Rollback, fichier supprimé, **500** générique |
| `GET /reports/<fichier>` sans jeton | **200**, PDF servi à n'importe qui | **404**. Accès via `/api/v1/reports/{id}/file` avec contrôle propriétaire, jury ou responsable |
| Professeur ou responsable qui dépose | 500 (erreur de clé étrangère) | **403** |

### 5.2 Évaluation de l'IA : réserves

Le rapport `tests/evaluation_report.json` du Membre 1 annonce `domain_accuracy = 1.0`, `summary_keyword_coverage = 0.875` et `similarity_mae = 0.0647`, sur **6 rapports et 3 paires**. Ces chiffres doivent être interprétés avec prudence.

1. **Précision du domaine : 1,0 par construction en mode repli.** `evaluate_member1.py` appelle `ai.classify_domain(report["text"], report["domain"])`, c'est-à-dire avec le **domaine de vérité terrain comme domaine déclaré**. Quand OpenRouter est indisponible ou renvoie un JSON invalide, le repli retourne `{domaine_déclaré: 0.85, "Other": 0.15}`, dont l'argmax est forcément la vérité terrain. Le score ne mesure alors rien. Pour une mesure honnête, il faut passer un domaine déclaré neutre ou erroné (par exemple `"Other"`) et compter séparément les échantillons réellement classés par OpenRouter.
2. **`provider_status` est un état global.** `AI_RUNTIME_STATUS` reflète le **dernier** appel et non chaque échantillon. Le rapport ne permet donc pas de savoir combien des 6 classifications venaient réellement d'OpenRouter.
3. **La couverture des mots-clés du résumé est mesurée sur `_extractive_summary`**, c'est-à-dire sur le repli et non sur les résumés OpenRouter.
4. **Taille d'échantillon** : 6 rapports et 3 paires ne suffisent pas pour un intervalle de confiance utile. À titre indicatif, une précision de 6/6 reste compatible avec une précision réelle de seulement 54 % (borne basse de l’IC binomial exact à 95 %).
5. **Périmètre de la similarité en production.** Au dépôt, la similarité est calculée **uniquement contre les rapports antérieurs du même étudiant**, ce n'est donc pas une détection de plagiat entre étudiants. Elle compare le **texte intégral** du nouveau rapport (3 000 premiers caractères) aux **résumés stockés** des anciens. Cette comparaison asymétrique fait baisser le score : mesuré localement par le Membre 3, un document comparé à son propre résumé extractif obtient un Jaccard de **0,69** et non de 1,0. Les seuils de l'interface (> 70 % = « High similarity ») sont donc à recalibrer. Un point à vérifier : `ai_similarity_score` est stocké entre 0 et 1, alors que `RequestHistory` l'affiche suivi d'un « % ».
6. **Non exécuté par le Membre 3** : aucun appel live à OpenRouter ni au modèle MiniLM n'a été fait. Les chiffres ci-dessus sont ceux du Membre 1.

### 5.3 Qualité du code et des tests

Points forts :

- les défauts sont désormais **exécutables** : 16 xfail stricts côté backend, 6 `it.fails` et 3 `test.fail` côté frontend ;
- le harnais est hermétique et rapide (bcrypt à 4 tours, SQLite en mémoire) ;
- la CI comporte 4 jobs : backend SQLite, backend PostgreSQL, Vitest, et E2E sur la branche `main` ou en déclenchement manuel.

Points faibles :

- la validation des tests API et frontend n'a pas pu être faite dans l'environnement du Membre 3 ;
- le `package-lock.json` est à régénérer ;
- la couverture n'est pas encore mesurée (`pytest --cov` et `vitest --coverage` sont configurés).

---

## 6. Limites et perspectives

1. **Équipe (priorité haute)** :
   - BUG-01 : vérifier `is_active` dans `authenticate` et `get_current_user`, et activer le manager dans `create_initial_data.py` (OBS-5) ;
   - BUG-07 : déclarer `/{professor_id}` en dernier, ajouter `/evaluations`, et supprimer le repli silencieux sur des données fictives ;
   - BUG-08 : faire passer `reschedule` et l'évaluation par `_can_transition`, exiger un jury, historiser l'évaluation.
2. **Priorité moyenne** :
   - BUG-09 : créer les notifications dans le workflow ;
   - NEW-01 : typer `creation_date: datetime` ;
   - BUG-11 : corriger le frontend ;
   - BUG-10 : message de connexion unique, limitation de débit (par exemple `slowapi`), politique de mot de passe.
3. **IA** : refaire l'évaluation selon le §5.2 avec un jeu plus large et un domaine déclaré neutre, et calibrer les seuils de similarité.
4. **Exploitation** : journaliser les accès aux rapports dans `report_access_logs` (table déjà présente), et ajouter un antivirus ou une politique de quarantaine si la plateforme est ouverte au-delà de l'établissement.

---

## Annexe : commandes

```bash
# --- Backend : tests (SQLite en mémoire, aucun service requis) ---
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.2"
pip install -r requirements.txt -r requirements-dev.txt
pytest                                   # toute la suite (xfail stricts inclus)
pytest tests/unit -q                     # unitaires seulement
pytest -k upload -v                      # un sous-ensemble
pytest --cov=app --cov-report=term-missing
pytest -rxX                              # affiche le détail des xfail / XPASS
RUN_LIVE_AI=1 OPENROUTER_API_KEY=... pytest tests/test_ai_member1.py   # tests live (réseau)
TEST_POSTGRES_URL=postgresql://postgres:postgres@localhost:5432/soutenance_test pytest -m postgres

# --- Frontend : tests unitaires et de composants ---
cd frontend
npm install            # une fois : synchronise package-lock.json, à committer
npm test               # Vitest
npm run test:coverage

# --- E2E (pile complète) ---
docker compose up -d --build
docker compose exec backend python seed_data.py          # manager@example.com / password
cd frontend && npm run e2e:install && npm run e2e
```
