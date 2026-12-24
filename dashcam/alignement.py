from difflib import SequenceMatcher
from collections import Counter


def analyser_alignement(reference, video):
    comparateur = SequenceMatcher(
        None,
        reference,
        video,
        autojunk=False
    )

    operations = []

    for operation, i1, i2, j1, j2 in comparateur.get_opcodes():

        operations.append({
            "operation": operation,
            "debut_reference": i1,
            "fin_reference": i2,
            "debut_video": j1,
            "fin_video": j2
        })

    contenu_identique = Counter(reference) == Counter(video)

    ordre_identique = reference == video

    return {
        "conforme": ordre_identique,
        "contenu_identique": contenu_identique,
        "reordonnancement_possible": (
            contenu_identique and not ordre_identique
        ),
        "operations": operations
    }