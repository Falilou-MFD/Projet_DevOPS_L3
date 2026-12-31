"""Initialise les tarifs et tranches nécessaires au fonctionnement de l'application.

Les valeurs reprennent le barème de démonstration présent dans la base
historique du projet (BT/MT/HT). Elles doivent être validées avec les tarifs
Senelec en vigueur avant toute utilisation réelle.
"""

from decimal import Decimal

from django.db import migrations

TARIFS = [
    {
        "nom": "Basse Tension Résidentiel",
        "redevance_fixe": Decimal("463.00"),
        "taxe_communale_fixe": Decimal("462.00"),
        "tva_pourcentage": Decimal("18.00"),
        "tranches": [
            {"ordre": 1, "limite_kwh_max": 150, "prix_kwh": Decimal("91.00")},
            {"ordre": 2, "limite_kwh_max": 350, "prix_kwh": Decimal("136.00")},
            {"ordre": 3, "limite_kwh_max": 10000, "prix_kwh": Decimal("160.00")},
        ],
    },
    {
        "nom": "Moyenne Tension Commercial",
        "redevance_fixe": Decimal("1000.00"),
        "taxe_communale_fixe": Decimal("950.00"),
        "tva_pourcentage": Decimal("18.00"),
        "tranches": [
            {"ordre": 1, "limite_kwh_max": 500, "prix_kwh": Decimal("200.00")},
        ],
    },
    {
        "nom": "Haute Tension Industrie",
        "redevance_fixe": Decimal("2000.00"),
        "taxe_communale_fixe": Decimal("1500.00"),
        "tva_pourcentage": Decimal("20.00"),
        "tranches": [
            {"ordre": 1, "limite_kwh_max": 10000, "prix_kwh": Decimal("160.00")},
        ],
    },
]


def seed_tarifs(apps, schema_editor):
    Tarif = apps.get_model("main", "Tarif")
    Tranche = apps.get_model("main", "Tranche")

    for definition in TARIFS:
        tarif, created = Tarif.objects.get_or_create(
            nom=definition["nom"],
            defaults={
                "redevance_fixe": definition["redevance_fixe"],
                "taxe_communale_fixe": definition["taxe_communale_fixe"],
                "tva_pourcentage": definition["tva_pourcentage"],
            },
        )
        if not created and tarif.tranches.exists():
            continue

        for tranche in definition["tranches"]:
            Tranche.objects.get_or_create(
                tarif=tarif,
                ordre=tranche["ordre"],
                defaults={
                    "limite_kwh_max": tranche["limite_kwh_max"],
                    "prix_kwh": tranche["prix_kwh"],
                },
            )


class Migration(migrations.Migration):

    dependencies = [
        ("main", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_tarifs, migrations.RunPython.noop),
    ]
