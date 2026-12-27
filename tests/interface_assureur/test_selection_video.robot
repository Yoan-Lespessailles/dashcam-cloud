*** Settings ***
Documentation    A3 - Contrôle préalable du fichier vidéo côté assureur.
Resource         ressources/commun.robot
Library          ressources/verification_consultation.py
Test Setup       Ouvrir Application Assureur
Test Teardown    Fermer Application Assureur

*** Variables ***
${UPLOAD}        input[type="file"][accept*=".mp4"]
${PREPARER}      role=button[name="Vérifier l'intégrité"]
${VALIDE}        Vidéo lisible. Contrôle préalable validé.
${DOSSIER}       ${CURDIR}/donnees
${VIDEO_3}       ${DOSSIER}/video_a3_3images.mp4
${VIDEO_5}       ${DOSSIER}/video_a3_5images.mp4
${VIDEO_VIDE}    ${DOSSIER}/video_a3_vide.mp4
${VIDEO_FAUSSE}  ${DOSSIER}/video_a3_invalide.mp4
${INTERDITE}     ${DOSSIER}/video_a3_interdite.txt

*** Keywords ***
Ouvrir Consultation
    Se Connecter    %{SUPABASE_EMAIL_A}    %SUPABASE_PASSWORD_A
    Verifier Acces Autorise
    Click    role=button[name="Consulter les trajets"]
    Verifier Message    Critères soumis : aucun filtre

Consulter Reference
    [Arguments]    ${id}
    Fill Text    input[placeholder="UUID du trajet"]    ${id}
    Click    role=button[name="Rechercher"]
    Wait For Elements State    text=Critères soumis : trajet=${id}    visible    timeout=20s
    Wait For Elements State    css=code:has-text("${id}")    visible
    Wait Until Keyword Succeeds    10s    250ms    Get Element Count    role=button[name="Voir le trajet"]    ==    1
    Click    role=button[name="Voir le trajet"]
    Wait For Elements State    role=heading[name="Détail du trajet"]    visible
    Wait For Elements State    css=code:has-text("${id}")    visible

Ouvrir Reference Eligible
    ${meta}=    Preparer Reference Assureur    termine
    Ouvrir Consultation
    Consulter Reference    ${meta}[id]
    Verifier Message    Référence potentiellement exploitable.
    Wait For Elements State    ${UPLOAD}    attached
    Wait For Elements State    ${PREPARER}    disabled
    RETURN    ${meta}

Charger Video
    [Arguments]    ${path}
    Upload File By Selector    ${UPLOAD}    ${path}

Charger Video Valide
    [Arguments]    ${path}
    Charger Video    ${path}
    Verifier Message    ${VALIDE}
    Wait For Elements State    ${PREPARER}    enabled

*** Test Cases ***
A3.1 - Reference eligible sans fichier
    Ouvrir Reference Eligible
    Verifier Message    Vidéo à authentifier
    Wait For Elements State    ${PREPARER}    disabled

A3.2 - Video lisible et metadonnees
    Ouvrir Reference Eligible
    Charger Video Valide    ${VIDEO_3}
    Verifier Message    Résolution : 64 × 48
    Verifier Message    Cadence : 10.00 FPS
    Verifier Message    Images annoncées : 3
    Get Element Count    role=heading[name="Résultat de la vérification"]    ==    0

A3.3 - Fichier video vide
    Ouvrir Reference Eligible
    Charger Video    ${VIDEO_VIDE}
    Verifier Message    Le fichier vidéo est vide.
    Wait For Elements State    ${PREPARER}    disabled

A3.4 - Fichier corrompu avec extension acceptee
    Ouvrir Reference Eligible
    Charger Video    ${VIDEO_FAUSSE}
    Verifier Message    Impossible de lire la vidéo.
    Wait For Elements State    ${PREPARER}    disabled

A3.5 - Extension interdite
    Ouvrir Reference Eligible
    Charger Video    ${INTERDITE}
    Wait For Elements State    text=/not allowed/i    visible
    Wait For Elements State    ${PREPARER}    disabled

A3.6 - Nombre d'images different non bloquant
    Ouvrir Reference Eligible
    Charger Video Valide    ${VIDEO_5}
    Verifier Message    Images annoncées : 5
    Verifier Message    Le nombre d'images annoncé diffère de la référence. La vérification reste possible.
    Wait For Elements State    ${PREPARER}    enabled

A3.7 - Retrait de la video
    Ouvrir Reference Eligible
    Charger Video Valide    ${VIDEO_3}
    Click    role=button[name="Remove video_a3_3images.mp4"]
    Wait For Elements State    ${PREPARER}    disabled
    Get Element Count    text=${VALIDE}    ==    0

A3.8 - Reference non finalisee
    ${meta}=    Preparer Reference Assureur    en_cours
    Ouvrir Consultation
    Consulter Reference    ${meta}[id]
    Verifier Message    Trajet non finalisé.
    Get Element Count    ${UPLOAD}    ==    0
    Get Element Count    ${PREPARER}    ==    0

A3.9 - Changement de trajet sans reutilisation du fichier
    ${autre}=    Preparer Reference Assureur    termine
    ${meta}=    Ouvrir Reference Eligible
    Charger Video Valide    ${VIDEO_3}
    Click    role=button[name="Retour aux résultats"]
    # Attendre le rendu complet de la liste et des critères précédents.
    Wait For Elements State    role=heading[name="Détail du trajet"]    detached    timeout=20s
    Wait For Elements State    text=Critères soumis : trajet=${meta}[id]    visible    timeout=20s
    Wait For Elements State    css=code:has-text("${meta}[id]")    visible
    Wait For Elements State    role=button[name="Rechercher"]    enabled
    Consulter Reference    ${autre}[id]
    Wait For Elements State    ${UPLOAD}    attached
    Wait For Elements State    ${PREPARER}    disabled
    Get Element Count    text=${VALIDE}    ==    0
