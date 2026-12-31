import logging

from django.db import connection
from django.db.utils import OperationalError
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .ml_service import PredictionService
from .models import AchatHistorique
from .serializers import (
    AchatHistoriqueSerializer,
    CustomTokenObtainPairSerializer,
    RecommandationOutputSerializer,
    RegisterSerializer,
    SimulationInputSerializer,
    SimulationOutputSerializer,
)
from .services import SimulationError, SimulationService

logger = logging.getLogger(__name__)


# --- Santé ------------------------------------------------------------------


class HealthAPIView(APIView):
    """Liveness : vérifie uniquement que le processus répond."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class ReadinessAPIView(APIView):
    """Readiness : vérifie que le processus et la base de données répondent."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        try:
            connection.ensure_connection()
        except OperationalError:
            logger.exception("Base de données indisponible lors du readiness check")
            return Response(
                {"status": "error", "database": "unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"status": "ok", "database": "ok"}, status=status.HTTP_200_OK)


# --- Authentification -------------------------------------------------------


class RegisterAPIView(generics.CreateAPIView):
    """Endpoint d'inscription d'un nouvel utilisateur."""

    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


# --- Simulation -------------------------------------------------------------


class SimulationAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        input_serializer = SimulationInputSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        montant_saisi = input_serializer.validated_data["montant_fcfa"]

        try:
            kwh_total, repartition, tranches_details, taux_tva = (
                SimulationService(request.user).simuler_recharge(montant_saisi)
            )
        except SimulationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Erreur inattendue pendant la simulation")
            return Response(
                {"error": "Une erreur interne est survenue pendant la simulation."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        final_response_data = {
            "montant_saisi": montant_saisi,
            "kwh_total_obtenus": kwh_total,
            "taux_tva": taux_tva,
            "repartition": repartition,
            "tranches_details": tranches_details,
        }
        output_serializer = SimulationOutputSerializer(data=final_response_data)
        output_serializer.is_valid(raise_exception=True)
        return Response(output_serializer.data, status=status.HTTP_200_OK)


# --- Historique -------------------------------------------------------------


class HistoriqueAPIView(generics.ListAPIView):
    """Liste l'historique des achats de l'utilisateur connecté uniquement."""

    serializer_class = AchatHistoriqueSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return AchatHistorique.objects.filter(
            compteur__user=self.request.user
        ).select_related("compteur")


# --- Recommandation ---------------------------------------------------------


class RecommandationAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        try:
            service = PredictionService(request.user)
            montant_suggere = service.predire_montant_achat()
            duree_estimee = service.recommander_duree_vie(montant_suggere)
        except SimulationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Erreur inattendue pendant la recommandation")
            return Response(
                {
                    "error": "Impossible de générer une recommandation pour le moment."
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        message = (
            f"Basé sur votre profil {service.type_utilisateur.lower()}, "
            f"nous vous recommandons {montant_suggere:.0f} F CFA."
        )
        if duree_estimee is not None:
            message += f" Cet achat devrait durer environ {duree_estimee:g} jours."

        response_data = {
            "montant_suggere": montant_suggere,
            "duree_recommandee": duree_estimee,
            "message": message,
        }
        output_serializer = RecommandationOutputSerializer(data=response_data)
        output_serializer.is_valid(raise_exception=True)
        return Response(output_serializer.data, status=status.HTTP_200_OK)
