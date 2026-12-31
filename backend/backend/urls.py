"""Routage racine du backend Woyofal XAM-XAM."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # Toutes les routes publiques de l'API sont exposées sous /api/.
    # C'est cohérent avec l'Ingress Kubernetes qui route /api vers le backend
    # sans réécrire le chemin, et avec le build React qui appelle /api.
    path("api/", include("main.urls")),
]
