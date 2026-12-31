# Déploiement Kubernetes

Les manifestes sont regroupés via `kustomization.yaml` et supposent :

- un Ingress Controller Nginx (`ingressClassName: nginx`) ;
- une StorageClass nommée `standard` pour PostgreSQL (à adapter dans
  `postgres-statefulset.yaml`) ;
- les secrets `woyofalxamxam-secrets` et `pgadmin-secret` créés **hors dépôt**
  (voir `examples/secrets.example.yaml` et le README racine).

```bash
kubectl apply -f namespace.yaml
# Créer les secrets (voir README racine)
kubectl apply -k .
kubectl -n woyofalxamxam get pods,svc,ingress,pvc
```

Composants :

- `postgres-statefulset.yaml` : PostgreSQL 15, **1 réplica** (aucune réplication
  configurée), volume persistant dynamique de 10 Gi, probes `pg_isready`.
- `backend-deployment.yaml` : 2 réplicas Gunicorn non-root, probes
  `/api/health/` (liveness/startup) et `/api/health/ready/` (readiness),
  ressources et contexte de sécurité restrictifs. Les migrations sont exécutées
  au démarrage du conteneur (`entrypoint.sh`).
- `frontend-deployment.yaml` : 2 réplicas Nginx non privilégié (port 8080),
  probe `/healthz`.
- `ingress.yaml` : route `/api` vers le backend (sans réécriture, Django sert
  `/api/...`) et `/` vers le frontend.
- `pgadmin.yaml` : outil d'administration optionnel ; à retirer ou protéger
  (TLS, accès restreint) en production.

Images : reconstruire et pousser `stevenszane/woyofalxamxam-backend:v4` et
`stevenszane/woyofalxamxam-frontend:v4` (ou adapter les noms dans les
déploiements) avant `kubectl apply`.
