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

Ce module est le **registre interne** : une interface inspirée de MCP,
qui ne parle pas elle-même le protocole MCP. Depuis la v0.6.0,
l'exposition officielle est assurée par le serveur MCP séparé
(`mcp-server/`, SDK officiel) qui consomme l'API REST et ce registre —
voir [Serveur MCP officiel](serveur-mcp.md). Le registre reste la
source du contrat métier : permissions et approbations y sont
appliquées côté serveur, quel que soit le canal d'invocation.

## Voie d'évolution

Conserver `ToolDefinition` comme contrat métier. Les ressources et
prompts MCP, ainsi qu'une découverte enrichie, pourront être ajoutés
au serveur officiel sans toucher au registre.
