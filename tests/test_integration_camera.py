"""C3 : acquisition physique, FFV1 local, SQLite et Supabase réels."""
import argparse
import math
import os
from pathlib import Path

from dashcam.authentification import connecter_utilisateur, deconnecter_utilisateur
from dashcam.configuration import charger_configuration_supabase
from dashcam.decodeur import Decodeur
from dashcam.encodeur import Encodeur
from dashcam.stockage_cloud import StockageCloud
from dashcam.stockage_local import StockageLocal
from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--duree", type=float, default=10)
    args = parser.parse_args()
    if args.camera < 0 or not math.isfinite(args.duree) or not 1 <= args.duree <= 120:
        parser.error("Caméra >= 0 et durée de test entre 1 et 120 secondes.")

    charger_configuration_supabase()
    supabase, utilisateur = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_C1"], os.environ["SUPABASE_PASSWORD_C1"]
    )
    try:
        cloud = StockageCloud(supabase)
        vehicules = cloud.recuperer_vehicules()
        if len(vehicules) != 1:
            raise RuntimeError("Le conducteur de test doit avoir exactement un véhicule.")

        print("Compte conducteur connecté :", utilisateur.email)
        print("Durée cible (s) :", args.duree)
        resultat = Encodeur(
            supabase, utilisateur.id, vehicules[0]["id"]
        ).executer_camera(camera_id=args.camera, duree=args.duree)

        print("\n--- Bilan encodeur caméra ---")
        for cle, valeur in resultat.items():
            print(f"{cle} : {valeur}")

        trajet_id = resultat["trajet_id"]
        n = resultat["images_traitees"]
        chemin = Path(resultat["chemin_video_locale"])
        assert n > 0
        assert resultat["source"] == "camera"
        assert resultat["arret_volontaire"] is True
        assert resultat["duree_lecture_s"] >= args.duree - 0.001
        assert resultat["video_locale_verifiee"] is True
        assert resultat["images_video_verifiees"] == n
        assert chemin.is_file() and chemin.stat().st_size == resultat["taille_video_octets"] > 0
        assert not chemin.with_name("video.part.mkv").exists()
        assert resultat["statut_local"] == "termine"
        assert resultat["nombre_images_declare"] == n
        assert resultat["empreintes_confirmees"] == n
        assert resultat["empreintes_restantes"] == 0

        stockage = StockageLocal(DOSSIER_STOCKAGE_LOCAL / f"{trajet_id}.db")
        try:
            assert stockage.verifier_integrite()
            assert stockage.compter() == 0
            assert stockage.recuperer_trajet()["statut"] == "termine"
        finally:
            stockage.fermer()

        trajet = cloud.recuperer_trajet(trajet_id)
        assert trajet["statut"] == "termine"
        assert trajet["nombre_images"] == n
        assert trajet["date_fin"] and trajet["date_expiration"]
        compteur = (
            supabase.table("empreinte").select("id", count="exact")
            .eq("trajet_id", trajet_id).limit(1).execute()
        )
        print("Empreintes présentes dans Supabase :", compteur.count)
        assert compteur.count == n

        # Contrôle indépendant via le décodeur avec les droits de lecture du
        # conducteur sur son propre trajet ; le rôle assureur sera testé en C5.
        verification = Decodeur(supabase).verifier_video(
            trajet_id, chemin, avec_alignement=False
        )
        print("\n--- Vérification indépendante : vidéo locale / cloud ---")
        for cle, valeur in verification.items():
            print(f"{cle} : {valeur}")
        assert verification["verdict"] == "CONFORME", verification
        assert verification["images_conformes"] == n
        assert verification["nombre_divergences"] == 0
        assert verification["nombre_manquantes"] == 0
        assert verification["nombre_supplementaires"] == 0
        print("Vidéo conservée localement :", chemin)
        print("TEST C3 INTEGRATION CAMERA VALIDE")
    finally:
        deconnecter_utilisateur(supabase)


if __name__ == "__main__":
    main()
