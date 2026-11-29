# Rapport Technique & Synthèse — Contribution du Membre 2
## Projet : Soutenance Manager

**Membre :** Membre 2  
**Dépôt GitHub :** `mr-kasper/soutenance-manager`  
**Branche :** `main`  
**Commit :** `129eb1f`  
**Message du commit :** `FEAT: develop thesis defense workflow and management features`

---

# 1. Présentation générale & Besoins couverts

Dans le cadre du projet **Soutenance Manager**, la contribution du Membre 2 porte principalement sur le développement et l'amélioration du workflow complet de gestion des soutenances.

## 1.1. Objectifs généraux
L'objectif central est de consolider et sécuriser les fonctionnalités liées à la gestion des demandes, à la planification organisationnelle, à la gestion des professeurs et de leurs disponibilités, à l'attribution des salles, à l'évaluation et à la traçabilité des décisions.

Les travaux s'articulent autour de deux axes majeurs :
- **Backend :** amélioration des API, renforcement de la logique métier, création/évolution des modèles SQLAlchemy, schémas Pydantic, opérations CRUD et services.
- **Frontend :** refonte des interfaces, des composants React/Next.js, typage TypeScript et intégration complète avec les API REST.

## 1.2. Besoins fonctionnels et métier couverts
- Gérer les salles de soutenance.
- Gérer les créneaux de disponibilité des enseignants/professeurs.
- Détecter automatiquement les conflits de dates, créneaux horaires, enseignants et jurys.
- Empêcher les doubles réservations de salles.
- Offrir une gestion souple de l'annulation et du report de soutenance.
- Standardiser le cycle de vie et les états du workflow.
- Conserver un historique complet et inaltérable des décisions administratives.

---

# 2. Conception et Architecture du Workflow

## 2.1. États métier et machine à états

Le cycle de vie d'une soutenance est régit par 5 états principaux :

- `pending` : demande soumise par l'étudiant, en attente de décision administrative/manager.
- `accepted` : demande acceptée sur le principe, mais pas encore planifiée.
- `refused` : demande refusée.
- `scheduled` : soutenance officiellement planifiée (date, créneau horaire et salle attribués).
- `evaluated` : soutenance effectuée et évaluée par le jury.

### Transitions d'état autorisées

```text
       ┌───────────┐
       │  pending  │◄─────────────┐
       └─────┬─────┘              │
             │                    │
     ┌───────┴───────┐            │
     ▼               ▼            │
┌──────────┐   ┌──────────┐       │
│ accepted │   │  refused │───────┤
└────┬─────┘   └──────────┘       │
     │                            │
     ▼                            │
┌───────────┐                     │
│ scheduled │─────────────────────┘
└────┬──────┘
     │
     ▼
┌───────────┐
│ evaluated │  (État terminal)
└───────────┘
```

- `pending -> accepted | refused`
- `accepted -> scheduled | refused`
- `refused -> pending`
- `scheduled -> pending | evaluated | refused`
- `evaluated ->` (état terminal)

## 2.2. Nouvelles entités métier

1. **`rooms`** : représentation des salles utilisables pour les soutenances (nom, capacité, équipements, statut d'activité).
2. **`professor_availabilities`** : plages et créneaux hebdomadaires récurrents de disponibilité des enseignants.
3. **`defense_decision_history`** : journal d'audit traçant l'ensemble des transitions d'états, raisons d'annulation/report et décisions des gestionnaires.

## 2.3. Règles de validation et de planification

Lors du passage à l'état planifié (`scheduled`), les contraintes suivantes sont rigoureusement contrôlées :
- Date, créneau horaire et salle obligatoires.
- La salle sélectionnée doit être active.
- Aucune double réservation de la même salle sur un même créneau horaire.
- Aucun enseignant du jury ne peut être affecté à deux soutenances simultanées.
- Prise en compte des disponibilités renseignées par les professeurs (avertissement ou rejet si hors créneau).

---

# 3. Travail réalisé — Backend

## 3.1. Amélioration des API (`backend/app/api/`)

| Fichier | Travail réalisé |
|---|---|
| `auth.py` | Modifications liées à l'authentification et au contrôle d'accès. |
| `manager.py` | Extension des fonctionnalités de gestionnaire, gestion des demandes, CRUD salles et disponibilités. |
| `professor.py` | Amélioration des endpoints destinés aux professeurs (soutenances assignées, évaluations, disponibilités). |
| `student.py` | Modifications des endpoints étudiants pour le dépôt et le suivi des demandes. |
| `thesis_defense.py` | Développement du workflow central (historique, annulation, report, validation des transitions et gestion des conflits sur patch). |

## 3.2. Couche d'accès aux données CRUD (`backend/app/crud/`)

| Fichier | Description |
|---|---|
| `crud_professor.py` | Gestion de l'accès aux données professeurs et leurs disponibilités. |
| `crud_stats.py` | Calculs et agrégations des statistiques de soutenance. |
| `crud_student.py` | Opérations d'accès et d'update des étudiants. |
| `crud_thesis_defense.py` | Extension des requêtes de planification, annulation, filtres et vérification de conflits. |

## 3.3. Modèles de données SQLAlchemy (`backend/app/models/`)

### Nouveaux modèles créés

- **`defense_decision_history.py`** : modèle pour la traçabilité des décisions et de l'historique de soutenance.
- **`professor_availability.py`** : modèle pour les créneaux de disponibilité des enseignants.
- **`room.py`** : modèle de gestion des salles physiques ou virtuelles.

### Modèles existants mis à jour

- `__init__.py` : réexportation des nouveaux modèles.
- `professor.py` : ajouts des relations vers les disponibilités.
- `professor_evaluation.py` : ajustements des règles de notation.
- `thesis_defense.py` : ajout des champs `room_id`, `cancellation_reason` et liaisons associées.

## 3.4. Schémas de validation Pydantic (`backend/app/schemas/`)

- **Nouveaux schémas :** `defense_decision_history.py`, `professor_availability.py`, `room.py`.
- **Schémas modifiés :** `__init__.py`, `student.py`, `thesis_defense.py`.

## 3.5. Services métier & IA (`backend/app/services/`)

| Fichier | Description |
|---|---|
| `ai.py` | Service général d'aide à l'analyse contextuelle. |
| `jury_ai.py` | Algorithme d'assistance à la composition et recommandation de jurys. |

*Note : Les fonctionnalités dépendant d'API IA externes requièrent la configuration valide des clés d'environnement dans `.env`.*

## 3.6. Sécurité, Middlewares et Dépendances

- `backend/app/dependencies.py` : vérification des jetons et de l'authentification selon les rôles.
- `backend/app/middleware.py` : interception et sécurisation des requêtes transversales.

---

# 4. Travail réalisé — Frontend

## 4.1. Pages et interfaces modifiées (`frontend/app/`)

| Fichier | Travail réalisé |
|---|---|
| `dashboard/defenses/page.tsx` | Refonte de la vue d'ensemble des soutenances avec gestion des statuts. |
| `dashboard/layout.tsx` | Structuration de la navigation et du layout du tableau de bord. |
| `dashboard/manager/requests/page.tsx` | Enrichissement de l'interface de traitement des demandes et planification. |
| `dashboard/page.tsx` | Mise à jour des données synthétiques du dashboard général. |
| `professor/dashboard/page.tsx` | Espace dédié aux enseignants (soutenances assignées, avis, évaluations). |
| `globals.css` / `layout.tsx` | Ajustements d'affichage et réactivité de la mise en page. |

## 4.2. Composants React (`frontend/components/`)

- **Composants généraux :** `PDFUpload.tsx`, `RequestHistory.tsx`, `SoutenanceRequestForm.tsx`, `data-table.tsx`, `defenses-data-table.tsx`, `schedule-defense-sheet.tsx`, `withAuth.tsx`.
- **Composants professeurs :** `AssignedSoutenanceCard.tsx`, `EvaluationForm.tsx`, `NotificationCenter.tsx`, `ProfessorDashboard.tsx`, `SoutenanceDetailsModal.tsx`.

## 4.3. Intégration API & Configurations

- `frontend/services/api.ts` : synchronisation des appels REST Frontend/Backend.
- `frontend/types/soutenance.ts` : alignment des types TypeScript (`refused` au lieu de `declined`, statuts `scheduled`, `evaluated`, etc.).
- Fichiers de configuration mis à jour : `.eslintrc.json`, `.gitignore`, `next.config.js`, `postcss.config.js`, `tailwind.config.js`, `tsconfig.json`.

---

# 5. Base de données et Migrations

## 5.1. Script de migration SQL
**Fichier :** `backend/scripts/migrate_member2_workflow.sql`

Ce script permet de mettre à jour une base de données existante vers la nouvelle structure sans perte de données. Il initialise :
1. La table `rooms`.
2. La table `professor_availabilities`.
3. La table `defense_decision_history`.
4. Les colonnes supplémentaires dans `thesis_defenses` (`room_id`, `cancellation_reason`).

---

# 6. Tests, Validation et Qualité

## 6.1. Scripts de préparation et Seed
Pour faciliter l'exécution des tests fonctionnels et d'intégration, les scripts suivants ont été créés et ajustés :
- `backend/scripts/create_test_data.py`
- `backend/scripts/seed_comprehensive_data.py`
- `backend/seed_data.py`

## 6.2. Rapport d'exécution des 56 tests d'API Backend

Les tests ont été exécutés via des requêtes HTTP manuelles (`curl` / REST API).

### Résumé des résultats par module

| Module | Nombre de tests | Statut global |
|---|---:|---|
| Rooms | 9 | Validé |
| Professor Availabilities | 10 | Validé |
| Thesis Defenses | 9 | Validé |
| Jury / Suggestions | 3 | Validé |
| Cancellation / Rescheduling | 5 | Validé |
| Pending-Defense Cancellation | 3 | Validé |
| RBAC / Access Control | 4 | Validé |
| Students | 10 | Validé |
| Professors | 3 | Validé |
| **Total** | **56** | **100% Exécutés** |

---

### DÉTAIL DES SUITES DE TESTS

#### 1. Rooms — 9 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| R01 | Consulter la liste des salles (`GET`) | HTTP 200 |
| R02 | Consulter une salle existante (`GET`) | HTTP 200 |
| R03 | Créer une salle avec des données valides (`POST`) | HTTP 201 |
| R04 | Créer une salle avec un conflit de données (`POST`) | HTTP 409 |
| R05 | Rechercher une salle ou une ressource inexistante (`GET`) | HTTP 404 |
| R06 | Vérifier la validation des données d'une salle | Rejet conforme |
| R07 | Modifier une salle existante | Mis à jour |
| R08 | Supprimer une salle existante | Supprimé |
| R09 | Vérifier l'accès non autorisé à la gestion des salles | Accès refusé |

#### 2. Professor Availabilities — 10 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| A01 | Consulter les disponibilités d'un professeur (`GET`) | HTTP 200 |
| A02 | Créer une disponibilité avec le jour `Monday` (majuscule) (`POST`) | HTTP 422 (validation énumération) |
| A03 | Créer une disponibilité avec le jour `monday` (minuscule) (`POST`) | HTTP 201 (Créé, ID 1) |
| A04 | Envoyer une heure de début `14:00` et fin `10:00` (`POST`) | HTTP 400 (`start_time must be before end_time`) |
| A05 | Identifiants professeur différents entre chemin et corps | HTTP 400 |
| A06 | Requête visant une ressource inexistante | HTTP 404 |
| A07 | Supprimer une disponibilité (`DELETE`) | HTTP 204 |
| A08 | Consulter les disponibilités après création (`GET`) | HTTP 200 |
| A09 | Rejet d'une valeur de jour non conforme | HTTP 422 |
| A10 | Rejet de données horaires incohérentes | HTTP 400 |

#### 3. Thesis Defenses — 9 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| D01 | Consulter la liste des soutenances (`GET`) | HTTP 200 |
| D02 | Consulter une soutenance existante (`GET`) | HTTP 200 |
| D03 | Modifier une soutenance avec des données valides (`PATCH`) | HTTP 200 |
| D04 | Modifier une soutenance avec données métier invalides (`PATCH`) | HTTP 400 |
| D05 | Modifier une soutenance en provoquant un conflit (`PATCH`) | HTTP 409 |
| D06 | Validation des champs obligatoires | Validation OK |
| D07 | Traitement d'une soutenance inexistante | HTTP 404 |
| D08 | Cohérence des dates et des horaires | HTTP 400 si incohérent |
| D09 | Règles métier liées à la salle et au créneau | Conflit intercepté |

#### 4. Jury / Suggestions — 3 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| J01 | Demande de jury avec données invalides (`POST`) | HTTP 422 |
| J02 | Demande de jury valide (`POST`) | HTTP 200 |
| J03 | Consultation de l'historique des décisions (`GET`) | HTTP 200 |

#### 5. Cancellation / Rescheduling — 5 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| C01 | Annuler une soutenance | HTTP 200 |
| C02 | Reprogrammer une soutenance | HTTP 200 |
| C03 | Reprogrammer une soutenance avec données invalides | HTTP 400 |
| C04 | Annulation non autorisée ou non applicable | Interdit / Refusé |
| C05 | Reprogrammation en conflit de salle/temps | Conflit détecté |

#### 6. Pending-Defense Cancellation — 3 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| P01 | Annuler une soutenance en attente | Traité avec succès |
| P02 | Refus d'annulation si le statut ne le permet pas | Rejet conforme |
| P03 | Traitement d'une soutenance en attente inexistante | HTTP 404 |

#### 7. RBAC / Access Control — 4 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| RB01 | Accès à une ressource protégée sans authentification | HTTP 401 |
| RB02 | Accès à une ressource Manager par un non-manager | HTTP 403 |
| RB03 | Accès utilisateur authentifié et autorisé | HTTP 200 |
| RB04 | Contrôle d'accès inter-rôles | Sécurisé |

#### 8. Students — 10 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| S01 | Consulter la liste des étudiants | HTTP 200 |
| S02 | Consulter le détail d'un étudiant | HTTP 200 |
| S03 | Créer ou enregistrer un étudiant | Traité |
| S04 | Modifier les informations d'un étudiant | HTTP 200 |
| S05 | Traiter une demande d'approbation d'étudiant | HTTP 200 / 201 |
| S06 | Traiter une demande de rejet d'étudiant | HTTP 200 / 204 |
| S07 | Validation des données d'un étudiant | Validé |
| S08 | Traitement d'un étudiant inexistant | HTTP 404 |
| S09 | Contrôle d'accès aux opérations étudiant | HTTP 403 si non autorisé |
| S10 | Suppression ou changement d'état d'un étudiant | Traité |

#### 9. Professors — 3 tests
| ID | Scénario | Code / Résultat |
|---|---|---|
| PR01 | Liste des professeurs (`GET /api/v1/manager/professors`) | HTTP 200 (4 professeurs retournés) |
| PR02 | Création professeur avec nouvel email (`POST /api/v1/manager/professors`) | HTTP 201 (ID 12, `prof.newtest@example.com`) |
| PR03 | Création professeur avec email existant | HTTP 409 (`A user with this email already exists.`) |

---

### Synthèse des codes HTTP retournés lors des vérifications

| Code HTTP | Intitulé | Cas typiques d'usage |
|---|---|---|
| `200 OK` | Succès | Consultation, modification, annulation, report réussis |
| `201 Created` | Création effectuée | Ajout de salle, disponibilité, nouveau professeur |
| `204 No Content` | Requête traitée sans corps | Suppression réussie d'une disponibilité ou ressource |
| `400 Bad Request` | Erreur de logique métier | Heures inversées (`start >= end`), transition d'état invalide |
| `401 Unauthorized` | Non authentifié | Absence ou invalidité du token JWT |
| `403 Forbidden` | Accès refusé | Droits insuffisants (ex: étudiant tentant une action manager) |
| `404 Not Found` | Ressource introuvable | Identifiant invalide ou inistant |
| `409 Conflict` | Conflit d'état / d'accès | Salle ou jury indisponible sur le créneau, email en doublon |
| `422 Unprocessable` | Erreur de schéma Pydantic | Enum non respecté (`Monday` au lieu de `monday`) |

---

# 7. Sécurité et Gestion des Secrets

Afin d'assurer la sécurité des environnements de développement et de production :
- Les fichiers `.env` et `frontend/.env` ont été supprimés du suivi Git.
- Les fichiers modèles `.env.example` et `backend/.env.example` sont conservés.
- Règles de sécurité `.gitignore` appliquées :
```gitignore
# Secrets and environment variables
.env
.env.*
!.env.example
```
*Recommandation : Tout secret ou mot de passe ayant été commité antérieurement dans l'historique doit être réinitialisé.*

---

# 8. Gestion de versions avec Git & GitHub

L'ensemble du travail du Membre 2 a été livré via un commit unique et structuré sur la branche principale :

- **Dépôt Distant :** `https://github.com/mr-kasper/soutenance-manager`
- **Branche :** `main`
- **Commit Hash :** `129eb1f`
- **Message :** `FEAT: develop thesis defense workflow and management features`

### Métriques du Commit

| Indicateur | Valeur |
|---|---:|
| Fichiers touchés / créés | 62 |
| Lignes insérées | + 1 207 |
| Lignes supprimées | - 375 |
| Statut du Push | Réussi (`6c7ef90..129eb1f main -> main`) |

---

# 9. Scénario de Démonstration & Limites

## 9.1. Scénario de démonstration préconisé

1. **Salles :** Création de 2 salles (ex: `Salle A101`, `Amphi B`).
2. **Disponibilités :** Enregistrement des disponibilités de 2 enseignants.
3. **Planification :** Validation puis attribution d'une salle et date à une soutenance (`pending -> accepted -> scheduled`).
4. **Test de conflit :** Tentative de planification d'une deuxième soutenance au même créneau dans la même salle (Résultat attendu : HTTP `409 Conflict`).
5. **Annulation & Report :** Annulation motivée de la soutenance, puis report sur une autre date/salle.
6. **Audit :** Consultation de l'historique (`defense_decision_history`) pour vérifier la traçabilité.

## 9.2. Limites actuelles

- **Exceptions ponctuelles :** Les disponibilités professeurs sont gérées sous forme hebdomadaire récurrente (sans gestion fine des jours fériés ou congés spécifiques).
- **Finalité de l'évaluation :** L'état `evaluated` est considéré comme terminal dans cette version du workflow.

---

# 10. Conclusion

La contribution du Membre 2 a permis de doter le système **Soutenance Manager** d'un moteur de workflow robuste, traçable et sécurisé. 

L'ajout de la gestion des salles, des disponibilités et de l'historique des décisions, combiné à la validation stricte des conflits et à une suite de 56 tests d'API vérifiés, garantit une fondation solide pour la gestion des soutenances académiques.