# Contribuer à agentique-lab

Merci de contribuer. Le projet privilégie un code **lisible, modulaire et testé** plutôt qu'une abstraction prématurée.

## Préparer l'environnement

Suivez le démarrage local du [README](README.md), puis créez une branche courte et descriptive.

## Conventions de code

- Une responsabilité claire par module, fonction et composant.
- Noms explicites ; commentaires réservés aux décisions ou mécanismes non évidents.
- Python typé, formaté avec Ruff, vérifié avec mypy.
- React découpé en composants, hooks et services ; pas de composant monolithique.
- Aucun secret dans le code, les tests, les logs ou les captures.
- Toute action sensible doit passer par une permission et une approbation explicite.
- Les réponses RAG doivent conserver leurs citations et leur provenance.
- Les appels LLM restent côté backend et doivent avoir un repli testable.

## Vérifications avant pull request

```bash
cd backend
ruff check .
ruff format --check .
mypy app
pytest -q

cd ../frontend
npm ci
npm run lint
npm test
npm run build

cd ..
docker compose config --quiet
```

## Pull requests

Expliquez le problème, la solution, les tests exécutés et les limites restantes. Ajoutez une capture pour tout changement d'interface. Les petites pull requests relues facilement sont préférables aux changements massifs.
