# Soutenance Manager — Spécifications et traçabilité des tests

*Membre 3 — Qualité, tests et livrables.*
Rôles : **étudiant** (`student`), **professeur** (`professor`) et **responsable** (`manager`), d'après `app/models/user.py`.

## Légende

| Statut | Signification |
|---|---|
| ✅ exécuté | Le test a été exécuté et passe dans l'environnement du Membre 3. |
| 🧪 écrit | Le test est écrit et branché sur la CI, mais il n'a pas été exécuté dans l'environnement du Membre 3 (FastAPI/SQLAlchemy et les paquets npm n'ont pas pu y être installés). Le résultat officiel est celui de la CI ou de `pytest` / `npm test` sur un poste de l'équipe. |
| ❌ xfail | Défaut connu, reproduit par un test `xfail(strict=True)` (pytest), `it.fails` (Vitest) ou `test.fail()` (Playwright). La suite reste verte tant que le défaut existe. Quand le défaut est corrigé, le test passe de façon inattendue (XPASS) et la suite échoue volontairement : il faut alors retirer le marqueur. |

Chemins abrégés : `b/` = `backend/tests/`, `f/` = `frontend/tests/unit/`, `e2e/` = `frontend/e2e/`.

---

## 1. Exigences fonctionnelles (F-xx)

| ID | Exigence | Rôle | Tests | Statut |
|---|---|---|---|---|
| F-01 | Un étudiant peut s'inscrire (nom, CNI, CNE, e-mail, téléphone, mot de passe). Le compte reste **inactif** jusqu'à validation. Les doublons d'e-mail, de CNI ou de CNE renvoient 409. | étudiant | `b/api/test_auth.py::test_register_*` | 🧪 |
| F-02 | Le responsable liste les inscriptions en attente, puis les approuve ou les rejette. | responsable | `b/api/test_manager_workflow.py::test_manager_approves_pending_student`, `::test_manager_rejects_pending_student` | 🧪 |
| F-03 | Seul un compte **approuvé** peut se connecter et appeler l'API. | tous | `b/api/test_auth.py::test_pending_student_cannot_log_in`, `::test_pending_student_token_is_refused_by_protected_endpoints`, `e2e/auth-roles.spec.ts` (BUG-01) | ❌ BUG-01 |
| F-04 | La connexion renvoie un JWT Bearer qui porte `sub`, `role`, `id` et `exp`. | tous | `b/api/test_auth.py::test_login_*`, `b/unit/test_jwt.py`, `f/auth.service.test.ts` | 🧪 |
| F-05 | Chaque rôle n'accède qu'à ses écrans et à ses endpoints (RBAC). | tous | `b/api/test_rbac_matrix.py::test_rbac_matrix` (15 endpoints × 4 profils), `f/withAuth.test.tsx` (matrice 3×3), `e2e/auth-roles.spec.ts` | 🧪 |
| F-06 | L'étudiant dépose une demande de soutenance : titre, domaine et rapport PDF. | étudiant | `b/api/test_upload.py`, `f/SoutenanceRequestForm.test.tsx`, `f/PDFUpload.test.tsx`, `e2e/invalid-upload.spec.ts` | 🧪 |
| F-07 | Seul un étudiant peut déposer. Un professeur ou un responsable reçoit **403**, et non plus une erreur 500. | étudiant | `b/api/test_rbac_matrix.py::test_only_students_can_submit_a_request` | 🧪 (BUG-06 corrigé) |
| F-08 | L'IA produit un résumé (OpenRouter, sinon résumé extractif), un domaine avec scores de confiance (OpenRouter, sinon domaine déclaré 0,85 / Other 0,15) et une similarité avec les rapports **précédents du même étudiant** (MiniLM, sinon Jaccard). | système | `b/api/test_upload.py::test_valid_upload_*`, `::test_second_upload_*`, `::test_similarity_is_scoped_to_the_same_student`, `b/test_ai_member1.py` (Membre 1) | ✅ (Membre 1, 9/10, 1 ignoré) + 🧪 |
| F-09 | Le responsable accepte ou refuse une demande selon la machine à états (`pending → accepted/refused → scheduled → evaluated`). | responsable | `b/unit/test_state_machine.py`, `b/api/test_manager_workflow.py::test_accept_*`, `::test_refuse_*`, `::test_pending_cannot_skip_acceptance` | 🧪 |
| F-10 | Le responsable gère les salles et les disponibilités des professeurs. | responsable | `::test_rooms_crud_and_uniqueness`, `::test_professor_availability_rules` | 🧪 |
| F-11 | Le responsable compose le jury. Les suggestions IA retombent sur une correspondance par mots-clés sans OpenRouter. | responsable | `::test_jury_assignment_rules`, `::test_jury_suggestions_use_keyword_fallback` | 🧪 |
| F-12 | La planification exige une date, une heure, une salle active et **un jury non vide**. Elle détecte les conflits de salle, de jury et de disponibilité (409). | responsable | `::test_schedule_*`, `::test_*double_booking_is_409`, `::test_professor_unavailability_is_409`, `::test_scheduling_requires_a_jury` | 🧪 / ❌ BUG-08 |
| F-13 | L'annulation et la reprogrammation **respectent la machine à états**. | responsable | `::test_cancel_*`, `::test_reschedule_*`, `::test_reschedule_respects_state_machine` | 🧪 / ❌ BUG-08 |
| F-14 | Chaque décision est historisée (acteur, ancien et nouveau statut, action, note). | responsable | `::test_accept_records_history`, `::test_cancel_scheduled_defense_returns_to_pending`, `b/api/test_professor.py::test_evaluation_is_recorded_in_decision_history` | 🧪 / ❌ BUG-08 |
| F-15 | Le professeur liste ses soutenances assignées et en consulte le détail. | professeur | `b/api/test_professor.py::test_assigned_*`, `::test_unassigned_professor_gets_403`, `e2e/three-roles.spec.ts` (étape 3) | 🧪 / ❌ BUG-07 |
| F-16 | Le professeur du jury télécharge le rapport PDF. Les autres professeurs reçoivent 403. | professeur | `::test_download_report_*`, `b/api/test_rbac_matrix.py::test_report_file_access_rules` | 🧪 |
| F-17 | Le professeur évalue (note de 0 à 20, commentaire) **uniquement une soutenance planifiée**, et peut modifier son évaluation. | professeur | `::test_jury_member_submits_then_updates_evaluation`, `::test_score_outside_0_20_is_422`, `::test_evaluation_requires_a_scheduled_defense`, `f/EvaluationForm.test.tsx` | 🧪 / ❌ BUG-08, BUG-11 |
| F-18 | Les acteurs sont notifiés lors de l'acceptation, de l'affectation au jury et de la planification. Le professeur peut lister ses notifications et les marquer comme lues. | tous | `b/api/test_manager_workflow.py::test_*notified*`, `b/api/test_professor.py::test_list_notifications`, `::test_mark_own_notification_as_read` | ❌ BUG-09, BUG-07, NEW-01 |
| F-19 | L'étudiant suit ses demandes (historique, statut, tableau de bord) et rouvre son rapport. | étudiant | `b/integration/test_three_roles_flow.py`, `f/api.service.test.ts`, `e2e/three-roles.spec.ts` (étape 5) | 🧪 |
| F-20 | Le responsable consulte les statistiques globales (`/stats/`). | responsable | `b/api/test_rbac_matrix.py::test_stats_postgres` (marqueur `postgres`) | 🧪 (PostgreSQL uniquement) |
| F-21 | Parcours complet à 3 rôles : étudiant → responsable → professeur → étudiant. | tous | `b/integration/test_three_roles_flow.py`, `e2e/three-roles.spec.ts` | 🧪 |

## 2. Exigences non fonctionnelles (NF-xx)

| ID | Exigence | Tests | Statut |
|---|---|---|---|
| NF-01 | **Validation des PDF** : flux lu par blocs avec plafond de 10 Mo (413), extension et type MIME contrôlés (415), puis vérification réelle du contenu : en-tête `%PDF-`, marqueur `%%EOF`, analyse par le parseur, au moins une page, pas de chiffrement (400). | `b/unit/test_pdf_validation.py` (50 cas), `b/api/test_upload.py` | ✅ unitaire (50/50) + 🧪 API |
| NF-02 | **Noms de fichiers sûrs** : le nom stocké n'est jamais dérivé brut du titre. Le motif `report_student_{id}_{slug}_{uuid}.pdf` est conservé et la traversée de répertoire est refusée. | `b/unit/test_pdf_validation.py::test_slugify_title`, `::test_build_report_filename_*`, `::test_resolve_inside_*`, `b/api/test_upload.py::test_hostile_titles_*` | ✅ + 🧪 |
| NF-03 | **Atomicité** : le rapport et la soutenance sont créés en une seule transaction. Aucun fichier orphelin ne subsiste en cas d'échec (base de données, disque ou IA). | `b/api/test_upload.py::test_database_failure_*`, `::test_file_move_failure_*`, `::test_invalid_pdf_content_is_400_and_nothing_is_kept` | 🧪 |
| NF-04 | **Confidentialité des rapports** : il n'existe plus d'accès public par `/reports/*` (ni `/uploads/*`). L'accès passe par `GET /api/v1/reports/{id}/file` avec authentification et contrôle propriétaire, jury ou responsable. | `b/api/test_rbac_matrix.py::test_legacy_public_report_url_is_gone`, `::test_report_file_access_rules`, `::test_report_with_traversal_file_name_is_not_served`, `e2e/invalid-upload.spec.ts` (blob) | 🧪 |
| NF-05 | Les messages d'erreur sont des **chaînes** (le frontend affiche `detail`) et ne divulguent ni chemin serveur ni exception interne. | Assertions `isinstance(detail, str)` et `str(reports_dir) not in detail` dans `b/api/*` | 🧪 |
| NF-06 | **JWT** : HS256, expiration à 30 min. Les jetons expirés, falsifiés, signés avec `alg=none` ou avec une autre clé sont refusés (401). | `b/unit/test_jwt.py`, `b/api/test_auth.py::test_me_*` | 🧪 |
| NF-07 | **Mots de passe** : hachage bcrypt salé, jamais exposés par l'API. | `b/unit/test_jwt.py::test_password_hash_*`, `b/api/test_auth.py::test_me_returns_profile_without_password` | 🧪 |
| NF-08 | **Durcissement de la connexion** : message identique pour un compte inconnu et un mauvais mot de passe, limitation de débit, politique de mot de passe. | `b/api/test_auth.py::test_login_does_not_reveal_*`, `::test_login_is_rate_limited_*`, `::test_registration_rejects_weak_password` | ❌ BUG-10 |
| NF-09 | **Résilience IA** : sans clé OpenRouter ou si le service est en panne, le dépôt aboutit quand même grâce aux méthodes de repli. | `b/api/*` (OpenRouter et HF bouchonnés), `b/test_ai_member1.py` | ✅ (Membre 1) + 🧪 |
| NF-10 | **Tests hermétiques** : SQLite en mémoire avec clés étrangères actives, aucune connexion à PostgreSQL, aucun appel réseau, stockage `tmp_path`, bcrypt à 4 tours. | `b/conftest.py` | ✅ (configuration chargée lors de l'exécution des 60 tests) |
| NF-11 | **Robustesse du frontend** : pas de faux succès, validation conforme aux promesses de l'interface, pas de redirection ouverte, variable d'API cohérente avec Compose. | `f/SoutenanceRequestForm.test.tsx`, `f/EvaluationForm.test.tsx`, `f/login.test.tsx`, `f/PDFUpload.test.tsx`, `f/api.service.test.ts` | ❌ BUG-11 |
| NF-12 | **Infrastructure reproductible** : image PostgreSQL épinglée, healthcheck, backend démarré après une base saine, spécification `torch` entre guillemets. | `docker-compose.yml`, `backend/Dockerfile`, job CI `e2e` | Corrigé (BUG-12), 🧪 CI |
| NF-13 | **Routage** : aucune route n'en masque une autre et les URL appelées par le frontend existent. | `b/api/test_professor.py::test_assigned_soutenances_*`, `::test_frontend_trailing_slash_urls_are_redirected`, `::test_professor_evaluations_route_exists` | ❌ BUG-07 |

## 3. Registre des défauts

| ID | Gravité | Composant (propriétaire) | Décision | Preuve |
|---|---|---|---|---|
| BUG-01 | Haute | Auth (`crud_user.authenticate`, `get_current_user`) | xfail | `test_auth.py` (×2), `e2e/auth-roles.spec.ts` |
| BUG-02 | Haute | Dépôt PDF | **Corrigé** (`app/core/pdf_validation.py`) | `test_pdf_validation.py`, `test_upload.py` |
| BUG-03 | Moyenne | Nom de fichier dérivé du titre | **Corrigé** (`slugify_title`, `build_report_filename`, titre ≤ 350 → 400) | idem |
| BUG-04 | Moyenne | Fichier écrit avant le commit | **Corrigé** (fichier temporaire, une seule transaction, nettoyage) | `test_upload.py::test_*failure*` |
| BUG-05 | Haute | `/reports/*` public | **Corrigé** (`app/api/reports.py`, montages supprimés, frontend en blob authentifié) | `test_rbac_matrix.py`, `test_three_roles_flow.py` |
| BUG-06 | Moyenne | `require_student` = rôle minimum | **Corrigé** pour le dépôt (`require_student_only`) | `test_rbac_matrix.py::test_only_students_can_submit_a_request` |
| BUG-07 | Moyenne-haute | Routes professeur (`/{professor_id}` déclarée avant `/assigned-soutenances` et `/notifications`), `/evaluations/` absente, repli silencieux du tableau de bord sur des données fictives | xfail | `test_professor.py` (×3), `e2e/three-roles.spec.ts` |
| BUG-08 | Moyenne-haute | Machine à états (`reschedule`, jury vide, évaluation) | xfail | `test_manager_workflow.py` (×3), `test_professor.py` (×3) |
| BUG-09 | Moyenne | Aucune notification créée par le workflow | xfail | `test_manager_workflow.py` (×3) |
| BUG-10 | Basse-moyenne | Connexion : énumération de comptes, pas de limitation de débit, pas de politique de mot de passe | xfail | `test_auth.py` (×3) |
| BUG-11 | Moyenne | Frontend (formulaires, redirection, variable d'environnement) | `it.fails` / `test.fail` | `f/*.test.tsx` (×6), `e2e/invalid-upload.spec.ts` |
| BUG-12 | Basse | Infrastructure | **Corrigé** (hors périmètre strict, trivial et réversible) | revue de `docker-compose.yml` et du `Dockerfile` |
| NEW-01 | Moyenne | `PATCH /professors/notifications/{id}/read` : `NotificationSchema.creation_date` est typé `str` alors que le modèle renvoie un `datetime`. La validation de la réponse échoue, ce qui donne **500** alors que la mise à jour a déjà été validée en base. | xfail, **hypothèse issue de l'analyse du code, non exécutée** | `test_professor.py::test_mark_own_notification_as_read` |
| Stats | — | `/stats/` utilise `to_char()`, propre à PostgreSQL | Test marqué `postgres` (job CI dédié) | `test_rbac_matrix.py::test_stats_postgres` |

### Observations (non testées, à signaler aux propriétaires)

- **OBS-1** : `GET /professors/soutenances/{id}` prend la première ligne de jury de la soutenance. Avec plusieurs jurés, `juryRole` peut donc être celui d'un autre professeur.
- **OBS-2** : `AssignedSoutenanceSchema.domain` est un `str` obligatoire. Si `Student.major` vaut NULL (étudiant n'ayant jamais déposé, données de seed), la réponse provoque une erreur 500.
- **OBS-3** : en cas de conflit, les réponses 409 du workflow renvoient un `detail` sous forme d'objet (`{"message", "conflicts"}`). `updateDefenseDetails` affiche alors `[object Object]`.
- **OBS-4** : `LoggingMiddleware` appelle une dépendance FastAPI hors injection. L'identifiant utilisateur n'est donc jamais journalisé (l'échec est silencieux).
- **OBS-5** : `scripts/create_initial_data.py` crée `manager@example.com` **inactif**. Cela ne fonctionne aujourd'hui qu'à cause de BUG-01. Une fois BUG-01 corrigé, il faudra passer `is_active=True` (`seed_data.py` le fait déjà).
