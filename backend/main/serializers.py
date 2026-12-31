from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import ROLE_CHOICES, AchatHistorique, User


# --- Authentification -------------------------------------------------------


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Ajoute le rôle et le nom d'utilisateur dans le JWT pour le frontend."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["username"] = user.username
        return token


class RegisterSerializer(serializers.ModelSerializer):
    """Inscription d'un nouvel utilisateur et création automatique du compteur."""

    password = serializers.CharField(
        write_only=True,
        min_length=8,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    email = serializers.EmailField(required=True, allow_blank=False)
    role = serializers.ChoiceField(choices=ROLE_CHOICES)

    class Meta:
        model = User
        fields = ("id", "username", "email", "password", "role")
        read_only_fields = ("id",)
        extra_kwargs = {"password": {"write_only": True}}

    def validate_password(self, value):
        validate_password(value)
        return value

    @transaction.atomic
    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
            role=validated_data["role"],
        )


# --- Simulation -------------------------------------------------------------


class TrancheDetailSerializer(serializers.Serializer):
    tranche_nom = serializers.CharField(max_length=50)
    kwh_dans_tranche = serializers.FloatField(label="kWh consommés dans cette tranche")
    cout_ht_tranche = serializers.FloatField(label="Coût HT de la tranche")
    prix_unitaire_kwh = serializers.FloatField(label="Prix unitaire du kWh")


class RepartitionSerializer(serializers.Serializer):
    montant_saisi_valide = serializers.FloatField(label="Montant total validé")
    redevance = serializers.FloatField()
    taxe_communale = serializers.FloatField()
    tva = serializers.FloatField()
    achat_energie_ht_total = serializers.FloatField(label="Total énergie HT")


class SimulationOutputSerializer(serializers.Serializer):
    montant_saisi = serializers.FloatField(label="Montant FCFA entré")
    kwh_total_obtenus = serializers.FloatField(label="kWh totaux obtenus")
    taux_tva = serializers.FloatField(label="Taux de TVA appliqué (%)")
    repartition = RepartitionSerializer()
    tranches_details = TrancheDetailSerializer(many=True)


class SimulationInputSerializer(serializers.Serializer):
    montant_fcfa = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("100.00"),
        label="Montant en FCFA à recharger",
    )


# --- Historique -------------------------------------------------------------


class AchatHistoriqueSerializer(serializers.ModelSerializer):
    numero_compteur = serializers.CharField(
        source="compteur.numero_compteur", read_only=True
    )

    class Meta:
        model = AchatHistorique
        fields = (
            "numero_compteur",
            "montant_fcfa",
            "kwh_obtenus",
            "date_achat",
            "details_simulation",
        )
        read_only_fields = fields


# --- Recommandation ---------------------------------------------------------


class RecommandationOutputSerializer(serializers.Serializer):
    montant_suggere = serializers.FloatField(label="Montant d'achat suggéré (F CFA)")
    duree_recommandee = serializers.FloatField(
        label="Durée de vie estimée pour ce montant (jours)",
        required=False,
        allow_null=True,
    )
    message = serializers.CharField(label="Explication de la recommandation")
