*** Settings ***
Documentation    A5 - Diagnostic et localisation des anomalies par alignement.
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
${REORDONNEE}  ${DOSSIER}/video_a5_reordonnee.mkv
${DIAGNOSTIC}   role=heading[name="Diagnostic après alignement"]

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

Verifier Diagnostic
    [Arguments]    ${correspondances}    ${suppressions}    ${insertions}    ${remplacements}
    Wait For Elements State    ${DIAGNOSTIC}    visible    timeout=30s
    Verifier Message    Correspondances ordonnées : ${correspondances}
    Verifier Message    Suppressions (images) : ${suppressions}
    Verifier Message    Insertions (images) : ${insertions}
    Verifier Message    Blocs de remplacement : ${remplacements}

*** Test Cases ***
A5.1 - Aucune anomalie
    Ouvrir Reference Video
    Verifier Video    ${REFERENCE}    CONFORME
    Verifier Diagnostic    3    0    0    0
    Verifier Message    Aucune anomalie après alignement.

A5.2 - Localisation d'un remplacement
    Ouvrir Reference Video
    Verifier Video    ${MODIFIEE}    NON CONFORME
    Verifier Diagnostic    2    0    0    1
    Verifier Message    Images de référence dans les remplacements : 1
    Verifier Message    Images vidéo dans les remplacements : 1
    Verifier Message    Anomalie 1 : Remplacement | Référence : 1 | Vidéo : 1

A5.3 - Localisation d'une suppression
    Ouvrir Reference Video
    Verifier Video    ${SUPPRESSION}    NON CONFORME
    Verifier Diagnostic    2    1    0    0
    Verifier Message    Images divergentes : 1
    Verifier Message    Anomalie 1 : Suppression | Référence : 1 | Vidéo : —

A5.4 - Localisation d'une insertion
    Ouvrir Reference Video
    Verifier Video    ${INSERTION}    NON CONFORME
    Verifier Diagnostic    3    0    1    0
    Verifier Message    Images divergentes : 1
    Verifier Message    Anomalie 1 : Insertion | Référence : — | Vidéo : 2

A5.5 - Reordonnancement
    ${ref}=    Empreintes Independantes    ${REFERENCE}
    ${reord}=    Empreintes Independantes    ${REORDONNEE}
    Should Be Equal    ${reord}[0]    ${ref}[0]
    Should Be Equal    ${reord}[1]    ${ref}[2]
    Should Be Equal    ${reord}[2]    ${ref}[1]
    Length Should Be    ${reord}    3
    Ouvrir Reference Video
    Verifier Video    ${REORDONNEE}    NON CONFORME
    Verifier Diagnostic    2    1    1    0
    Verifier Message    Réordonnancement possible : mêmes empreintes et mêmes multiplicités, mais séquence différente.

A5.6 - Le diagnostic est efface au retrait du fichier
    Ouvrir Reference Video
    Verifier Video    ${MODIFIEE}    NON CONFORME
    Verifier Diagnostic    2    0    0    1
    Click    role=button[name="Remove video_a4_modifiee.mkv"]
    Wait For Elements State    ${DIAGNOSTIC}    detached
    Wait For Elements State    ${RESULTAT}    detached
    Verifier Video    ${REFERENCE}    CONFORME
    Verifier Diagnostic    3    0    0    0
    Get Element Count    text="Anomalie 1 : Remplacement | Référence : 1 | Vidéo : 1"    ==    0
