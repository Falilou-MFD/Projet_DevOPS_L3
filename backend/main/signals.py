import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Compteur, Tarif, User

logger = logging.getLogger(__name__)

# Correspondance entre le rôle utilisateur et le nom du tarif initialisé par
# la migration de données ``0002_seed_tarifs``.
ROLE_TO_TARIF_MAP = {
    "P": "Basse Tension Résidentiel",
    "C": "Moyenne Tension Commercial",
    "I": "Haute Tension Industrie",
}


@receiver(post_save, sender=User)
def create_user_compteur(sender, instance, created, **kwargs):
    """Crée automatiquement le compteur associé au nouveau client."""
    if not created or kwargs.get("raw"):
        return

    tarif_nom = ROLE_TO_TARIF_MAP.get(instance.role)
    if not tarif_nom:
        raise RuntimeError(f"Rôle utilisateur inconnu : {instance.role}")

    try:
        tarif_associe = Tarif.objects.get(nom=tarif_nom)
    except Tarif.DoesNotExist as exc:
        logger.error("Tarif initial manquant : %s", tarif_nom)
        raise RuntimeError(
            f"Le tarif '{tarif_nom}' est absent. Appliquez les migrations."
        ) from exc

    Compteur.objects.create(
        user=instance,
        numero_compteur=f"WOY{instance.id:06}",
        type_compteur=tarif_associe,
    )
