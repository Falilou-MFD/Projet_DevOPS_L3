from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    CustomTokenObtainPairView,
    HealthAPIView,
    HistoriqueAPIView,
    ReadinessAPIView,
    RecommandationAPIView,
    RegisterAPIView,
    SimulationAPIView,
)

urlpatterns = [
    # Authentification
    path("auth/register/", RegisterAPIView.as_view(), name="register"),
    path("auth/login/", CustomTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),

    # Logique métier
    path("simulation/", SimulationAPIView.as_view(), name="simulation"),
    path("historique/", HistoriqueAPIView.as_view(), name="historique"),
    path("ml/recommandation/", RecommandationAPIView.as_view(), name="ml-recommandation"),

    # Santé (liveness / readiness Kubernetes)
    path("health/", HealthAPIView.as_view(), name="health"),
    path("health/ready/", ReadinessAPIView.as_view(), name="health-ready"),
]
