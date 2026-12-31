#!/bin/sh
set -eu

# Les migrations incluent l'initialisation des tarifs et tranches (0002_seed_tarifs).
# En cas de base pas encore prête, Kubernetes redémarre le pod (CrashLoopBackOff
# temporaire) et Docker Compose attend le healthcheck de PostgreSQL.
python manage.py migrate --noinput

exec "$@"
