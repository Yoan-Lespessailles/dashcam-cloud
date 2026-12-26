"""Affichage Streamlit du verdict et du diagnostic issu de l'alignement."""
import streamlit as st

from dashcam.diagnostic_assureur import preparer_diagnostic


def afficher_verdict(resultat):
    st.divider()
    st.subheader("Résultat de la vérification")
    verdict = resultat["verdict"]
    if verdict == "CONFORME":
        st.success("Verdict : CONFORME")
    elif verdict == "NON CONFORME":
        st.error("Verdict : NON CONFORME")
    else:
        st.warning("Verdict : VÉRIFICATION IMPOSSIBLE")
        st.write(resultat["motif"])
        return

    # Conserver les indicateurs A4 et préciser leur portée.
    st.markdown("**Comparaison positionnelle**")
    st.write(f"Images attendues : {resultat['images_attendues']}")
    st.write(f"Images analysées : {resultat['images_analysees']}")
    st.write(f"Images conformes : {resultat['images_conformes']}")
    st.write(f"Images divergentes : {resultat['nombre_divergences']}")
    st.write(f"Images manquantes : {resultat['nombre_manquantes']}")
    st.write(f"Images supplémentaires : {resultat['nombre_supplementaires']}")
    st.caption(
        "Ces indicateurs comparent les mêmes indices. Une insertion ou une "
        "suppression peut décaler les images suivantes. Le verdict porte "
        "sur les images comparées à la référence cloud."
    )

    st.subheader("Diagnostic après alignement")
    try:
        diagnostic = preparer_diagnostic(resultat)
    except ValueError:
        st.warning("Diagnostic d'alignement indisponible.")
        return

    st.write(f"Correspondances ordonnées : {diagnostic['correspondances']}")
    st.write(f"Suppressions (images) : {diagnostic['suppressions']}")
    st.write(f"Insertions (images) : {diagnostic['insertions']}")
    st.write(f"Blocs de remplacement : {diagnostic['blocs_remplacement']}")
    st.write(f"Images de référence dans les remplacements : {diagnostic['remplacements_reference']}")
    st.write(f"Images vidéo dans les remplacements : {diagnostic['remplacements_video']}")

    if diagnostic["reordonnancement_possible"]:
        st.warning(
            "Réordonnancement possible : mêmes empreintes et mêmes "
            "multiplicités, mais séquence différente."
        )

    if not diagnostic["anomalies"]:
        st.success("Aucune anomalie après alignement.")
        return

    st.markdown("**Localisation des anomalies**")
    st.caption(
        "Indices à partir de 0, bornes incluses. Un tiret indique une "
        "plage vide. Les opérations décrivent l'alignement choisi, "
        "pas nécessairement l'historique réel des modifications. "
        "Plusieurs alignements sont possibles, notamment lorsque des "
        "images se répètent. Un remplacement est un bloc de différences, "
        "sans appariement individuel garanti."
    )
    anomalies = diagnostic["anomalies"]
    # Afficher par pages pour éviter un tableau gigantesque.
    taille_page = 100
    nombre_pages = (len(anomalies) + taille_page - 1) // taille_page
    page = 1
    if nombre_pages > 1:
        page = st.number_input(
            "Page des anomalies",
            min_value=1,
            max_value=nombre_pages,
            value=1,
            step=1,
        )
    debut = (page - 1) * taille_page
    for numero, anomalie in enumerate(anomalies[debut:debut + taille_page], debut + 1):
        # Texte accessible aux lecteurs et aux tests Robot Framework.
        with st.container(border=True):
            st.write(
                f"Anomalie {numero} : {anomalie['Opération']} | "
                f"Référence : {anomalie['Indices référence']} | "
                f"Vidéo : {anomalie['Indices vidéo']}"
            )
            st.caption(
                f"Images de référence : {anomalie['Images référence']} ; "
                f"images vidéo : {anomalie['Images vidéo']}"
            )
    st.caption(f"Blocs d'anomalies : {len(anomalies)}")
