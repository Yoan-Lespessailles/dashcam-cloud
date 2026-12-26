*** Settings ***
Documentation    Validation du lancement réel d'un trajet.
Resource         ressources/commun.robot

Test Setup       Ouvrir Application
Test Teardown    Fermer Application

Library          Process
Library    ressources/verification_cloud.py
Library    ressources/verification_locale.py

*** Variables ***
${BOUTON_DEMARRER}    role=button[name="Démarrer le trajet"]
${CHAMP_TXT}          input[type="file"][accept*=".txt"]
${TXT_TEST}           ${CURDIR}/donnees/empreintes_interface.txt
${CHAMP_VIDEO}    input[type="file"][accept*=".mp4"]
${VIDEO_TEST}     ${CURDIR}/donnees/video_interface.mp4
${VIDEO_INVALIDE}    ${CURDIR}/donnees/video_invalide.mp4

*** Keywords ***
Connecter Conducteur 1
    Se Connecter
    ...    %{SUPABASE_EMAIL_C1}
    ...    %SUPABASE_PASSWORD_C1

    Verifier Message    Véhicule sélectionné.

Compter Images Video
    [Arguments]    ${chemin}

    ${resultat}=    Run Process
    ...    ffprobe
    ...    -v    error
    ...    -select_streams    v:0
    ...    -count_frames
    ...    -show_entries    stream\=nb_read_frames
    ...    -of    default\=nokey\=1:noprint_wrappers\=1
    ...    ${chemin}

    Should Be Equal As Integers    ${resultat.rc}    0

    ${nombre}=    Convert To Integer    ${resultat.stdout}

    Should Be True    ${nombre} > 0

    RETURN    ${nombre}


Verifier Metrique
    [Arguments]    ${libelle}    ${valeur}

    Get Text
    ...    css=[data-testid="stMetric"]:has-text("${libelle}") >> css=[data-testid="stMetricValue"]
    ...    ==
    ...    ${valeur}


*** Test Cases ***
I3.1 - Lancement depuis un fichier TXT

    Connecter Conducteur 1

    ${ids_avant}=    Recuperer Ids Trajets

    Click    text="Fichier d'empreintes TXT"

    Wait For Elements State    ${CHAMP_TXT}    attached

    Upload File By Selector    ${CHAMP_TXT}    ${TXT_TEST}

    Verifier Message    10 empreintes valides.

    Wait For Elements State    ${BOUTON_DEMARRER}    enabled

    Click    ${BOUTON_DEMARRER}

    Wait For Elements State
    ...    text="Trajet terminé et synchronisé."
    ...    visible
    ...    timeout=90s

    Verifier Message    Bilan du trajet

    Verifier Metrique    Empreintes traitées    10
    Verifier Metrique    Empreintes confirmées    10
    Verifier Metrique    Empreintes en attente    0

    ${trajet}=    Verifier Trajet Txt
    ...    ${ids_avant}
    ...    ${TXT_TEST}

    Verifier Trajet Local    ${trajet}


I3.2 - Lancement depuis une video

    ${nombre_images}=    Compter Images Video    ${VIDEO_TEST}

    Log To Console    Images attendues : ${nombre_images}

    Connecter Conducteur 1

    ${ids_avant}=    Recuperer Ids Trajets

    Click    text="Simulation vidéo"

    Wait For Elements State    ${CHAMP_VIDEO}    attached

    Upload File By Selector    ${CHAMP_VIDEO}    ${VIDEO_TEST}

    Wait For Elements State    ${BOUTON_DEMARRER}    enabled

    Click    ${BOUTON_DEMARRER}

    Wait For Elements State
    ...    text="Trajet terminé et synchronisé."
    ...    visible
    ...    timeout=180s

    Verifier Message    Bilan du trajet

    ${attendu}=    Convert To String    ${nombre_images}

    Verifier Metrique    Empreintes traitées    ${attendu}

    Verifier Metrique    Empreintes confirmées    ${attendu}

    Verifier Metrique    Empreintes en attente    0

    ${trajet}=    Verifier Trajet Video
    ...    ${ids_avant}
    ...    ${VIDEO_TEST}

    Verifier Trajet Local    ${trajet}


I3.3 - Lancement depuis une video invalide
    Connecter Conducteur 1

    ${ids_avant}=    Recuperer Ids Trajets
    ${bases_avant}=    Recuperer Bases Locales

    Click    text="Simulation vidéo"

    Wait For Elements State
    ...    ${CHAMP_VIDEO}
    ...    attached

    Upload File By Selector
    ...    ${CHAMP_VIDEO}
    ...    ${VIDEO_INVALIDE}

    Wait For Elements State
    ...    ${BOUTON_DEMARRER}
    ...    enabled

    Click    ${BOUTON_DEMARRER}

    Wait For Elements State
    ...    text="Impossible de terminer le trajet : Impossible d'ouvrir la vidéo."
    ...    visible
    ...    timeout=30s

    Get Element Count
    ...    text="Bilan du trajet"
    ...    ==
    ...    0

    Get Element Count
    ...    text="Trajet terminé et synchronisé."
    ...    ==
    ...    0

    Verifier Absence Nouveau Trajet    ${ids_avant}
    Verifier Absence Nouvelle Base    ${bases_avant}