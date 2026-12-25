from copy import deepcopy
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

from dashcam.decodeur import Decodeur


# Configuration
TRAJET_ID = str(uuid4())

VIDEO = "video_non_utilisee.mp4"

DATE_ACTUELLE = datetime.now(timezone.utc)


# Référence valide servant de témoin
TRAJET_VALIDE = {
    "id": TRAJET_ID,
    "statut": "termine",
    "nombre_images": 3,
    "date_expiration": (
        DATE_ACTUELLE + timedelta(days=1)
    ).isoformat()
}

EMPREINTES_VALIDES = [
    {
        "numero_image": 0,
        "hash": "a" * 64
    },
    {
        "numero_image": 1,
        "hash": "b" * 64
    },
    {
        "numero_image": 2,
        "hash": "c" * 64
    }
]


# Création d'un décodeur utilisant un cloud simulé
def creer_decodeur(trajet, empreintes):

    cloud = Mock()

    cloud.recuperer_trajet.return_value = deepcopy(
        trajet
    )

    cloud.recuperer_empreintes.return_value = deepcopy(
        empreintes
    )

    with patch(
        "dashcam.decodeur.StockageCloud",
        return_value=cloud
    ):

        decodeur = Decodeur(None)

    return decodeur, cloud


# Exécution d'un scénario invalide
def tester_reference(
    nom,
    trajet,
    empreintes,
    motif_attendu,
    panne=None
):

    print(f"\n--- {nom} ---")

    decodeur, cloud = creer_decodeur(
        trajet,
        empreintes
    )

    # Simulation d'une panne réseau
    if panne == "trajet":

        cloud.recuperer_trajet.side_effect = (
            ConnectionError("Cloud inaccessible.")
        )

    elif panne == "empreintes":

        cloud.recuperer_empreintes.side_effect = (
            ConnectionError("Cloud inaccessible.")
        )

    # La vidéo ne doit jamais être ouverte
    with patch(
        "dashcam.decodeur.AcquisitionVideo",
        side_effect=AssertionError(
            "La vidéo ne doit pas être ouverte."
        )
    ) as acquisition:

        resultat = decodeur.verifier_video(
            TRAJET_ID,
            VIDEO
        )

        acquisition.assert_not_called()

    print("Verdict :", resultat["verdict"])
    print("Motif :", resultat.get("motif"))

    assert (
        resultat["verdict"]
        == "VERIFICATION IMPOSSIBLE"
    ), resultat

    assert (
        resultat["motif"] == motif_attendu
    ), resultat

    assert "alignement" not in resultat

    print("Lecture vidéo : NON")
    print("Diagnostic exécuté : NON")
    print("TEST VALIDÉ")


# T0 : référence valide
print("--- T0 : Référence valide ---")

decodeur, cloud = creer_decodeur(
    TRAJET_VALIDE,
    EMPREINTES_VALIDES
)

trajet, empreintes = decodeur.recuperer_reference(
    TRAJET_ID
)

assert trajet == TRAJET_VALIDE
assert empreintes == EMPREINTES_VALIDES

print("Empreintes récupérées :", len(empreintes))
print("TEST TÉMOIN VALIDÉ")


# T1 : trajet inexistant
tester_reference(
    "T1 : Trajet inexistant",
    None,
    [],
    "Trajet introuvable."
)


# T2 : trajet en cours
tester_reference(
    "T2 : Trajet en cours",
    dict(
        TRAJET_VALIDE,
        statut="en_cours"
    ),
    EMPREINTES_VALIDES,
    "Le trajet n'est pas finalisé."
)


# T3 : trajet en synchronisation
tester_reference(
    "T3 : Trajet en synchronisation",
    dict(
        TRAJET_VALIDE,
        statut="synchronisation"
    ),
    EMPREINTES_VALIDES,
    "Le trajet n'est pas finalisé."
)


# T4 : trajet expiré
tester_reference(
    "T4 : Trajet expiré",
    dict(
        TRAJET_VALIDE,
        date_expiration=(
            DATE_ACTUELLE - timedelta(days=1)
        ).isoformat()
    ),
    EMPREINTES_VALIDES,
    "Le trajet est expiré."
)


# T5 : date d'expiration absente
tester_reference(
    "T5 : Date d'expiration absente",
    dict(
        TRAJET_VALIDE,
        date_expiration=None
    ),
    EMPREINTES_VALIDES,
    "Date d'expiration absente."
)


# T6 : nombre d'images invalide
tester_reference(
    "T6 : Nombre d'images invalide",
    dict(
        TRAJET_VALIDE,
        nombre_images=0
    ),
    [],
    "Nombre d'images invalide."
)


# T7 : référence incomplète
tester_reference(
    "T7 : Référence incomplète",
    TRAJET_VALIDE,
    EMPREINTES_VALIDES[:2],
    "Référence incomplète."
)


# T8 : numérotation discontinue
empreintes = deepcopy(EMPREINTES_VALIDES)

empreintes[1]["numero_image"] = 4

tester_reference(
    "T8 : Numérotation discontinue",
    TRAJET_VALIDE,
    empreintes,
    "Séquence de référence invalide."
)


# T9 : empreinte invalide
empreintes = deepcopy(EMPREINTES_VALIDES)

empreintes[1]["hash"] = "z" * 64

tester_reference(
    "T9 : Empreinte SHA-256 invalide",
    TRAJET_VALIDE,
    empreintes,
    "Empreinte de référence invalide."
)


# T10 : récupération du trajet impossible
tester_reference(
    "T10 : Cloud inaccessible - trajet",
    TRAJET_VALIDE,
    EMPREINTES_VALIDES,
    "Cloud inaccessible.",
    panne="trajet"
)


# T11 : récupération des empreintes impossible
tester_reference(
    "T11 : Cloud inaccessible - empreintes",
    TRAJET_VALIDE,
    EMPREINTES_VALIDES,
    "Cloud inaccessible.",
    panne="empreintes"
)


# Bilan
print("\n--- Bilan général ---")

print("Scénarios validés : 12 / 12")
print("Références invalides refusées : 11 / 11")
print("Modification de Supabase : NON")

print("TEST DES REFERENCES CLOUD VALIDE")