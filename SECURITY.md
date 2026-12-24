# Sécurité

## Signaler une vulnérabilité

N'ouvrez pas d'issue publique contenant un secret, une clé API ou un exploit utilisable contre un déploiement tiers. Contactez le mainteneur par un canal privé ou utilisez les rapports de sécurité GitHub si l'option est activée sur le dépôt.

## Principes du prototype

- Aucun secret dans le dépôt ; les clés passent par les variables d'environnement backend.
- Le frontend ne reçoit jamais `MISTRAL_API_KEY`.
- Les outils sensibles exigent une approbation humaine explicite.
- Aucune exécution arbitraire de code ou de commande n'est exposée.
- Les entrées sont validées et bornées par Pydantic.
- L'état est en mémoire : ce prototype n'est pas prêt pour un déploiement public multi-utilisateur sans authentification, persistance, quotas et durcissement réseau.
