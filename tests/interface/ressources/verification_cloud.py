import os
import cv2
import hashlib

from pathlib import Path

from dashcam.authentification import connecter_utilisateur


# Connexion indépendante à Supabase
def connexion_cloud():

    supabase, utilisateur = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_C1"],
        os.environ["SUPABASE_PASSWORD_C1"]
    )

    return supabase, utilisateur.id


# Lecture paginée des résultats
def lire_pages(requete):

    lignes = []
    debut = 0
    taille_page = 500

    while True:

        page = (
            requete()
            .range(debut, debut + taille_page - 1)
            .execute()
        ).data

        lignes.extend(page)

        if len(page) < taille_page:
            break

        debut += taille_page

    return lignes


# Récupération des identifiants des trajets
def recuperer_ids_trajets():

    supabase, conducteur_id = connexion_cloud()

    trajets = lire_pages(
        lambda: supabase.table("trajet")
        .select("id")
        .eq("conducteur_id", conducteur_id)
        .order("id")
    )

    return {trajet["id"] for trajet in trajets}


# Identification du nouveau trajet
def identifier_nouveau_trajet(ids_avant):

    ids_apres = recuperer_ids_trajets()

    nouveaux = ids_apres - ids_avant

    assert len(nouveaux) == 1, (
        f"Un nouveau trajet attendu, "
        f"{len(nouveaux)} détecté(s)."
    )

    trajet_id = nouveaux.pop()

    print("Nouveau trajet :", trajet_id)

    return trajet_id


# Vérification de l'absence de nouveau trajet
def verifier_absence_nouveau_trajet(ids_avant):

    ids_apres = recuperer_ids_trajets()

    nouveaux = ids_apres - ids_avant

    assert not nouveaux, (
        f"Trajets indésirables détectés : {nouveaux}"
    )

    print("Aucun nouveau trajet : VALIDÉ")


# Vérification du trajet et des empreintes
def verifier_trajet_cloud(trajet_id, attendues):

    supabase, conducteur_id = connexion_cloud()

    trajet = (
        supabase.table("trajet")
        .select("*")
        .eq("id", trajet_id)
        .single()
        .execute()
    ).data

    assert trajet["conducteur_id"] == conducteur_id

    assert trajet["statut"] == "termine"

    assert trajet["nombre_images"] == len(attendues)

    assert trajet["date_debut"] is not None

    assert trajet["date_fin"] is not None

    print("Métadonnées du trajet : VALIDÉES")

    empreintes = lire_pages(
        lambda: supabase.table("empreinte")
        .select(
            "numero_image, hash, "
            "date_capture, date_reception"
        )
        .eq("trajet_id", trajet_id)
        .order("numero_image")
    )

    assert len(empreintes) == len(attendues), (
        "Nombre d'empreintes incorrect."
    )

    print("Empreintes attendues :", len(attendues))
    print("Empreintes en base :", len(empreintes))

    for numero, empreinte in enumerate(empreintes):

        assert empreinte["numero_image"] == numero, (
            f"Numérotation incorrecte à l'indice {numero}"
        )

        assert empreinte["hash"] == attendues[numero], (
            f"Empreinte différente à l'indice {numero}"
        )

        assert empreinte["date_capture"] is not None

        assert empreinte["date_reception"] is not None

    print("Numérotation : VALIDÉE")
    print("Conformité SHA-256 : VALIDÉE")
    print("Horodatages présents : VALIDÉS")
    print("VÉRIFICATION CLOUD VALIDÉE")

    return trajet


# Vérification depuis un fichier TXT
def verifier_trajet_txt(ids_avant, chemin):

    trajet_id = identifier_nouveau_trajet(ids_avant)

    attendues = [
        ligne.strip().lower()
        for ligne in Path(chemin)
        .read_text(encoding="utf-8")
        .splitlines()
    ]

    assert attendues, "Fichier de référence vide."

    return verifier_trajet_cloud(trajet_id, attendues)


# Vérification depuis une vidéo
def verifier_trajet_video(ids_avant, chemin):

    trajet_id = identifier_nouveau_trajet(ids_avant)

    video = cv2.VideoCapture(str(chemin))

    attendues = []

    try:

        assert video.isOpened(), (
            "Impossible d'ouvrir la vidéo de référence."
        )

        while True:

            lecture_ok, image = video.read()

            if not lecture_ok:
                break

            empreinte = hashlib.sha256(
                image.tobytes()
            ).hexdigest()

            attendues.append(empreinte)

    finally:

        video.release()

    assert attendues, "Aucune image décodée."

    return verifier_trajet_cloud(trajet_id, attendues)