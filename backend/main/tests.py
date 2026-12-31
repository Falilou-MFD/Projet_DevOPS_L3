from decimal import Decimal

import jwt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase

from .models import AchatHistorique, Compteur, Tarif, Tranche
from .services import (
    CompteurIntrouvableError,
    MontantInsuffisantError,
    SimulationService,
)

User = get_user_model()


def create_user(username, role="P", password="MotDePasseSolide123!"):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password=password,
        role=role,
    )


class TarifSeedTests(TestCase):
    def test_tarifs_et_tranches_initiaux_existent(self):
        self.assertEqual(Tarif.objects.count(), 3)
        attendus = {
            "Basse Tension Résidentiel": 3,
            "Moyenne Tension Commercial": 1,
            "Haute Tension Industrie": 1,
        }
        for nom, nb_tranches in attendus.items():
            tarif = Tarif.objects.get(nom=nom)
            self.assertEqual(tarif.tranches.count(), nb_tranches)

    def test_barème_basse_tension(self):
        tarif = Tarif.objects.get(nom="Basse Tension Résidentiel")
        self.assertEqual(tarif.redevance_fixe, Decimal("463.00"))
        self.assertEqual(tarif.taxe_communale_fixe, Decimal("462.00"))
        self.assertEqual(tarif.tva_pourcentage, Decimal("18.00"))
        tranches = list(tarif.tranches.order_by("ordre"))
        self.assertEqual(
            [(t.ordre, t.limite_kwh_max, t.prix_kwh) for t in tranches],
            [
                (1, 150, Decimal("91.00")),
                (2, 350, Decimal("136.00")),
                (3, 10000, Decimal("160.00")),
            ],
        )


class AuthApiTests(APITestCase):
    def test_inscription_cree_utilisateur_et_compteur(self):
        payload = {
            "username": "nouveau",
            "email": "nouveau@example.com",
            "password": "MotDePasseSolide123!",
            "role": "C",
        }
        response = self.client.post("/api/auth/register/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotIn("password", response.data)

        user = User.objects.get(username="nouveau")
        self.assertEqual(user.role, "C")
        self.assertTrue(Compteur.objects.filter(user=user).exists())
        self.assertEqual(
            user.compteur.type_compteur.nom, "Moyenne Tension Commercial"
        )

    def test_inscription_refuse_mot_de_passe_faible(self):
        payload = {
            "username": "faible",
            "email": "faible@example.com",
            "password": "12345678",
            "role": "P",
        }
        response = self.client.post("/api/auth/register/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(username="faible").exists())

    def test_login_et_claim_role_dans_le_jwt(self):
        create_user("alice", role="I")
        response = self.client.post(
            "/api/auth/login/",
            {"username": "alice", "password": "MotDePasseSolide123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

        decoded = jwt.decode(
            response.data["access"], settings.SECRET_KEY, algorithms=["HS256"]
        )
        self.assertEqual(decoded["role"], "I")
        self.assertEqual(decoded["username"], "alice")

    def test_refresh_token(self):
        create_user("bob")
        login = self.client.post(
            "/api/auth/login/",
            {"username": "bob", "password": "MotDePasseSolide123!"},
            format="json",
        )
        response = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": login.data["refresh"]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)

    def test_routes_protegees_exigent_authentification(self):
        for url in ("/api/simulation/", "/api/historique/", "/api/ml/recommandation/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_health_public(self):
        for url in ("/api/health/", "/api/health/ready/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["status"], "ok")


class SimulationServiceTests(TestCase):
    def setUp(self):
        self.particulier = create_user("part")
        self.commercial = create_user("comm", role="C")
        self.industriel = create_user("indus", role="I")

    def test_montant_sous_la_premiere_tranche(self):
        kwh, repartition, details, taux = SimulationService(
            self.particulier
        ).calculer_recharge(Decimal("2000"))

        self.assertEqual(kwh, Decimal("10.011"))
        self.assertEqual(taux, 18.0)
        self.assertEqual(
            repartition,
            {
                "montant_saisi_valide": 2000.0,
                "redevance": 463.0,
                "taxe_communale": 462.0,
                "tva": 163.98,
                "achat_energie_ht_total": 911.02,
            },
        )
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0]["tranche_nom"], "T1 (0-150 kWh)")
        self.assertEqual(details[0]["kwh_dans_tranche"], 10.011)
        self.assertEqual(details[0]["cout_ht_tranche"], 911.02)
        self.assertEqual(details[0]["prix_unitaire_kwh"], 91.0)

    def test_montant_traversant_les_trois_tranches(self):
        kwh, repartition, details, _ = SimulationService(
            self.particulier
        ).calculer_recharge(Decimal("50000"))

        self.assertEqual(kwh, Decimal("354.619"))
        self.assertEqual(repartition["achat_energie_ht_total"], 41588.98)
        self.assertEqual(repartition["tva"], 7486.02)
        self.assertEqual(repartition["redevance"], 463.0)
        self.assertEqual(repartition["taxe_communale"], 462.0)

        total = (
            repartition["redevance"]
            + repartition["taxe_communale"]
            + repartition["tva"]
            + repartition["achat_energie_ht_total"]
        )
        self.assertAlmostEqual(total, 50000.0, places=2)

        self.assertEqual(
            [(d["tranche_nom"], d["prix_unitaire_kwh"]) for d in details],
            [
                ("T1 (0-150 kWh)", 91.0),
                ("T2 (150-350 kWh)", 136.0),
                ("T3 (> 350 kWh)", 160.0),
            ],
        )
        self.assertEqual(details[0]["kwh_dans_tranche"], 150.0)
        self.assertEqual(details[0]["cout_ht_tranche"], 13650.0)
        self.assertEqual(details[1]["kwh_dans_tranche"], 200.0)
        self.assertEqual(details[1]["cout_ht_tranche"], 27200.0)
        self.assertEqual(details[2]["kwh_dans_tranche"], 4.619)
        self.assertAlmostEqual(
            sum(d["cout_ht_tranche"] for d in details), 41588.98, places=2
        )

    def test_montant_juste_sur_une_limite(self):
        # 925 + 1.18 * (150 * 91) = 17032 F CFA
        kwh, repartition, details, _ = SimulationService(
            self.particulier
        ).calculer_recharge(Decimal("17032"))
        self.assertEqual(kwh, Decimal("150.000"))
        self.assertEqual(len(details), 1)
        self.assertEqual(repartition["achat_energie_ht_total"], 13650.0)

    def test_montant_insuffisant_pour_frais_fixes(self):
        with self.assertRaises(MontantInsuffisantError):
            SimulationService(self.particulier).simuler_recharge(Decimal("900"))
        self.assertEqual(AchatHistorique.objects.count(), 0)

    def test_utilisateur_sans_compteur(self):
        self.particulier.compteur.delete()
        with self.assertRaises(CompteurIntrouvableError):
            SimulationService(self.particulier)

    def test_simulation_enregistre_achat_en_decimal(self):
        kwh, _, details, taux = SimulationService(
            self.particulier
        ).simuler_recharge(Decimal("2000"))
        achat = AchatHistorique.objects.get()
        self.assertEqual(achat.compteur.user, self.particulier)
        self.assertEqual(achat.montant_fcfa, Decimal("2000.00"))
        self.assertEqual(achat.kwh_obtenus, Decimal("10.011"))
        self.assertEqual(achat.details_simulation["taux_tva"], 18.0)
        self.assertEqual(len(achat.details_simulation["tranches_details"]), 1)

    def test_tarif_commercial(self):
        kwh, repartition, details, _ = SimulationService(
            self.commercial
        ).calculer_recharge(Decimal("10000"))
        self.assertEqual(kwh, Decimal("34.110"))
        self.assertEqual(repartition["redevance"], 1000.0)
        self.assertEqual(repartition["taxe_communale"], 950.0)
        self.assertEqual(repartition["achat_energie_ht_total"], 6822.03)
        self.assertEqual(repartition["tva"], 1227.97)
        self.assertEqual(details[0]["tranche_nom"], "T1 (tarif unique)")
        self.assertEqual(details[0]["prix_unitaire_kwh"], 200.0)

    def test_tarif_industriel(self):
        kwh, repartition, _, _ = SimulationService(
            self.industriel
        ).calculer_recharge(Decimal("30000"))
        self.assertEqual(kwh, Decimal("138.021"))
        self.assertEqual(repartition["redevance"], 2000.0)
        self.assertEqual(repartition["taxe_communale"], 1500.0)
        self.assertEqual(repartition["achat_energie_ht_total"], 22083.33)
        self.assertEqual(repartition["tva"], 4416.67)


class SimulationApiTests(APITestCase):
    def setUp(self):
        self.particulier = create_user("part")
        self.industriel = create_user("indus", role="I")

    def test_simulation_api_retourne_les_champs_attendus(self):
        self.client.force_authenticate(self.particulier)
        response = self.client.post(
            "/api/simulation/", {"montant_fcfa": "50000.00"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["kwh_total_obtenus"], 354.619)
        self.assertEqual(response.data["taux_tva"], 18.0)
        self.assertEqual(response.data["montant_saisi"], 50000.0)
        self.assertEqual(len(response.data["tranches_details"]), 3)
        self.assertEqual(AchatHistorique.objects.count(), 1)

    def test_ancienne_route_sans_prefixe_inexistante(self):
        self.client.force_authenticate(self.particulier)
        self.assertEqual(self.client.get("/simulation/").status_code, 404)
        self.assertEqual(self.client.get("/historique/").status_code, 404)

    def test_simulation_montant_invalide_ou_insuffisant(self):
        self.client.force_authenticate(self.particulier)
        for montant in ("50.00", "900.00"):
            with self.subTest(montant=montant):
                response = self.client.post(
                    "/api/simulation/", {"montant_fcfa": montant}, format="json"
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertTrue(
                    "error" in response.data or "montant_fcfa" in response.data
                )
        self.assertEqual(AchatHistorique.objects.count(), 0)

    def test_historique_limite_a_l_utilisateur_connecte(self):
        service_part = SimulationService(self.particulier)
        service_part.simuler_recharge(Decimal("2000"))
        service_indus = SimulationService(self.industriel)
        service_indus.simuler_recharge(Decimal("30000"))

        self.client.force_authenticate(self.particulier)
        response = self.client.get("/api/historique/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["numero_compteur"],
            self.particulier.compteur.numero_compteur,
        )

    def test_recommandation_ne_pollue_pas_l_historique(self):
        self.client.force_authenticate(self.particulier)
        response = self.client.get("/api/ml/recommandation/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["montant_suggere"], 5000.0)
        self.assertEqual(response.data["duree_recommandee"], 3.8)
        self.assertIn("particulier", response.data["message"])
        self.assertEqual(AchatHistorique.objects.count(), 0)

    def test_recommandation_industrielle_utilise_le_bon_profil(self):
        self.client.force_authenticate(self.industriel)
        response = self.client.get("/api/ml/recommandation/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["montant_suggere"], 25000.0)
        self.assertEqual(response.data["duree_recommandee"], 2.8)
        self.assertEqual(AchatHistorique.objects.count(), 0)
