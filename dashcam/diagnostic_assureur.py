"""Présenter les opérations d'alignement sans confondre position et contenu."""


def _plage(debut, fin):
    """Les intervalles du moteur sont semi-ouverts ; afficher les indices inclus."""
    if debut == fin:
        return "—"
    if fin == debut + 1:
        return str(debut)
    return f"{debut} à {fin - 1}"


def preparer_diagnostic(resultat):
    """Transformer un alignement en bilan et plages localisées.

    Aucun appariement individuel n'est déduit d'un bloc replace.
    Les compteurs de suppression/insertion désignent les opérations de
    l'alignement choisi, pas une preuve de l'historique des modifications.
    """
    if resultat.get("verdict") not in {"CONFORME", "NON CONFORME"}:
        raise ValueError("Vérification non aboutie.")

    alignement = resultat.get("alignement")
    if not isinstance(alignement, dict):
        raise ValueError("Alignement indisponible.")
    operations = alignement.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ValueError("Alignement indisponible.")

    taille_ref = resultat.get("images_attendues")
    taille_video = resultat.get("images_analysees")
    if any(type(n) is not int or n <= 0 for n in (taille_ref, taille_video)):
        raise ValueError("Dimensions invalides.")

    bilan = {
        "correspondances": 0,
        "suppressions": 0,
        "insertions": 0,
        "remplacements_reference": 0,
        "remplacements_video": 0,
        "blocs_remplacement": 0,
        "reordonnancement_possible": False,
        "anomalies": [],
    }
    ref = video = 0

    for op in operations:
        if not isinstance(op, dict):
            raise ValueError("Opération invalide.")
        nom = op.get("operation")
        i1, i2, j1, j2 = (
            op.get(cle) for cle in (
                "debut_reference", "fin_reference", "debut_video", "fin_video"
            )
        )
        if any(type(x) is not int for x in (i1, i2, j1, j2)):
            raise ValueError("Indices invalides.")
        if not (i1 == ref and j1 == video and i1 <= i2 <= taille_ref
                and j1 <= j2 <= taille_video):
            raise ValueError("Alignement discontinu.")
        nr, nv = i2 - i1, j2 - j1
        if nom == "equal" and nr == nv and nr > 0:
            bilan["correspondances"] += nr
        elif nom == "delete" and nr > 0 and nv == 0:
            bilan["suppressions"] += nr
            libelle = "Suppression"
        elif nom == "insert" and nr == 0 and nv > 0:
            bilan["insertions"] += nv
            libelle = "Insertion"
        elif nom == "replace" and nr > 0 and nv > 0:
            bilan["blocs_remplacement"] += 1
            bilan["remplacements_reference"] += nr
            bilan["remplacements_video"] += nv
            libelle = "Remplacement"
        else:
            raise ValueError("Opération incohérente.")

        if nom != "equal":
            bilan["anomalies"].append({
                "Opération": libelle,
                "Indices référence": _plage(i1, i2),
                "Indices vidéo": _plage(j1, j2),
                "Images référence": nr,
                "Images vidéo": nv,
            })
        ref, video = i2, j2

    if (ref, video) != (taille_ref, taille_video):
        raise ValueError("Alignement incomplet.")
    conforme = resultat["verdict"] == "CONFORME"
    if conforme != (not bilan["anomalies"]):
        raise ValueError("Verdict et alignement incohérents.")
    if alignement.get("conforme") is not conforme:
        raise ValueError("Verdict et alignement incohérents.")
    if type(alignement.get("reordonnancement_possible")) is not bool:
        raise ValueError("Indicateur d'ordre invalide.")
    if conforme and alignement["reordonnancement_possible"]:
        raise ValueError("Indicateur d'ordre incohérent.")

    bilan["reordonnancement_possible"] = alignement["reordonnancement_possible"]
    return bilan
