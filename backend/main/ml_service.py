"""Service de recommandation Woyofal.

Il s'agit d'une heuristique par profil de client (règles métier), et non d'un
modèle de machine learning entraîné. Le nom historique ``PredictionService``
est conservé pour ne pas casser les imports existants.
"""

from decimal import Decimal, ROUND_HALF_UP

from .services import SimulationError, SimulationService

# (montant d'achat suggéré en FCFA, consommation quotidienne estimée en kWh)
REGLES_PAR_ROLE = {
    "Particulier": (Decimal("5000"), Decimal("10")),
    "Commercial": (Decimal("3000"), Decimal("7")),
    "Industriel": (Decimal("25000"), Decimal("40")),
}
REGLE_PAR_DEFAUT = REGLES_PAR_ROLE["Commercial"]


class PredictionService:
    """Fournit un montant suggéré et une durée de vie estimée par profil."""

    def __init__(self, user):
        self.user = user
        self.type_utilisateur = user.get_role_display()
        self.montant_suggere_base, self.conso_quotidienne_kwh = REGLES_PAR_ROLE.get(
            self.type_utilisateur, REGLE_PAR_DEFAUT
        )

    def predire_montant_achat(self):
        return float(self.montant_suggere_base)

    def recommander_duree_vie(self, montant_saisi):
        """Estime la durée de vie sans enregistrer de faux achat dans l'historique."""
        if montant_saisi is None or montant_saisi <= 0:
            return 0.0
        if self.conso_quotidienne_kwh <= 0:
            return 0.0

        try:
            kwh_achetes, _, _, _ = SimulationService(self.user).calculer_recharge(
                montant_saisi
            )
        except SimulationError:
            return None

        duree = (Decimal(kwh_achetes) / self.conso_quotidienne_kwh).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        return float(duree)
