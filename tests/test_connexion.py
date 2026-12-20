# Clé publique : sb_publishable_2Y_1AuI6KEv54jM7kDavNw_6j3NGF4f

import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

# Charger le fichier .env situé à côté de ce script.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Lire les informations de connexion.
url = os.environ["SUPABASE_URL"]
cle = os.environ["SUPABASE_KEY"]
email = os.environ["SUPABASE_EMAIL_C1"]
mot_de_passe = os.environ["SUPABASE_PASSWORD_C1"]

# Créer le client et connecter le conducteur.
supabase = create_client(url, cle)

connexion = supabase.auth.sign_in_with_password({
    "email": email,
    "password": mot_de_passe,
})

print("Compte connecté :", connexion.user.email)

# Récupérer les véhicules accessibles à ce compte.
resultat = (
    supabase.table("vehicule")
    .select("id, immatriculation, marque, modele")
    .execute()
)

print("Nombre de véhicules reçus :", len(resultat.data))

for vehicule in resultat.data:
    print(vehicule)