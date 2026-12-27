*** Settings ***
Documentation    A6 - Un trajet est réellement produit par l'application conducteur, contrôlé en lecture seule dans Supabase, puis vérifié dans l'application assureur.
Library          Browser    enable_playwright_debug=${False}
Library          ressources/verification_a6.py
Test Teardown    Close Browser
Test Timeout     5 minutes

*** Variables ***
${URL_CONDUCTEUR}    http://localhost:8501
${URL_ASSUREUR}      http://localhost:8502
${DOSSIER}           ${CURDIR}/donnees
${REFERENCE}         ${DOSSIER}/video_a6_reference.mkv
${MODIFIEE}          ${DOSSIER}/video_a6_modifiee.mkv
${SUPPRESSION}       ${DOSSIER}/video_a6_suppression.mkv
${UPLOAD}            input[type="file"][accept*=".mkv"]
${VERIFIER}          role=button[name="Vérifier l'intégrité"]
${BILAN}             role=heading[name="Bilan du trajet"]
${RESULTAT}          role=heading[name="Résultat de la vérification"]
${DIAGNOSTIC}        role=heading[name="Diagnostic après alignement"]

*** Keywords ***
Verifier Message
    [Arguments]    ${message}
    Wait For Elements State    text="${message}"    visible    timeout=30s

Se Connecter
    [Arguments]    ${champ_email}    ${email}    ${variable_mdp}
    Wait For Elements State    role=button[name="Se connecter"]    visible
    Fill Text    ${champ_email}    ${email}
    Fill Secret    input[placeholder="Votre mot de passe"]    ${variable_mdp}
    Click    role=button[name="Se connecter"]

Verifier Metrique
    [Arguments]    ${libelle}    ${valeur}
    ${selecteur}=    Set Variable    css=[data-testid="stMetric"]:has([data-testid="stMetricLabel"]:has-text("${libelle}")) [data-testid="stMetricValue"]
    Wait For Elements State    ${selecteur}    visible    timeout=30s
    Get Text    ${selecteur}    ==    ${valeur}

Produire Le Trajet Depuis Le Conducteur
    New Browser    chromium    headless=False
    New Context    viewport={'width': 400, 'height': 844}
    New Page    ${URL_CONDUCTEUR}
    Se Connecter    input[placeholder="conducteur@exemple.com"]    %{SUPABASE_EMAIL_C1}    %SUPABASE_PASSWORD_C1
    Verifier Message    Véhicule sélectionné.
    Wait For Elements State    ${UPLOAD}    attached
    Upload File By Selector    ${UPLOAD}    ${REFERENCE}
    Verifier Message    Fichier sélectionné.
    Wait For Elements State    role=button[name="Démarrer le trajet"]    enabled
    Click    role=button[name="Démarrer le trajet"]
    Wait For Elements State    ${BILAN}    visible    timeout=120s
    Verifier Message    Trajet terminé et synchronisé.
    Verifier Metrique    Empreintes traitées    600
    Verifier Metrique    Empreintes confirmées    600
    Verifier Metrique    Empreintes en attente    0
    Wait For Elements State    css=code    visible
    Get Element Count    css=code    ==    1
    ${texte}=    Get Text    css=code
    ${id}=    Valider Identifiant Trajet    ${texte}
    Log To Console    \nA6 - Trajet créé depuis l'application conducteur : ${id}
    RETURN    ${id}

Consulter Le Meme Trajet Depuis Assureur
    [Arguments]    ${id}
    # Nouveau contexte : aucun cookie ni état applicatif conducteur partagé.
    New Context    viewport={'width': 1280, 'height': 800}
    New Page    ${URL_ASSUREUR}
    Se Connecter    input[placeholder="assureur@exemple.com"]    %{SUPABASE_EMAIL_A}    %SUPABASE_PASSWORD_A
    Verifier Message    Accès assureur autorisé.
    Click    role=button[name="Consulter les trajets"]
    Verifier Message    Critères soumis : aucun filtre
    Fill Text    input[placeholder="UUID du trajet"]    ${id}
    Click    role=button[name="Rechercher"]
    Verifier Message    Critères soumis : trajet=${id}
    Wait For Elements State    css=code:has-text("${id}")    visible
    Wait Until Keyword Succeeds    10s    250ms    Get Element Count    role=button[name="Voir le trajet"]    ==    1
    Click    role=button[name="Voir le trajet"]
    Wait For Elements State    role=heading[name="Détail du trajet"]    visible
    Wait For Elements State    css=code:has-text("${id}")    visible
    Verifier Message    Statut : Terminé
    Verifier Message    Empreintes déclarées : 600
    Verifier Message    Référence potentiellement exploitable.
    Wait For Elements State    ${VERIFIER}    disabled

Verifier Une Video
    [Arguments]    ${fichier}    ${verdict}
    Upload File By Selector    ${UPLOAD}    ${fichier}
    Verifier Message    Vidéo lisible. Contrôle préalable validé.
    Wait For Elements State    ${VERIFIER}    enabled
    Get Element Count    ${RESULTAT}    ==    0
    Click    ${VERIFIER}
    Wait For Elements State    ${RESULTAT}    visible    timeout=60s
    Wait For Elements State    text="Verdict : ${verdict}"    visible    timeout=60s
    Wait For Elements State    ${DIAGNOSTIC}    visible    timeout=60s
    Verifier Message    Images attendues : 600

Retirer Video
    [Arguments]    ${nom}
    Click    role=button[name="Remove ${nom}"]
    Wait For Elements State    ${VERIFIER}    disabled
    Wait For Elements State    ${RESULTAT}    detached
    Wait For Elements State    ${DIAGNOSTIC}    detached

*** Test Cases ***
A6.1 - Trajet complet conducteur cloud assureur
    ${nombre}=    Verifier Fixtures A6    ${REFERENCE}    ${MODIFIEE}    ${SUPPRESSION}
    Should Be Equal As Integers    ${nombre}    600
    Log To Console    \nA6 - Fixtures 600 images et variantes validées.
    ${id}=    Produire Le Trajet Depuis Le Conducteur
    ${nombre_cloud}=    Verifier Reference Cloud    ${id}    ${REFERENCE}
    Should Be Equal As Integers    ${nombre_cloud}    600
    Log To Console    \nA6 - Supabase : 600 empreintes exactes, ordonnées, horodatées et trajet finalisé.
    Consulter Le Meme Trajet Depuis Assureur    ${id}
    Verifier Une Video    ${REFERENCE}    CONFORME
    Verifier Message    Images analysées : 600
    Verifier Message    Images conformes : 600
    Verifier Message    Correspondances ordonnées : 600
    Verifier Message    Aucune anomalie après alignement.
    Log To Console    \nA6 - Vidéo originale : CONFORME (600 correspondances).
    Retirer Video    video_a6_reference.mkv
    Verifier Une Video    ${MODIFIEE}    NON CONFORME
    Verifier Message    Images analysées : 600
    Verifier Message    Images divergentes : 1
    Verifier Message    Correspondances ordonnées : 599
    Verifier Message    Blocs de remplacement : 1
    Verifier Message    Anomalie 1 : Remplacement | Référence : 300 | Vidéo : 300
    Log To Console    \nA6 - Vidéo modifiée : NON CONFORME (remplacement à l'indice 300).
    Retirer Video    video_a6_modifiee.mkv
    Verifier Une Video    ${SUPPRESSION}    NON CONFORME
    Verifier Message    Images analysées : 599
    Verifier Message    Images divergentes : 299
    Verifier Message    Images manquantes : 1
    Verifier Message    Correspondances ordonnées : 599
    Verifier Message    Suppressions (images) : 1
    Verifier Message    Blocs de remplacement : 0
    Verifier Message    Anomalie 1 : Suppression | Référence : 300 | Vidéo : —
    Log To Console    \nA6 - Vidéo tronquée : NON CONFORME (suppression à l'indice 300).
    Retirer Video    video_a6_suppression.mkv
    Verifier Une Video    ${REFERENCE}    CONFORME
    Verifier Message    Aucune anomalie après alignement.
    Log To Console    \nA6 - Retour à la vidéo originale : CONFORME ; diagnostic réinitialisé.
