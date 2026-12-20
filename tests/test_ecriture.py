import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from supabase import create_client

# Charger la configuration située à côté du script.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"],
)

# Connecter le conducteur.
connexion = supabase.auth.sign_in_with_password({
    "email": os.environ["SUPABASE_EMAIL_C1"],
    "password": os.environ["SUPABASE_PASSWORD_C1"],
})

conducteur_id = connexion.user.id
print("Compte connecté :", connexion.user.email)

# Identifiant de la Golf récupéré lors du test de lecture.
vehicule_id = "e2d74c7f-5948-470f-b3c3-1a09cf12933c"

# Préparer les identifiants et une date UTC pour ce test.
trajet_id = str(uuid4())
empreinte_id = str(uuid4())
date_test = datetime.now(timezone.utc).isoformat()

# Lire les octets du fichier image et calculer leur empreinte.
chemin_image = Path(__file__).with_name("images_test/image_test.jpg")
contenu_image = chemin_image.read_bytes()
hash_test = hashlib.sha256(contenu_image).hexdigest()

# Créer le trajet avec l'identité du conducteur connecté.
supabase.table("trajet").insert({
    "id": trajet_id,
    "conducteur_id": conducteur_id,
    "vehicule_id": vehicule_id,
    "date_debut": date_test,
}).execute()

print("Trajet créé :", trajet_id)

# Rattacher la première empreinte au trajet.
# Les dates correspondent ici à des événements simulés.
supabase.table("empreinte").insert({
    "id": empreinte_id,
    "trajet_id": trajet_id,
    "numero_image": 0,
    "hash": hash_test,
    "date_capture": date_test,
    "date_reception": datetime.now(timezone.utc).isoformat(),
}).execute()

print("Empreinte créée :", empreinte_id)

# Relire les deux lignes depuis Supabase.
trajet_relu = (
    supabase.table("trajet")
    .select("*")
    .eq("id", trajet_id)
    .single()
    .execute()
)

empreinte_relue = (
    supabase.table("empreinte")
    .select("*")
    .eq("id", empreinte_id)
    .single()
    .execute()
)

# Vérifier que les données relues correspondent à notre envoi.
assert trajet_relu.data["conducteur_id"] == conducteur_id
assert trajet_relu.data["vehicule_id"] == vehicule_id
assert empreinte_relue.data["trajet_id"] == trajet_id
assert empreinte_relue.data["hash"] == hash_test

print("Écriture et relecture validées.")
print("Empreinte SHA-256 :", empreinte_relue.data["hash"])