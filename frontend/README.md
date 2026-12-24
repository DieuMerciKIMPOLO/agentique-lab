# Frontend React

Interface française du prototype `agentique-lab`, construite avec Vite et React.

## Rôle

- présenter l'architecture et l'état du backend ;
- envoyer des tours vocaux texte ou dictés ;
- suivre et annuler les tâches ;
- analyser et approuver des incidents ;
- interroger le RAG et afficher les citations ;
- invoquer les outils selon leurs permissions ;
- afficher le journal d'événements ;
- afficher le panneau d'observabilité « Santé du harness ».

## Organisation

| Dossier | Responsabilité |
|---|---|
| `src/components/` | panneaux UI spécialisés |
| `src/hooks/` | chargement des données et WebSocket |
| `src/services/` | client HTTP/WebSocket |
| `src/lib/` | fonctions pures et tests unitaires |
| `src/test/` | setup commun Testing Library |
| `src/App.jsx` | composition de la page |
| `src/styles.css` | design responsive |

## Configuration

```bash
VITE_API_URL=http://localhost:8000 npm run dev
```

`VITE_API_URL` est publique. Ne jamais y placer de secret ni de clé Mistral.

## Commandes

```bash
npm ci
npm run dev
npm run lint
npm run test:unit
npm run test:components
npm test
npm run build
npm run preview
```

## Étendre

Créer un composant spécialisé, placer les appels réseau dans `src/services/api.js`, extraire l'état réutilisable dans un hook et ajouter un test unitaire pour toute fonction pure importante et un test de composant pour les interactions critiques.
