# Audit technique — Woyofal XAM-XAM

**Date :** 31 décembre 2026  
**Périmètre :** branche `travail-final` du dépôt `Falilou-MFD/Projet_DevOPS_L3`  
**Axes :** DevOps (Docker, Kubernetes, CI/CD, configuration), backend Django/DRF,
frontend React, logique métier et sécurité.

## 1. Synthèse

Le projet est une application de simulation de recharges Woyofal composée d'un
frontend React 18, d'une API Django/DRF avec JWT, de PostgreSQL, d'images Docker
et de manifestes Kubernetes. Les technologies ont été conservées.

L'état initial **ne permettait pas un déploiement fiable de bout en bout** :
routes API incohérentes entre l'Ingress et Django, URL backend codée en dur dans
React, migrations et barème absents du dépôt, erreurs de calcul sur les tranches,
recommandation qui enregistrait de faux achats, secrets commités et manifestes
PostgreSQL incohérents. La majorité de ces défauts est corrigée et couverte par
des tests. Les points résiduels (rotation des secrets, images à pousser, TLS,
heuristique vs vrai ML) sont listés en section 5.

Légende : **Critique** = empêche le fonctionnement ou corrompt les données ;
**Élevée** = risque sécurité/déploiement majeur ; **Moyenne** = qualité,
maintenabilité, expérience utilisateur.

## 2. Constats détaillés

### 2.1 Bloquants fonctionnels et données

| # | Criticité | Constat initial | Preuve | Correctif appliqué |
|---|---|---|---|---|
| F1 | Critique | L'Ingress route `/api` vers Django sans réécriture, mais Django n'exposait que `/auth/...`, `/simulation/`, etc. Tous les appels de production renvoyaient 404. | `k8s/ingress.yaml` (`path: /api`) vs `backend/backend/urls.py` (`include("main.urls")` à la racine) | Toutes les routes API sont montées sous `/api/` dans `backend/urls.py` ; `main/urls.py` ne contient que les chemins relatifs. Santé : `/api/health/` et `/api/health/ready/`. Test dédié vérifiant que `/simulation/` sans préfixe renvoie 404. |
| F2 | Critique | Le frontend appelait `http://127.0.0.1:8000/` en dur, sans préfixe `/api`, et ignorait `REACT_APP_API_URL`. En conteneur/K8s, le navigateur appelait donc le localhost du poste client. | `frontend/src/api/axios.js:5` ; `frontend/.env` contenait `REACT_APP_API_URL=http://localhost:3000` et `REACT_APP_MOCK_API=true` (non implémenté) | URL résolue par `REACT_APP_API_URL`, avec défaut `/api` en production et `http://127.0.0.1:8000/api` en développement. Build Docker paramétré par `ARG REACT_APP_API_URL=/api`. `.env` suivi supprimé, remplacé par `.env.example`. |
| F3 | Critique | Aucune migration n'était versionnée (`migrations/` dans `.gitignore`) et aucun barème Tarif/Tranche n'était fourni. Sur une base neuve : pas de tables ; à l'inscription, le signal ne trouvait aucun tarif et laissait l'utilisateur sans compteur. | `backend/.gitignore:14` ; absence de `main/migrations/` ; `signals.py` faisait un simple `print` puis `return` | Migrations `0001_initial` et `0002_seed_tarifs` créées et suivies. Le signal lève désormais une erreur explicite si le tarif est absent (plus d'utilisateur orphelin). Le conteneur backend exécute `manage.py migrate` au démarrage (`entrypoint.sh`). |
| F4 | Critique | Calcul des tranches erroné : `limite_kwh_max` (limite cumulée, ex. 150 puis 350 kWh) était utilisée comme une quantité achetée par tranche (150 + 350 + 10 000). Le montant total n'était pas toujours intégralement affecté et les arrondis flottants pouvaient créer des écarts au centime. | `backend/main/services.py:55-74` ; modèle `Tranche.limite_kwh_max` | Réécriture en `Decimal` (`ROUND_HALF_UP`) : capacité de chaque palier = limite − limite précédente, dernière tranche ouverte, TVA = complément exact pour que `redevance + taxe + TVA + HT = montant saisi`. Libellés clarifiés (`T1 (0-150 kWh)`, `T3 (> 350 kWh)`). Tests sur 2 000 F, 17 032 F (limite exacte), 50 000 F (3 tranches), MT et HT. |
| F5 | Critique | La recommandation comparait un objet `Tarif` à des chaînes (`== 'Industriel'`), donc tombait toujours sur le profil par défaut (3 000 F / 7 kWh). De plus, chaque `GET /ml/recommandation/` appelait `simuler_recharge()` et **enregistrait un faux achat dans l'historique**. | `backend/main/ml_service.py:19-40,64` ; `services.py:134` | Profil déterminé via `user.get_role_display()`. Séparation `calculer_recharge()` (sans écriture) / `simuler_recharge()` (persistante) ; la recommandation n'écrit plus rien. Tests pour les profils Particulier et Industriel + vérification que l'historique reste vide. |
| F6 | Critique | Le frontend lisait `resultat.kwh_obtenus` (inexistant, le backend renvoie `kwh_total_obtenus`) et `resultat.taux_tva` (absent) : affichage `undefined` / `NaN%`, prix moyen non calculé. | `frontend/src/components/Simulation.js:93,107,115` vs `serializers.py:59-69` | `SimulationOutputSerializer` expose `taux_tva` ; le composant utilise `kwh_total_obtenus` et `taux_tva`, affiche l'énergie obtenue et un prix moyen robuste. Test React dédié. |

### 2.2 Sécurité et configuration

| # | Criticité | Constat initial | Preuve | Correctif appliqué |
|---|---|---|---|---|
| S1 | Critique | Secrets réels commités : mot de passe PostgreSQL `admin123`, clé Django, identifiants pgAdmin `pgadmin@example.com` / `supersecret` (base64). `SECRET_KEY` et `DEBUG=True`, `ALLOWED_HOSTS=["*"]` étaient codés en dur ; la variable `DJANGO_SECRET_KEY` injectée par Kubernetes était ignorée. | `k8s/secret-postgres.yaml`, `k8s/pgadmin.yaml:11-12`, `backend/backend/settings.py:24-29` | Manifestes de secrets supprimés du dépôt au profit de `k8s/examples/secrets.example.yaml`. `settings.py` lit `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, CORS, CSRF, durées JWT et options TLS dans l'environnement ; refuse de démarrer avec `DEBUG=false` sans clé. Déploiements K8s : `DJANGO_DEBUG=false`, hôtes/CORS restreints. |
| S2 | Élevée | `pgAdmin` était exposé via Ingress avec des identifiants par défaut connus et l'image `latest`. | `k8s/pgadmin.yaml` | Secret externe `pgadmin-secret`, image épinglée `dpage/pgadmin4:8.14`, stratégie `Recreate` (PVC RWO), ressources et probes. Documentation : outil optionnel à retirer/protéger en production. |
| S3 | Élevée | L'endpoint `/api/health/` ne testait pas la base ; utilisé comme readiness et liveness, il masquait une base indisponible. | `backend/main/urls.py:7-8`, `k8s/backend-deployment.yaml:42-53` | `HealthAPIView` (liveness) et `ReadinessAPIView` (vérifie la connexion DB, 503 sinon) ; probes K8s distinctes + `startupProbe`. |
| S4 | Élevée | Les vues renvoyaient `str(e)` au client, y compris pour des erreurs 500 (fuite d'informations internes). | `backend/main/views.py:61-63,115-119` | Exceptions métier typées (`SimulationError`, `MontantInsuffisantError`, `CompteurIntrouvableError`, `ConfigurationTarifError`) renvoyées en 400 ; erreurs inattendues journalisées, message générique 500. |
| S5 | Moyenne | Inscription sans validation de mot de passe (longueur minimale uniquement côté HTML), email facultatif côté API. | `backend/main/serializers.py:11-31` | `validate_password` de Django, `min_length=8`, email obligatoire, création transactionnelle. |
| S6 | Moyenne | Jetons JWT stockés dans `localStorage` et décodage du rôle inexistant (le JWT ne contenait pas de claim `role`, le frontend utilisait un mauvais import `jwt-decode`). | `frontend/src/context/AuthContext.jsx:3,31-38` | Claim `role`/`username` ajouté via `CustomTokenObtainPairSerializer` ; `jwtDecode` importé correctement et rôle initialisé depuis le jeton. Le stockage `localStorage` est conservé (voir limites). |

### 2.3 DevOps, conteneurs et Kubernetes

| # | Criticité | Constat initial | Preuve | Correctif appliqué |
|---|---|---|---|---|
| D1 | Élevée | `docker-compose.yml` frontend cassé : contexte `..`, `dockerfile: docker/Dockerfile` inexistant, port 80 alors que l'environnement décrit `REACT_APP_API_URL=http://localhost:5000/api` ; aucun compose backend/base. | `frontend/docker-compose.yml` | Compose racine fonctionnel : `db` (PostgreSQL 15 avec healthcheck et volume), `backend` (build + migrations + healthcheck), `frontend` (build arg API + healthcheck). Ancien compose frontend supprimé ; `.env.example` racine ajouté. |
| D2 | Élevée | StatefulSet PostgreSQL en **2 réplicas sans réplication** : deux bases divergentes ; le backend ne pointait que sur `postgres-0`. Un PVC statique `pgdata-postgres-0` et un PV `hostPath` doublonnaient le `volumeClaimTemplate` du StatefulSet. | `k8s/postgres-statefulset.yaml:21` ; `k8s/pg-pv-pvc.yaml` | `replicas: 1`, `PGDATA` dans un sous-répertoire, probes avec base ciblée, ressources, PVC dynamique via `volumeClaimTemplates`. `pg-pv-pvc.yaml` supprimé. |
| D3 | Élevée | Images Kubernetes non reproductibles : backend `v3`, frontend `latest`, `imagePullPolicy: Always` ; aucun `resources`, contexte de sécurité, ni stratégie de rollout. | `k8s/*-deployment.yaml` | Tags `v4` (`IfNotPresent`), requêtes/limites CPU-mémoire, `runAsNonRoot`, `allowPrivilegeEscalation: false`, `capabilities.drop: ALL`, `automountServiceAccountToken: false`, RollingUpdate, `startupProbe`. Images non poussées depuis l'audit (action requise). |
| D4 | Élevée | Image backend : conteneur exécuté en root, `requirements.txt` encodé UTF-16, dépendances non épinglées (`gunicorn`, `psycopg2-binary`), aucun `migrate` au démarrage. | `backend/Dockerfile`, `backend/requirements.txt` | Requis convertis en UTF-8 et épinglés ; image multi-étapes avec utilisateur numérique non-root `10001`, `HEALTHCHECK`, `entrypoint.sh` (migrations puis Gunicorn). |
| D5 | Moyenne | Image frontend : `npm install` au lieu de `npm ci`, Nginx root sur le port 80, pas de `.dockerignore`, `manifest.json` référencé mais absent, ancien `.env` embarqué. | `frontend/Dockerfile`, `public/index.html:10` | `npm ci`, build avec `CI=true`, `nginxinc/nginx-unprivileged:1.27-alpine` sur 8080, `server_tokens off`, en-têtes de sécurité, cache adapté, `/healthz`, `.dockerignore`, `manifest.json` recréé. |
| D6 | Moyenne | Aucune CI, aucun test backend, aucun test frontend, `tests.py` vide. | `backend/main/tests.py`, absence de `.github/` | 22 tests backend (PostgreSQL/SQLite), 3 tests React, workflow GitHub Actions : check, migrations à jour, tests backend avec PostgreSQL 15, lint/test/build frontend, build des deux images Docker. |
| D7 | Moyenne | Documentation inexistante (README racine d'une ligne) et README frontend au format Markdown cassé (blocs de code échappés, mode mock inexistant, ports/endpoints faux). | `README.md`, `frontend/README.md` | README racine complet (architecture, dev local, Docker Compose, API, barème, Kubernetes, sécurité), README frontend et `k8s/README.md` réécrits. |
| D8 | Faible | Fichiers morts frontend avec imports cassés (`routes.js` vers des pages inexistantes, `ThemeContext.js` vers `../themes/theme`, thème inutilisé). | `frontend/src/routes.js`, `src/context/ThemeContext.js`, `src/theme/*` | Fichiers supprimés. |

### 2.4 Frontend et qualité

| # | Criticité | Constat initial | Preuve | Correctif appliqué |
|---|---|---|---|---|
| Q1 | Moyenne | Intercepteur Axios : `error.response.status` plantait sur une erreur réseau (`error.response` absent) ; pas de mutualisation des refresh concurrents ; boucle possible sur `/login`. | `frontend/src/api/axios.js:30` | Accès optionnel `error.response?.status`, refresh unique partagé (`refreshPromise`), redirection `/login` protégée, nettoyage de session. |
| Q2 | Faible | `useEffect` avec fonction externe sans dépendance (avertissements ESLint/CI), `console.error`, clé d'index, texte Markdown `**...**` affiché littéralement, logo en chemin relatif `./logo.png`. | `Historique.js`, `Recommandation.js`, `Layout.js` | Hooks `useCallback`, dépendances correctes, logs console retirés, clés stables, texte nettoyé, logo en chemin absolu `/logo.png`. Titre « Recommandation personnalisée » au lieu de « Machine Learning ». |
| Q3 | Faible | CSS : styles de bouton en ligne dupliqués, titre de résultat sans mise en forme dédiée. | `Simulation.js` | Classe `.primary-button` et `.resultat-kwh` ajoutées dans `App.css`. |

## 3. Vérifications réalisées

| Vérification | Résultat |
|---|---|
| `python manage.py check` (SQLite, `DEBUG=false`) | OK, aucun problème |
| `python manage.py makemigrations --check --dry-run` | OK, aucune migration manquante |
| `python manage.py test main` | **22 tests OK** (tarifs seed, inscription/compteur, JWT + claim rôle, refresh, routes protégées, santé, calculs BT/MT/HT, limites, frais insuffisants, historique isolé, recommandation sans pollution) |
| `npm run lint` | OK (aucune erreur/avertissement ESLint) |
| `CI=true npm test -- --watchAll=false` | **3 tests OK** (affichage kWh/TVA/tranches, erreur backend, montant < 100) |
| `CI=true npm run build` (`REACT_APP_API_URL=/api`) | OK, build de production compilé sans avertissement |
| `docker compose config --quiet` | OK |
| `docker compose build` + test d'intégration HTTP | Voir section 4 |

## 4. Validation conteneurisée

Test d'intégration exécuté sur une base PostgreSQL neuve (`docker compose down -v`
puis `docker compose up -d`) :

| Vérification | Résultat |
|---|---|
| `docker compose build` | Images backend et frontend construites avec succès (`npm ci` inclus) |
| `docker compose up -d` | `db`, `backend` et `frontend` démarrés et `healthy` ; migrations `0001` et `0002_seed_tarifs` appliquées automatiquement |
| `GET http://localhost:8000/api/health/` | `200 {"status":"ok"}` |
| `GET http://localhost:8000/api/health/ready/` | `200 {"status":"ok","database":"ok"}` |
| `GET http://localhost:3000/` et `/healthz` | `200` (HTML React) et `ok` |
| Route sans préfixe `/simulation/` | `404` (confirme le montage sous `/api/`) |
| Inscription / validation mot de passe / login JWT | `201` puis `400` sur mot de passe court ; jetons avec claims `role=P` et `username` ; refresh `200` |
| Simulation 50 000 F (profil Particulier) | `200`, `354.619 kWh`, TVA `18 %`, 3 tranches, somme des composantes = `50 000,00 FCFA` |
| Montants invalides (50 F et 100 F) | `400` : minimum 100 F et frais fixes non couverts |
| Recommandations Particulier / Commercial / Industriel | `5 000 F`, `3 000 F`, `25 000 F` ; message UTF-8 correct ; deux appels successifs ne créent aucun achat (historique inchangé : 1 achat) |

## 5. Points résiduels et recommandations

1. **Rotation des secrets obligatoire** : les anciennes valeurs (`admin123`,
   clé Django, identifiants pgAdmin) restent dans l'historique Git et doivent
   être considérées comme compromises. Changez-les sur tout environnement
   existant ; nettoyer l'historique (`git filter-repo`) si le dépôt est public.
2. **Images non publiées** : les manifestes K8s pointent vers `:v4`. Il faut
   reconstruire et pousser les images (ou adapter les références) avant
   `kubectl apply -k k8s/`. Un cluster existant peut conserver l'ancien PVC
   `pgdata-postgres-0` : vérifiez l'état du StatefulSet/PVC lors de la migration.
3. **Pas de TLS dans l'Ingress fourni** : acceptable pour un cluster local
   (`woyofalxamxam.local`), à compléter par cert-manager et
   `DJANGO_SECURE_SSL_REDIRECT=true` en production.
4. **Recommandation heuristique** : `PredictionService` applique des règles
   métier par rôle ; `RecommandationML` n'est pas entraîné ni utilisé. Une vraie
   prédiction nécessiterait un historique suffisant, un pipeline d'entraînement
   et un suivi de version du modèle.
5. **JWT dans `localStorage`** : simplicité conservée, mais vulnérable en cas
   de XSS. Une évolution vers des cookies `HttpOnly`/`SameSite` + CSRF est
   recommandée pour une mise en production réelle. Pas de rotation/blacklist
   des refresh tokens (7 jours par défaut).
6. **Frontend CRA 5** : `react-scripts` fonctionne (lint, tests, build OK) mais
   accumule des dépendances dépréciées et des alertes `npm`. Une migration vers
   Vite ou Next.js serait un chantier séparé, hors du périmètre « conserver les
   technologies ».
7. **Migrations au démarrage avec 2 réplicas backend** : le risque de course est
   faible mais réel lors d'un déploiement simultané. Pour une production à fort
   trafic, déplacer `migrate` dans un Job Kubernetes unique ou désactiver
   l'exécution automatique dans l'entrypoint.
8. **Exploitation** : pas de sauvegarde/restauration PostgreSQL automatisée, ni
   de métriques Prometheus/alerting, ni de tests de charge. À prévoir pour un
   environnement réel.
9. **Modèle métier simplifié** : un seul compteur par utilisateur
   (`OneToOneField`), pas de pagination de l'historique, barème de démonstration
   à valider avec les tarifs Senelec en vigueur.
