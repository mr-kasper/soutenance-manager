# Soutenance Manager — Support de présentation

Durée cible : **15 min de présentation + 5 min de démo + questions**.
Chaque diapositive comporte son contenu (à l'écran) et ses notes orales (🎤).

---

## Diapositive 1 — Titre

**Soutenance Manager** : gestion des soutenances assistée par IA.
FastAPI · Next.js 14 · PostgreSQL · OpenRouter · MiniLM · Docker Compose
Équipe : Membre 1 (IA) · Membre 2 (workflow) · Membre 3 (qualité, tests, livrables)

🎤 « Nous avons construit une plateforme qui couvre tout le cycle d'une soutenance : du dépôt du rapport à la note finale. »

## Diapositive 2 — Le problème

- Dépôts dispersés par e-mail, jurys composés à la main, conflits de salles et de jurés.
- Pas de traçabilité des décisions, pas d'aide à la lecture des rapports.

🎤 Une anecdote concrète : un professeur convoqué à deux soutenances au même créneau.

## Diapositive 3 — Trois rôles

| Étudiant | Responsable | Professeur |
|---|---|---|
| S'inscrire, déposer un PDF, suivre sa demande | Valider les comptes, accepter ou refuser, salles, jury, planning | Voir ses soutenances, lire le rapport, évaluer sur 20 |

🎤 Dans le code, les rôles s'appellent `student`, `manager` et `professor`. Chaque rôle a son tableau de bord, protégé côté frontend (`withAuth`) et côté API (dépendances de rôle).

## Diapositive 4 — Architecture

Reprendre le schéma mermaid du §2.1 de `rapport.md`.

🎤 Insister sur trois points : l'API est versionnée (`/api/v1`), les fichiers ne sont pas exposés publiquement, et l'IA a **toujours** une méthode de repli.

## Diapositive 5 — Fonctionnalités IA (Membre 1)

- Résumé : OpenRouter `openrouter/free`, ou résumé extractif en repli.
- Domaine : scores de confiance, ou domaine déclaré à 0,85 en repli.
- Similarité : MiniLM `paraphrase-multilingual-MiniLM-L12-v2` en local, ou Jaccard en repli.
- Suggestions de jury par spécialité.

🎤 « Pas de Gemini : tout passe par OpenRouter et un modèle Hugging Face exécuté en local. L'application fonctionne même sans clé API. »

## Diapositive 6 — Workflow (Membre 2)

Machine à états `pending → accepted/refused → scheduled → evaluated`, détection de conflits (salle, jury, disponibilités) et historique des décisions.

🎤 Montrer le diagramme d'états du §2.3, puis annoncer honnêtement que les tests ont révélé des contournements (BUG-08), présentés diapositive 10.

## Diapositive 7 — Sécurité du dépôt (Membre 3)

Pipeline : **403** si non-étudiant → **415** pour un type invalide → **413** au-delà de 10 Mo (lecture en flux) → **400** si le PDF est faux, tronqué, chiffré ou sans page → nom de fichier sûr → **une seule transaction** → nettoyage en cas d'échec.

🎤 Montrer le tableau avant/après du §5.1. La phrase clé : « Avant, un PNG renommé en `.pdf` était accepté et n'importe qui pouvait télécharger tous les rapports par `/reports/…`. Ce n'est plus possible. »

## Diapositive 8 — Accès aux rapports

`GET /api/v1/reports/{id}/file` : le responsable voit tout, l'étudiant ses propres rapports, le professeur seulement s'il est juré. Côté interface, le rapport s'ouvre en **blob authentifié**, sans lien partageable.

🎤 La traversée de répertoire est refusée et le test qui le prouve existe (`test_report_with_traversal_file_name_is_not_served`).

## Diapositive 9 — Stratégie de test

Pyramide : unitaires (PDF, JWT, machine à états) → API (auth, matrice RBAC 15 × 4, dépôt, workflow, professeur) → intégration 3 rôles → Vitest/RTL → Playwright E2E.

Harnais : SQLite en mémoire avec clés étrangères, deux `get_db` surchargés, bcrypt à 4 tours, `tmp_path`, et seulement `_openrouter_request` et `_get_embedding_model` bouchonnés.

🎤 « On bouchonne le réseau, pas la logique : ce sont les vrais replis qui s'exécutent. »

## Diapositive 10 — Les défauts sont des tests

| ID | Défaut | Preuve |
|---|---|---|
| BUG-01 | Un compte en attente peut se connecter | `xfail(strict)` |
| BUG-07 | `/assigned-soutenances` masquée par `/{professor_id}` (422), d'où des données fictives à l'écran | `xfail` et Playwright `test.fail` |
| BUG-08 | `reschedule` et l'évaluation contournent la machine à états | `xfail` ×4 |
| BUG-09 | Aucune notification créée | `xfail` ×3 |
| BUG-10 / 11 | Connexion bavarde, faux succès dans le frontend, redirection ouverte | `xfail` / `it.fails` |

🎤 Expliquer *strict* : le jour où un membre corrige le défaut, le test passe (XPASS) et la CI devient rouge, ce qui lui rappelle de retirer le marqueur. Le défaut est documenté **et** surveillé.

## Diapositive 11 — Résultats

- **Exécuté par le Membre 3** : 59 tests passés et 1 ignoré (validation PDF 50/50, tests IA du Membre 1 9/9, le test live HF ignoré). Lint ruff propre sur le code modifié, syntaxe TypeScript vérifiée.
- **Écrit et branché en CI**, résultats à lire dans GitHub Actions : environ 120 fonctions de test backend (environ 250 cas après paramétrage, estimation à confirmer au premier lancement), environ 45 cas Vitest, 14 scénarios Playwright.
- Évaluation IA du Membre 1 : précision de domaine de 1,0 **à relativiser**, car le repli renvoie le domaine déclaré, qui est aussi la vérité terrain. 6 rapports seulement. La similarité ne porte que sur les rapports du même étudiant, et compare un texte à des résumés (0,69 pour un document comparé à lui-même).

🎤 Règle des métriques honnêtes : ne citer que ce qui a été exécuté, et dire ce qui ne l'a pas été.

## Diapositive 12 — Perspectives

Corriger BUG-01, 07 et 08 en priorité, refaire l'évaluation IA sur un vrai jeu étiqueté, mettre en place une limitation de débit, journaliser les accès aux rapports, mesurer la couverture.

🎤 Conclure sur la valeur pour l'établissement : traçabilité, gain de temps et sécurité des données des étudiants.

---

# Script de démonstration (≈ 5 min)

**Préparation** (avant la séance) :

```bash
docker compose up -d --build
docker compose exec backend python seed_data.py     # manager@example.com / password
```

Préparer aussi trois fichiers : un vrai PDF (`rapport.pdf`), une image renommée (`photo.pdf`) et un fichier texte (`notes.txt`). Ouvrir deux fenêtres de navigation privée.

| # | Rôle | Action | Ce qu'il faut montrer |
|---|---|---|---|
| 1 | Étudiant | `/register`, inscription | Message « pending approval » |
| 2 | Responsable | Connexion → « Accept Students » → approuver | Le compte passe actif |
| 3 | Étudiant | Connexion → « New Request » → déposer `photo.pdf` | Erreur claire : *The file is not a valid PDF (missing %PDF- header)* |
| 4 | Étudiant | Déposer `rapport.pdf` (domaine « Security ») | Résumé IA, score de similarité, statut *Pending* |
| 5 | Étudiant | « View Report » | Le PDF s'ouvre (blob). Montrer qu'un `curl http://localhost:8000/reports/<fichier>` renvoie 404 |
| 6 | Responsable | « Requests » → accepter, « Add Professor », jury (montrer les suggestions IA), salle, planifier | Statut *Scheduled* ; un 2ᵉ créneau identique renvoie un conflit 409 |
| 7 | Professeur | Connexion → tableau de bord | ⚠️ Annoncer BUG-07 : données fictives à l'écran. Montrer le test qui le prouve |
| 8 | Professeur | `/docs` (Swagger) → `POST /professors/soutenances/{id}/evaluation` | Note 16/20 |
| 9 | Étudiant | « My Requests » | Statut *Evaluated* |
| 10 | Terminal | `cd backend && pytest -rxX -q` | Ligne finale verte, avec la liste des xfail et leurs raisons (BUG-xx) |

**Plan B, si Docker ou le réseau tombe** : lancer seulement `pytest -rxX` (aucun service requis) et dérouler `tests/integration/test_three_roles_flow.py`, qui rejoue le même scénario par HTTP.

**Questions probables** :

- *Pourquoi ne pas corriger tous les bugs ?* Respect du périmètre de chaque membre. Les défauts sont prouvés et surveillés, et les correctifs sont décrits (§6 du rapport).
- *L'IA est-elle fiable ?* Elle aide à la décision, elle ne décide pas. Ses limites sont mesurées et dites (§5.2).
- *Que se passe-t-il sans Internet ?* Les replis s'appliquent : résumé extractif, domaine déclaré et Jaccard.
