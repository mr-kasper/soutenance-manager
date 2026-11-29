# Membre 2 - Planification et Workflow Metier

## 1. Besoins couverts

- Gerer les salles pour les soutenances.
- Gerer les disponibilites des professeurs.
- Detecter les conflits de date/heure/jury.
- Empêcher les doubles reservations de salles.
- Gerer l'annulation et le report des soutenances.
- Standardiser les etats du workflow.
- Conserver un historique complet des decisions.

## 2. Conception

### 2.1 Etats metier

- `pending`: demande soumise, en attente de decision manager.
- `accepted`: demande acceptee mais pas encore planifiee.
- `refused`: demande refusee.
- `scheduled`: soutenance planifiee (date + heure + salle).
- `evaluated`: soutenance evaluee.

Transitions appliquees:

- `pending -> accepted | refused`
- `accepted -> scheduled | refused`
- `refused -> pending`
- `scheduled -> pending | evaluated | refused`
- `evaluated ->` (terminal)

### 2.2 Nouvelles entites

- `rooms`: salles de soutenance.
- `professor_availabilities`: creneaux hebdomadaires de disponibilite.
- `defense_decision_history`: journal des transitions et actions metier.

### 2.3 Regles de validation

Lors de la planification (`scheduled`):

- date, heure et salle obligatoires,
- salle active obligatoire,
- salle non deja reservee au meme creneau,
- membre de jury non deja occupe au meme creneau,
- respect des disponibilites professeurs (si renseignees).

## 3. Realisation technique

### 3.1 Backend

- Mise a jour du modele `thesis_defenses`:
  - `room_id`, `cancellation_reason`.
- Ajout endpoints manager:
  - CRUD salles.
  - CRUD disponibilites professeurs.
- Ajout endpoints workflow soutenance:
  - lecture historique,
  - annulation,
  - report,
  - validation transitions + conflits sur patch planning.

### 3.2 Frontend

- Standardisation des statuts TypeScript.
- Passage du refus `declined` vers `refused`.
- Planification manager enrichie:
  - selection salle,
  - statut `scheduled` lors du planning.

## 4. Validation / Resultats attendus

- Les conflits renvoient HTTP `409` avec details de conflits.
- Les transitions invalides renvoient HTTP `400`.
- Les actions manager (annulation/report/changement d'etat) alimentent l'historique.
- Les soutenances planifiees/evaluees sont visibles dans la vue defenses manager.

## 5. Limites et points d'attention

- Le projet utilise `Base.metadata.create_all`: pour une base existante, il faut appliquer la migration SQL dediee.
- Les disponibilites sont hebdomadaires simples (jour + plage horaire), sans gestion des exceptions ponctuelles.
- L'evaluation est consideree comme etat terminal pour ce workflow.

## 6. Demonstration proposee

1. Creation de 2 salles.
2. Configuration de disponibilites pour 2 professeurs.
3. Acceptation puis planification d'une demande.
4. Tentative de planification en conflit (attendu: 409).
5. Annulation de la soutenance.
6. Report vers un autre creneau/salle.
7. Consultation de l'historique des decisions.
