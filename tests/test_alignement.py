from dashcam.alignement import analyser_alignement


tests = [
    {
        "nom": "T1 - Séquence identique",
        "reference": "ABCDEF",
        "video": "ABCDEF",
        "conforme": True,
        "operations": [],
        "reordonnancement": False
    },
    {
        "nom": "T2 - Modification",
        "reference": "ABCDEF",
        "video": "ABXDEF",
        "conforme": False,
        "operations": ["replace"],
        "reordonnancement": False
    },
    {
        "nom": "T3 - Suppression en fin",
        "reference": "ABCDEF",
        "video": "ABCDE",
        "conforme": False,
        "operations": ["delete"],
        "reordonnancement": False
    },
    {
        "nom": "T4 - Suppression au milieu",
        "reference": "ABCDEF",
        "video": "ABDEF",
        "conforme": False,
        "operations": ["delete"],
        "reordonnancement": False
    },
    {
        "nom": "T5 - Ajout en fin",
        "reference": "ABCDEF",
        "video": "ABCDEFX",
        "conforme": False,
        "operations": ["insert"],
        "reordonnancement": False
    },
    {
        "nom": "T6 - Ajout au milieu",
        "reference": "ABCDEF",
        "video": "ABCXDEF",
        "conforme": False,
        "operations": ["insert"],
        "reordonnancement": False
    },
    {
        "nom": "T7 - Permutation",
        "reference": "ABCDEF",
        "video": "ABDCEF",
        "conforme": False,
        "operations": ["delete", "insert"],
        "reordonnancement": True
    },
    {
        "nom": "T8 - Suppressions multiples",
        "reference": "ABCDEF",
        "video": "ABEF",
        "conforme": False,
        "operations": ["delete"],
        "reordonnancement": False
    },
    {
        "nom": "T9 - Ajouts multiples",
        "reference": "ABCDEF",
        "video": "ABXYCDEF",
        "conforme": False,
        "operations": ["insert"],
        "reordonnancement": False
    },
    {
        "nom": "T10 - Empreintes répétées",
        "reference": "AABBCD",
        "video": "ABBCD",
        "conforme": False,
        "operations": ["delete"],
        "reordonnancement": False
    }
]


nombre_valides = 0

for test in tests:

    print("\n" + "=" * 60)
    print(test["nom"])
    print("=" * 60)

    reference = list(test["reference"])
    video = list(test["video"])

    print("Référence :", reference)
    print("Vidéo     :", video)

    resultat = analyser_alignement(reference, video)

    print(
        "Verdict :",
        "CONFORME" if resultat["conforme"]
        else "NON CONFORME"
    )

    print(
        "Contenu identique :",
        resultat["contenu_identique"]
    )

    print(
        "Réordonnancement possible :",
        resultat["reordonnancement_possible"]
    )

    operations_detectees = []

    for operation in resultat["operations"]:

        nom = operation["operation"]

        i1 = operation["debut_reference"]
        i2 = operation["fin_reference"]
        j1 = operation["debut_video"]
        j2 = operation["fin_video"]

        print(
            f"{nom:8} | "
            f"Référence [{i1}:{i2}] "
            f"{reference[i1:i2]} | "
            f"Vidéo [{j1}:{j2}] "
            f"{video[j1:j2]}"
        )

        if nom != "equal":
            operations_detectees.append(nom)

    # Vérification du verdict
    assert resultat["conforme"] == test["conforme"]

    # Vérification des opérations détectées
    assert sorted(operations_detectees) == sorted(
        test["operations"]
    )

    # Vérification du réordonnancement
    assert (
        resultat["reordonnancement_possible"]
        == test["reordonnancement"]
    )

    nombre_valides += 1

    print("\nTEST VALIDÉ")


print("\n" + "=" * 60)
print("BILAN")
print("=" * 60)

print("Nombre de tests :", len(tests))
print("Tests validés :", nombre_valides)
print("Tests échoués :", len(tests) - nombre_valides)

assert nombre_valides == len(tests)

print("TEST D'ALIGNEMENT VALIDÉ")