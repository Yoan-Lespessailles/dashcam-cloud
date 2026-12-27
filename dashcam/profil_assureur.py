"""Contrôle du profil assureur à partir de la session Supabase authentifiée."""

from uuid import UUID


def verifier_profil_assureur(client, utilisateur_id):
    """Retourner True si le compte possède son propre profil assureur.

    Un résultat vide est un refus d'accès. Une réponse inattendue ou une
    erreur de réseau n'est pas assimilée à un profil valide.
    """
    try:
        identifiant = str(UUID(str(utilisateur_id)))
    except (ValueError, TypeError, AttributeError) as erreur:
        raise ValueError("Identifiant utilisateur invalide.") from erreur

    resultat = (
        client.table("assureur")
        .select("id")
        .eq("id", identifiant)
        .limit(2)
        .execute()
    ).data

    if not isinstance(resultat, list):
        raise RuntimeError("Réponse de profil assureur invalide.")

    if not resultat:
        return False

    if (
        len(resultat) != 1
        or not isinstance(resultat[0], dict)
        or resultat[0].get("id") != identifiant
    ):
        raise RuntimeError("Réponse de profil assureur incohérente.")

    return True
