# Module outils de type MCP

## Rôle

Exposer des capacités d'agent avec un contrat explicite : nom, description, schéma, permission, approbation et trace.

## Outils fournis

| Outil | Permission | Approbation | Effet |
|---|---|---|---|
| `rag.search` | lecture | non | recherche citée |
| `incident.analyze` | lecture | non | crée un diagnostic en mémoire |
| `tasks.summary` | lecture | non | résume les tâches |
| `incident.approve_fix` | écriture | oui | marque un diagnostic approuvé |

## Flux de contrôle

```mermaid
flowchart TD
    Call["Invocation"] --> Registry["Registre"]
    Registry --> Permission["Permission"]
    Permission --> Approval{"Approbation requise ?"}
    Approval -->|Manquante| Deny["403 + audit"]
    Approval -->|Présente ou inutile| Handler["Handler métier"]
    Handler --> Result["Résultat + audit + événement"]
```

## Limite importante

Ce module est une **interface inspirée de MCP**, pas un serveur MCP officiel complet. Il ne gère pas encore :

- le transport JSON-RPC MCP ;
- l'initialisation et la négociation de capacités ;
- les ressources et prompts MCP ;
- l'authentification d'un client MCP externe.

## Voie d'évolution

Conserver `ToolDefinition` comme contrat métier, puis ajouter un adaptateur fondé sur le SDK MCP officiel qui traduit découverte et invocation MCP vers le registre existant. Les permissions et approbations doivent rester appliquées côté serveur.
