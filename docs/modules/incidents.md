# Module incidents data

## Rôle

Transformer des logs bruts en diagnostic structuré, prudent et auditable.

## Entrées

- titre ;
- logs texte, limités à 100 000 caractères ;
- session optionnelle ;
- demande d'enrichissement LLM optionnelle.

## Sorties

- catégorie et diagnostic ;
- cause probable ;
- lignes de preuve ;
- confiance ;
- correctif proposé ;
- plan de validation ;
- statut d'approbation ;
- enrichissement LLM éventuel avec indication de repli.

## Flux

```mermaid
flowchart TD
    Logs["Logs"] --> Signatures["Signatures connues"]
    Signatures --> Match{"Correspondance ?"}
    Match -->|Oui| Diagnosis["Diagnostic + preuves"]
    Match -->|Non| Unknown["Cause indéterminée + collecte à faire"]
    Diagnosis --> Approval["Approbation humaine"]
    Unknown --> Approval
    Approval --> State["Approuvé ou rejeté"]
```

## Fichiers

- `backend/app/incidents.py` : règles et exemples.
- `backend/app/services/incident_service.py` : création, enrichissement, décision.
- `backend/app/api/incidents.py` : routes.
- `frontend/src/components/IncidentPanel.jsx` : interface.

## Tester et étendre

Ajouter une signature dans `RULES`, un exemple si utile, puis un test qui vérifie catégorie, preuves, confiance et approbation. Éviter les règles trop larges qui produisent de faux diagnostics.
