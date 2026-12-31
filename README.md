# Woyofal XAM-XAM

Application de simulation de recharges électriques prépayées Woyofal (Senelec) :
un frontend **React 18**, une API **Django / Django REST Framework** avec
authentification **JWT**, une base **PostgreSQL**, et un déploiement **Docker /
Kubernetes**.

> 📋 L'audit technique complet (constats, criticité, correctifs et points
> résiduels) est disponible dans [`AUDIT.md`](AUDIT.md).

## Architecture

```text
Utilisateur
    │
    ▼
Nginx (React build, port 8080 en conteneur / 80 via Service K8s)
    │  /api/*
    ▼
Ingress Kubernetes ──► Service backend:8000 (Gunicorn + Django)
                             │
                             ▼
                      Service postgres:5432 (StatefulSet, PVC 10 Gi)
```

- Toutes les routes de l'API sont exposées sous `/api/`.
- En production derrière l'Ingress, le frontend appelle `/api` (même origine).
- En développement, le frontend appelle `http://127.0.0.1:8000/api`.

## Démarrage rapide avec Docker Compose

Prérequis : Docker Engine récent avec le plugin Compose.

```bash
cp .env.example .env
# Éditez .env : remplacez POSTGRES_PASSWORD et DJANGO_SECRET_KEY
docker compose up --build -d
docker compose ps
```

- Application : <http://localhost:3000>
- API / santé : <http://localhost:8000/api/health/> et <http://localhost:8000/api/health/ready/>
- PostgreSQL : `localhost:5432` (identifiants dans `.env`)

Au démarrage, le backend exécute automatiquement `manage.py migrate`, ce qui
crée le schéma **et initialise les tarifs/tranches** (migration de données
`main.0002_seed_tarifs`).

Commandes utiles :

```bash
docker compose logs -f backend
docker compose down          # conserve la base (volume postgres_data)
docker compose down -v       # supprime aussi la base
```

## Développement local sans conteneur backend/frontend

Prérequis : Python 3.11+, Node.js 20+, PostgreSQL 15 (ou `docker compose up -d db`).

### 1. Base de données

```bash
docker compose up -d db
```

### 2. Backend Django

```bash
cd backend
python -m venv .venv
# Windows PowerShell : .venv\Scripts\Activate.ps1
# Linux/macOS        : source .venv/bin/activate
pip install -r requirements.txt

# Variables d'environnement (exemple PowerShell)
$env:DJANGO_DEBUG="true"
$env:DATABASE_NAME="woyofal_db"
$env:DATABASE_USER="woyofal"
$env:DATABASE_PASSWORD="woyofal_dev_password"
$env:DATABASE_HOST="localhost"
$env:DATABASE_PORT="5432"

python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Pour lancer les tests sans PostgreSQL :

```bash
DB_ENGINE=django.db.backends.sqlite3 DATABASE_NAME=:memory: python manage.py test main
```

### 3. Frontend React

```bash
cd frontend
npm ci
cp .env.example .env     # REACT_APP_API_URL=http://127.0.0.1:8000/api
npm start                # http://localhost:3000
```

## Tests et qualité

```bash
# Backend (22 tests : tarifs, auth JWT, simulation, historique, recommandation, santé)
cd backend
python manage.py test main -v 2

# Frontend
cd frontend
npm run lint
CI=true npm test -- --watchAll=false
CI=true npm run build
```

La CI GitHub Actions (`.github/workflows/ci.yml`) exécute ces vérifications
avec PostgreSQL 15, puis construit les deux images Docker.

## API

Base : `/api`

| Méthode | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/health/` | Non | Liveness (processus) |
| `GET` | `/health/ready/` | Non | Readiness (processus + base de données) |
| `POST` | `/auth/register/` | Non | Inscription (`username`, `email`, `password`, `role` : `P`, `C`, `I`) |
| `POST` | `/auth/login/` | Non | JWT `access` + `refresh` (claims `role`, `username`) |
| `POST` | `/auth/token/refresh/` | Non | Renouvellement de l'`access` token |
| `POST` | `/simulation/` | JWT | Simule et enregistre un achat (`montant_fcfa` ≥ 100) |
| `GET` | `/historique/` | JWT | Historique du compteur de l'utilisateur connecté |
| `GET` | `/ml/recommandation/` | JWT | Montant conseillé et durée de vie estimée |

Exemple de réponse de simulation :

```json
{
  "montant_saisi": 50000.0,
  "kwh_total_obtenus": 354.619,
  "taux_tva": 18.0,
  "repartition": {
    "montant_saisi_valide": 50000.0,
    "redevance": 463.0,
    "taxe_communale": 462.0,
    "tva": 7486.02,
    "achat_energie_ht_total": 41588.98
  },
  "tranches_details": [
    {
      "tranche_nom": "T1 (0-150 kWh)",
      "kwh_dans_tranche": 150.0,
      "cout_ht_tranche": 13650.0,
      "prix_unitaire_kwh": 91.0
    },
    {
      "tranche_nom": "T2 (150-350 kWh)",
      "kwh_dans_tranche": 200.0,
      "cout_ht_tranche": 27200.0,
      "prix_unitaire_kwh": 136.0
    },
    {
      "tranche_nom": "T3 (> 350 kWh)",
      "kwh_dans_tranche": 4.619,
      "cout_ht_tranche": 738.98,
      "prix_unitaire_kwh": 160.0
    }
  ]
}
```

### Barème initial

La migration `0002_seed_tarifs` initialise les tarifs de démonstration suivants
(issus de la base historique du projet, **à valider avec les tarifs Senelec en
vigueur** avant toute utilisation réelle) :

| Tarif | Rôle | Redevance | Taxe communale | TVA | Tranches (limite cumulée, prix) |
|---|---|---:|---:|---:|---|
| Basse Tension Résidentiel | `P` | 463 F | 462 F | 18 % | 150 kWh à 91 F ; 350 kWh à 136 F ; au-delà à 160 F |
| Moyenne Tension Commercial | `C` | 1 000 F | 950 F | 18 % | tarif unique 200 F/kWh |
| Haute Tension Industrie | `I` | 2 000 F | 1 500 F | 20 % | tarif unique 160 F/kWh |

Les montants sont calculés en `Decimal` : déduction des frais fixes, TVA sur
l'énergie, puis allocation progressive par tranches. La somme
`redevance + taxe + TVA + achat HT` est égale au montant saisi.

## Déploiement Kubernetes

Les manifestes sont dans [`k8s/`](k8s/) (Kustomize). Prérequis : un cluster
avec un Ingress Controller Nginx et une StorageClass `standard` (adaptable dans
`k8s/postgres-statefulset.yaml`).

### 1. Construire et publier les images

Les manifestes référencent `stevenszane/woyofalxamxam-backend:v4` et
`stevenszane/woyofalxamxam-frontend:v4`. Adaptez le registry si besoin :

```bash
docker build -t stevenszane/woyofalxamxam-backend:v4 ./backend
docker build --build-arg REACT_APP_API_URL=/api \
  -t stevenszane/woyofalxamxam-frontend:v4 ./frontend
docker push stevenszane/woyofalxamxam-backend:v4
docker push stevenszane/woyofalxamxam-frontend:v4
```

### 2. Créer le namespace et les secrets (hors dépôt)

```bash
kubectl apply -f k8s/namespace.yaml

kubectl -n woyofalxamxam create secret generic woyofalxamxam-secrets \
  --from-literal=POSTGRES_PASSWORD='<mot-de-passe-solide>' \
  --from-literal=DJANGO_SECRET_KEY="$(openssl rand -base64 48)"

# Optionnel (pgAdmin)
kubectl -n woyofalxamxam create secret generic pgadmin-secret \
  --from-literal=PGADMIN_EMAIL='admin@example.com' \
  --from-literal=PGADMIN_PASSWORD='<mot-de-passe-solide>'
```

Un modèle sans valeurs réelles se trouve dans
[`k8s/examples/secrets.example.yaml`](k8s/examples/secrets.example.yaml).
**Ne committez jamais de vrai secret.** Si d'anciens secrets ont été poussés
sur le dépôt, changez-les (voir `AUDIT.md`).

### 3. Déployer

```bash
kubectl apply -k k8s/
kubectl -n woyofalxamxam rollout status statefulset/postgres
kubectl -n woyofalxamxam rollout status deployment/backend
kubectl -n woyofalxamxam rollout status deployment/frontend
```

Ajoutez `woyofalxamxam.local` (et éventuellement `pgadmin.local`) dans votre
fichier `hosts` vers l'IP de l'Ingress, puis ouvrez
<http://woyofalxamxam.local>. Vérifications :

```bash
curl http://woyofalxamxam.local/api/health/
curl http://woyofalxamxam.local/api/health/ready/
```

> ⚠️ `pgAdmin` est un outil d'administration optionnel, sans TLS dans ces
> manifestes. Supprimez `k8s/pgadmin.yaml` de `kustomization.yaml` ou
> n'exposez pas son Ingress en production. Pour un déploiement public, ajoutez
> TLS (cert-manager) et définissez `DJANGO_SECURE_SSL_REDIRECT=true`.

## Sécurité et limites connues

- Toutes les valeurs sensibles passent par des variables d'environnement ;
  `DJANGO_DEBUG=false` impose `DJANGO_SECRET_KEY`.
- Les JWT sont stockés dans `localStorage` côté navigateur (choix conservé pour
  ne pas modifier l'architecture d'authentification). Une migration vers des
  cookies `HttpOnly` serait préférable pour un contexte à fort enjeu XSS.
- La « recommandation ML » est une heuristique par rôle (règles IF/ELSE), pas un
  modèle entraîné ; le modèle `RecommandationML` n'est pas utilisé.
- Les images Docker et les manifestes fournis n'ont pas été poussés/déployés
  depuis cet environnement : remplacez les tags `v4` après publication.
