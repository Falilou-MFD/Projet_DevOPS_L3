# Frontend Woyofal XAM-XAM

Application React 18 (Create React App) de simulation de recharges Woyofal.

## Démarrage local

Prérequis : Node.js 20+ et npm ; backend Django lancé sur `http://127.0.0.1:8000`.

```bash
npm ci
cp .env.example .env
npm start
```

L'application est accessible sur <http://localhost:3000>.

Variables d'environnement :

| Variable | Défaut (dev) | Description |
|---|---|---|
| `REACT_APP_API_URL` | `http://127.0.0.1:8000/api` | URL de base de l'API, préfixe `/api` inclus. En build de production, défaut `/api` (même origine via l'Ingress). |

## Scripts

```bash
npm start                         # serveur de développement
npm run lint                      # ESLint
CI=true npm test -- --watchAll=false
CI=true npm run build             # build de production dans build/
npm run format                    # Prettier
```

## Docker

Le `Dockerfile` réalise un build multi-étapes : `npm ci` + `npm run build`,
puis sert les fichiers statiques avec `nginxinc/nginx-unprivileged:1.27-alpine`
sur le port **8080** (endpoint de santé `/healthz`).

```bash
docker build --build-arg REACT_APP_API_URL=/api -t woyofal-frontend:local .
docker run --rm -p 3000:8080 woyofal-frontend:local
```

En développement via `docker compose` à la racine du dépôt, l'URL d'API est
`http://localhost:8000/api` ; en Kubernetes, le build utilise `/api` et
l'Ingress route `/api` vers le backend.
