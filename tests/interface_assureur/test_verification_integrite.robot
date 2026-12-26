*** Settings ***
Documentation    A4 - Intégration du décodeur côté assureur avec référence Supabase réelle.
Resource         ressources/commun.robot
Library          ressources/verification_integrite.py
Library          ressources/verification_consultation.py
Test Setup       Ouvrir Application Assureur
Test Teardown    Fermer Application Assureur

*** Variables ***
${UPLOAD}        input[type="file"][accept*=".mkv"]
${VERIFIER}      role=button[name="Vérifier l'intégrité"]
${RESULTAT}      role=heading[name="Résultat de la vérification"]
${DOSSIER}       ${CURDIR}/donnees
${REFERENCE}    ${DOSSIER}/video_a4_reference.mkv
${MODIFIEE}     ${DOSSIER}/video_a4_modifiee.mkv
${SUPPRESSION}  ${DOSSIER}/video_a4_suppression.mkv
${INSERTION}    ${DOSSIER}/video_a4_insertion.mkv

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
    Verifier Message    Critères soumis : trajet=${id}
    Wait For Elements State    css=code:has-text("${id}")    visible
    Wait Until Keyword Succeeds    10s    250ms    Get Element Count    role=button[name="Voir le trajet"]    ==    1
    Click    role=button[name="Voir le trajet"]
    Wait For Elements State    role=heading[name="Détail du trajet"]    visible

Ouvrir Reference Video
    Verifier Fixtures A4    ${REFERENCE}    ${MODIFIEE}    ${SUPPRESSION}    ${INSERTION}
    ${id}=    Preparer Reference Video    ${REFERENCE}
    Ouvrir Consultation
    Consulter Reference    ${id}
    Verifier Message    Référence potentiellement exploitable.
    Wait For Elements State    ${UPLOAD}    attached
    Wait For Elements State    ${VERIFIER}    disabled
    RETURN    ${id}

Charger Video
    [Arguments]    ${path}
    Upload File By Selector    ${UPLOAD}    ${path}
    Verifier Message    Vidéo lisible. Contrôle préalable validé.
    Wait For Elements State    ${VERIFIER}    enabled

Verifier Video
    [Arguments]    ${path}    ${verdict}
    Charger Video    ${path}
    Click    ${VERIFIER}
    Wait For Elements State    ${RESULTAT}    visible    timeout=30s
    Wait For Elements State    text="Verdict : ${verdict}"    visible    timeout=30s

*** Test Cases ***
A4.1 - Video conforme
    Ouvrir Reference Video
    Verifier Video    ${REFERENCE}    CONFORME
    Verifier Message    Images attendues : 3
    Verifier Message    Images analysées : 3
    Verifier Message    Images conformes : 3
    Verifier Message    Images divergentes : 0
    Verifier Message    Images manquantes : 0
    Verifier Message    Images supplémentaires : 0

A4.2 - Modification d'une image
    Ouvrir Reference Video
    Verifier Video    ${MODIFIEE}    NON CONFORME
    Verifier Message    Images analysées : 3
    Verifier Message    Images conformes : 2
    Verifier Message    Images divergentes : 1

A4.3 - Suppression d'une image
    Ouvrir Reference Video
    Verifier Video    ${SUPPRESSION}    NON CONFORME
    Verifier Message    Images attendues : 3
    Verifier Message    Images analysées : 2
    Verifier Message    Images manquantes : 1

A4.4 - Insertion d'une image
    Ouvrir Reference Video
    Verifier Video    ${INSERTION}    NON CONFORME
    Verifier Message    Images attendues : 3
    Verifier Message    Images analysées : 4
    Verifier Message    Images supplémentaires : 1

A4.5 - Retrait et changement de video
    Ouvrir Reference Video
    Verifier Video    ${REFERENCE}    CONFORME
    Click    role=button[name="Remove video_a4_reference.mkv"]
    Wait For Elements State    ${VERIFIER}    disabled
    Wait For Elements State    ${RESULTAT}    detached
    Charger Video    ${MODIFIEE}
    Get Element Count    ${RESULTAT}    ==    0
    Click    ${VERIFIER}
    Wait For Elements State    text="Verdict : NON CONFORME"    visible    timeout=30s

A4.6 - Changement de trajet
    ${autre}=    Preparer Reference Video    ${REFERENCE}
    Ouvrir Reference Video
    Verifier Video    ${REFERENCE}    CONFORME
    Click    role=button[name="Retour aux résultats"]
    Wait For Elements State    role=button[name="Rechercher"]    visible
    Consulter Reference    ${autre}
    Wait For Elements State    ${VERIFIER}    disabled
    Get Element Count    ${RESULTAT}    ==    0

A4.7 - Trajet non finalise
    ${meta}=    Preparer Reference Assureur    en_cours
    Ouvrir Consultation
    Consulter Reference    ${meta}[id]
    Verifier Message    Trajet non finalisé.
    Get Element Count    ${VERIFIER}    ==    0
    Get Element Count    ${RESULTAT}    ==    0
