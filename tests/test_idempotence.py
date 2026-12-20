import os
import hashlib

from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from dotenv import load_dotenv
from supabase import create_client


# Configuration
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

VEHICULE_ID = "e2d74c7f-5948-470f-b3c3-1a09cf12933c"


# Connexion à Supabase
supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"]
)

auth = supabase.auth.sign_in_with_password({
    "email": os.environ["SUPABASE_EMAIL_C1"],
    "password": os.environ["SUPABASE_PASSWORD_C1"]
})

print("Compte connecté :", auth.user.email)


# Création d'un trajet dédié au test
trajet_id = str(uuid4())

supabase.table("trajet").insert({
    "id": trajet_id,
    "conducteur_id": auth.user.id,
    "vehicule_id": VEHICULE_ID,
    "date_debut": datetime.now(timezone.utc).isoformat()
}).execute()

print("Trajet créé :", trajet_id)


# Création des empreintes de référence
lot = [
    {
        "id": str(uuid4()),
        "trajet_id": trajet_id,
        "numero_image": numero,
        "hash": hashlib.sha256(
            f"image_{numero}".encode()
        ).hexdigest(),
        "date_capture": datetime.now(timezone.utc).isoformat()
    }
    for numero in range(3)
]


def transmettre(empreintes):

    supabase.table("empreinte").upsert(
        empreintes,
        on_conflict="trajet_id,numero_image",
        ignore_duplicates=True
    ).execute()


def lire_empreintes():

    resultat = (
        supabase.table("empreinte")
        .select("*")
        .eq("trajet_id", trajet_id)
        .order("numero_image")
        .execute()
    )

    return resultat.data


def verifier_etat(reference):

    actuel = lire_empreintes()

    print("Empreintes présentes :", len(actuel))

    if actuel != reference:
        raise AssertionError(
            "L'état de la base a été modifié."
        )

    print("État de la base inchangé.")


# Test 1 : insertion initiale
print("\n--- Test 1 : insertion initiale ---")

transmettre(lot)

reference = lire_empreintes()

print("Empreintes présentes :", len(reference))

if len(reference) != 3:
    raise AssertionError("Trois empreintes attendues.")

for originale, distante in zip(lot, reference):

    for champ in ["id", "trajet_id", "numero_image", "hash"]:

        if originale[champ] != distante[champ]:
            raise AssertionError(
                f"Empreinte initiale non conforme : {champ}"
            )

print("TEST 1 VALIDÉ")


# Test 2 : retransmission identique
print("\n--- Test 2 : retransmission identique ---")

transmettre(lot)

verifier_etat(reference)

print("TEST 2 VALIDÉ")


# Test 3 : nouveaux identifiants
print("\n--- Test 3 : retransmission avec nouveaux UUID ---")

lot_nouveaux_uuid = [
    {
        **empreinte,
        "id": str(uuid4())
    }
    for empreinte in lot
]

transmettre(lot_nouveaux_uuid)

verifier_etat(reference)

print("TEST 3 VALIDÉ")


# Test 4 : tentative d'écrasement d'un hash
print("\n--- Test 4 : tentative d'écrasement ---")

lot_modifie = [
    empreinte.copy()
    for empreinte in lot
]

lot_modifie[0]["hash"] = hashlib.sha256(
    b"image_modifiee"
).hexdigest()

transmettre(lot_modifie)

verifier_etat(reference)

actuel = lire_empreintes()

difference_detectee = (
    actuel[0]["hash"] != lot_modifie[0]["hash"]
)

if not difference_detectee:
    raise AssertionError(
        "La différence de hash n'a pas été détectée."
    )

print("Différence de hash détectée :", difference_detectee)
print("Hash original conservé.")
print("TEST 4 VALIDÉ")


# Bilan
print("\n--- Bilan du test d'idempotence ---")

print("Trajet :", trajet_id)
print("Empreintes attendues : 3")
print("Empreintes présentes :", len(lire_empreintes()))
print("Tests validés : 4/4")
print("TEST D'IDEMPOTENCE VALIDÉ")