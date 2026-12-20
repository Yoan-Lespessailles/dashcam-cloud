import hashlib
import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

dossier = Path(__file__).resolve().parent.parent 
load_dotenv(dossier / ".env")

# Se connecter avec le compte configuré dans .env.
supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"],
)

supabase.auth.sign_in_with_password({
    "email": os.environ["SUPABASE_EMAIL_C1"],
    "password": os.environ["SUPABASE_PASSWORD_C1"],
})

# Récupérer l'empreinte créée lors du test précédent.
resultat = (
    supabase.table("empreinte")
    .select("hash")
    .eq("id", "0957ab3f-3626-4f60-8e49-4461eb82f33e")
    .single()
    .execute()
)

hash_reference = resultat.data["hash"]

# Vérifier l'originale, puis sa version modifiée.
for nom_fichier in ["images_test/image_test.jpg", "images_test/image_test_modifiee.jpg"]:
    contenu = (dossier / nom_fichier).read_bytes()
    hash_calcule = hashlib.sha256(contenu).hexdigest()

    print("\nFichier :", nom_fichier)
    print("SHA-256 :", hash_calcule)

    if hash_calcule == hash_reference:
        print("CONFORME : empreinte identique à la référence.")
    else:
        print("DIFFÉRENCE DÉTECTÉE : empreinte différente de la référence.")