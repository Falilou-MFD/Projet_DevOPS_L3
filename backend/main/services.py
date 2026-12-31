"""Logique de simulation tarifaire Woyofal.

Les calculs monétaires sont effectués en ``Decimal`` afin d'éviter les erreurs
d'arrondi des flottants. Les tranches sont des paliers progressifs : la limite
``limite_kwh_max`` est une consommation cumulée maximale, pas une quantité à
acheter séparément. La dernière tranche est considérée comme ouverte (au-delà
de la limite précédente), ce qui garantit que tout le montant est affecté.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction

from .models import AchatHistorique, Compteur, Tranche

CENT = Decimal("0.01")
MILLI = Decimal("0.001")


class SimulationError(Exception):
    """Erreur métier de simulation à exposer proprement au client."""


class MontantInsuffisantError(SimulationError):
    """Le montant ne couvre pas les frais fixes."""


class CompteurIntrouvableError(SimulationError):
    """Aucun compteur n'est associé à l'utilisateur."""


class ConfigurationTarifError(SimulationError):
    """Le barème du tarif est incomplet ou incohérent."""


def _money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _kwh(value):
    return Decimal(value).quantize(MILLI, rounding=ROUND_HALF_UP)


class SimulationService:
    """Simule une recharge et enregistre l'achat dans l'historique."""

    def __init__(self, user):
        try:
            self.compteur = Compteur.objects.select_related("type_compteur").get(
                user=user
            )
        except Compteur.DoesNotExist as exc:
            raise CompteurIntrouvableError(
                "Compteur ou Tarif non trouvé pour cet utilisateur."
            ) from exc

        self.tarif = self.compteur.type_compteur
        self.tranches = list(
            Tranche.objects.filter(tarif=self.tarif).order_by("ordre")
        )

    def _calculer_frais_fixes(self):
        redevance = Decimal(self.tarif.redevance_fixe)
        taxe = Decimal(self.tarif.taxe_communale_fixe)
        if redevance < 0 or taxe < 0:
            raise ConfigurationTarifError("Les frais fixes du tarif sont invalides.")
        return _money(redevance + taxe), _money(redevance), _money(taxe)

    @staticmethod
    def _libelle_tranche(ordre, precedent, limite, est_derniere, nb_tranches):
        if not est_derniere:
            return f"T{ordre} ({int(precedent)}-{int(limite)} kWh)"
        if nb_tranches == 1:
            return f"T{ordre} (tarif unique)"
        return f"T{ordre} (> {int(precedent)} kWh)"

    def _simuler_achat_kwh(self, montant_net_ht):
        """Répartit un montant HT entre les tranches progressives du tarif."""
        if not self.tranches:
            raise ConfigurationTarifError(
                "Aucune tranche tarifaire n'est configurée pour ce tarif."
            )

        montant_restant = Decimal(montant_net_ht)
        kwh_total = Decimal("0")
        montant_energie_ht_total = Decimal("0")
        tranches_utilisees = []

        precedent = Decimal("0")
        nb_tranches = len(self.tranches)

        for index, tranche in enumerate(self.tranches):
            prix_kwh = Decimal(tranche.prix_kwh)
            if prix_kwh <= 0:
                raise ConfigurationTarifError(
                    f"Le prix de la tranche T{tranche.ordre} doit être positif."
                )

            est_derniere = index == nb_tranches - 1
            limite = Decimal(tranche.limite_kwh_max)

            if est_derniere:
                # Dernière tranche ouverte : tout le reliquat est consommé.
                kwh_achetes = montant_restant / prix_kwh
                montant_depense = montant_restant
                montant_restant = Decimal("0")
            else:
                if limite <= precedent:
                    raise ConfigurationTarifError(
                        "Les limites des tranches doivent être strictement croissantes."
                    )
                capacite = limite - precedent
                cout_total_tranche = capacite * prix_kwh

                if montant_restant >= cout_total_tranche:
                    kwh_achetes = capacite
                    montant_depense = cout_total_tranche
                    montant_restant -= cout_total_tranche
                else:
                    kwh_achetes = montant_restant / prix_kwh
                    montant_depense = montant_restant
                    montant_restant = Decimal("0")

            if kwh_achetes > 0:
                kwh_total += kwh_achetes
                montant_energie_ht_total += montant_depense
                tranches_utilisees.append(
                    {
                        "tranche_nom": self._libelle_tranche(
                            tranche.ordre,
                            precedent,
                            limite,
                            est_derniere,
                            nb_tranches,
                        ),
                        "kwh_dans_tranche": float(_kwh(kwh_achetes)),
                        "cout_ht_tranche": float(_money(montant_depense)),
                        "prix_unitaire_kwh": float(_money(prix_kwh)),
                    }
                )

            if montant_restant <= 0:
                break
            precedent = limite

        return _kwh(kwh_total), _money(montant_energie_ht_total), tranches_utilisees

    def calculer_recharge(self, montant_saisi):
        """Calcule la recharge sans écriture en base (utilisable par les devis)."""
        try:
            montant = _money(Decimal(str(montant_saisi)))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise SimulationError("Montant de recharge invalide.") from exc

        frais_fixes_total, redevance, taxe = self._calculer_frais_fixes()

        montant_energie_ttc = montant - frais_fixes_total
        if montant_energie_ttc <= 0:
            raise MontantInsuffisantError(
                "Le montant est insuffisant pour couvrir les frais fixes."
            )

        taux_tva = Decimal(self.tarif.tva_pourcentage or 0)
        if taux_tva < 0:
            raise ConfigurationTarifError("Le taux de TVA du tarif est invalide.")
        tva_rate = taux_tva / Decimal("100")

        # On arrondit d'abord le HT, puis la TVA est le complément exact au centime
        # près : HT + TVA = montant après frais fixes.
        montant_energie_ht = _money(montant_energie_ttc / (Decimal("1") + tva_rate))
        tva_montant = _money(montant_energie_ttc - montant_energie_ht)

        kwh_total, montant_energie_ht_simule, tranches_details = (
            self._simuler_achat_kwh(montant_energie_ht)
        )

        repartition = {
            "montant_saisi_valide": float(montant),
            "redevance": float(redevance),
            "taxe_communale": float(taxe),
            "tva": float(tva_montant),
            "achat_energie_ht_total": float(montant_energie_ht_simule),
        }

        return kwh_total, repartition, tranches_details, float(taux_tva)

    @transaction.atomic
    def simuler_recharge(self, montant_saisi):
        """Calcule la recharge puis enregistre l'achat simulé dans l'historique."""
        kwh_total, repartition, tranches_details, taux_tva = self.calculer_recharge(
            montant_saisi
        )

        AchatHistorique.objects.create(
            compteur=self.compteur,
            montant_fcfa=_money(Decimal(str(montant_saisi))),
            kwh_obtenus=kwh_total,
            details_simulation={
                "repartition": repartition,
                "tranches_details": tranches_details,
                "taux_tva": taux_tva,
            },
        )

        return kwh_total, repartition, tranches_details, taux_tva
