*** Settings ***
Documentation    C5 - Capture physique depuis le conducteur, lecture cloud indépendante et vérification de trois vidéos depuis l'assureur.
Library          Browser    enable_playwright_debug=${False}
Library          ../interface/ressources/verification_cloud.py
Library          ../interface/ressources/verification_camera.py
Library          ressources/verification_c5.py
Test Teardown    Run Keywords    Close Browser    AND    Nettoyer Variantes Camera
Test Timeout     5 minutes

*** Variables ***
${URL_CONDUCTEUR}    http://localhost:8501
${URL_ASSUREUR}      http://localhost:8502
${DEMARRE}           role=button[name="Démarrer le trajet"]
${ARRET}             role=button[name="Arrêter le trajet"]
${UPLOAD}            input[type="file"][accept*=".mkv"]
${VERIFIER}          role=button[name="Vérifier l'intégrité"]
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

Lire Compteur
    [Arguments]    ${libelle}
    ${valeur}=    Get Text
    ...    css=[data-testid="stMetric"]:has-text("${libelle}") >> css=[data-testid="stMetricValue"]
    ${nombre}=    Convert To Integer    ${valeur}
    RETURN    ${nombre}

Verifier Compteur Evolutif
    [Arguments]    ${avant}
    ${actuel}=    Lire Compteur    Empreintes traitées
    Should Be True    ${actuel} > ${avant} and ${actuel} >= 10

Produire Trajet Camera
    New Browser    chromium    headless=False
    New Context    viewport={'width': 400, 'height': 844}
    New Page    ${URL_CONDUCTEUR}
    Se Connecter    input[placeholder="conducteur@exemple.com"]    %{SUPABASE_EMAIL_C1}    %SUPABASE_PASSWORD_C1
    Verifier Message    Véhicule sélectionné.
    ${ids_avant}=    Recuperer Ids Trajets
    Click    text="Caméra locale"
    Wait For Elements State    text="La caméra du poste qui exécute Streamlit sera utilisée. Aucun fichier à sélectionner."    visible    timeout=30s
    Wait For Elements State    ${DEMARRE}    enabled
    Click    ${DEMARRE}
    Wait For Elements State    ${ARRET}    enabled    timeout=20s
    Verifier Message    Acquisition en cours
    ${avant}=    Lire Compteur    Empreintes traitées
    Wait Until Keyword Succeeds    8s    500ms    Verifier Compteur Evolutif    ${avant}
    Click    ${ARRET}
    Wait For Elements State    text="Trajet terminé et synchronisé."    visible    timeout=90s
    Verifier Message    Acquisition arrêtée volontairement.
    Verifier Message    Vidéo locale vérifiée.
    ${nombre}=    Lire Compteur    Empreintes traitées
    ${confirmees}=    Lire Compteur    Empreintes confirmées
    ${attente}=    Lire Compteur    Empreintes en attente
    ${video}=    Lire Compteur    Images vidéo vérifiées
    Should Be Equal As Integers    ${nombre}    ${confirmees}
    Should Be Equal As Integers    ${attente}    0
    Should Be Equal As Integers    ${video}    ${nombre}
    ${id}=    Identifier Nouveau Trajet    ${ids_avant}
    ${chemin}=    Verifier Camera Cloud Local    ${id}    ${nombre}
    Verifier Message    ${chemin}
    Log To Console    C5 - Trajet caméra : ${id}, ${nombre} images confirmées.
    RETURN    ${id}    ${nombre}    ${chemin}

Consulter Trajet Assureur
    [Arguments]    ${id}    ${nombre}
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
    Verifier Message    Empreintes déclarées : ${nombre}
    Verifier Message    Référence potentiellement exploitable.
    Wait For Elements State    ${VERIFIER}    disabled

Verifier Une Video
    [Arguments]    ${fichier}    ${verdict}    ${nombre}
    Upload File By Selector    ${UPLOAD}    ${fichier}
    Verifier Message    Vidéo lisible. Contrôle préalable validé.
    Wait For Elements State    ${VERIFIER}    enabled
    Get Element Count    ${RESULTAT}    ==    0
    Click    ${VERIFIER}
    Wait For Elements State    ${RESULTAT}    visible    timeout=60s
    Wait For Elements State    text="Verdict : ${verdict}"    visible    timeout=60s
    Wait For Elements State    ${DIAGNOSTIC}    visible    timeout=60s
    Verifier Message    Images attendues : ${nombre}

Retirer Video
    [Arguments]    ${nom}
    Click    role=button[name="Remove ${nom}"]
    Wait For Elements State    ${VERIFIER}    disabled
    Wait For Elements State    ${RESULTAT}    detached
    Wait For Elements State    ${DIAGNOSTIC}    detached

*** Test Cases ***
C5.1 - Capture physique conducteur cloud assureur
    ${id}    ${nombre}    ${reference}=    Produire Trajet Camera
    ${nombre_cloud}=    Verifier Reference Assureur    ${id}    ${reference}    ${nombre}
    Should Be Equal As Integers    ${nombre_cloud}    ${nombre}
    ${variantes}=    Creer Variantes Camera    ${reference}    ${nombre}
    ${reste}=    Evaluate    ${nombre} - 1
    Consulter Trajet Assureur    ${id}    ${nombre}

    Verifier Une Video    ${reference}    CONFORME    ${nombre}
    Verifier Message    Images analysées : ${nombre}
    Verifier Message    Images conformes : ${nombre}
    Verifier Message    Images divergentes : 0
    Verifier Message    Images manquantes : 0
    Verifier Message    Images supplémentaires : 0
    Verifier Message    Correspondances ordonnées : ${nombre}
    Verifier Message    Aucune anomalie après alignement.
    Log To Console    C5 - Original : CONFORME (${nombre}/${nombre}).
    Retirer Video    video.mkv

    Verifier Une Video    ${variantes}[modifiee]    NON CONFORME    ${nombre}
    Verifier Message    Images analysées : ${nombre}
    Verifier Message    Images conformes : ${reste}
    Verifier Message    Images divergentes : 1
    Verifier Message    Images manquantes : 0
    Verifier Message    Images supplémentaires : 0
    # Les images physiques peuvent être identiques. Ne pas imposer un alignement
    # unique en présence de répétitions : la comparaison positionnelle reste exacte.
    IF    ${variantes}[distinctes]
        Verifier Message    Correspondances ordonnées : ${reste}
        Verifier Message    Blocs de remplacement : 1
        Verifier Message    Anomalie 1 : Remplacement | Référence : ${variantes}[indice] | Vidéo : ${variantes}[indice]
    ELSE
        Log To Console    C5 - Répétitions : localisation exacte de l'alignement non imposée.
    END
    Log To Console    C5 - Modification : NON CONFORME (1 divergence positionnelle).
    Retirer Video    camera_modifiee.mkv

    Verifier Une Video    ${variantes}[suppression]    NON CONFORME    ${nombre}
    Verifier Message    Images analysées : ${reste}
    Verifier Message    Images conformes : ${reste}
    Verifier Message    Images divergentes : 0
    Verifier Message    Images manquantes : 1
    Verifier Message    Images supplémentaires : 0
    Verifier Message    Correspondances ordonnées : ${reste}
    Verifier Message    Suppressions (images) : 1
    Verifier Message    Blocs de remplacement : 0
    Verifier Message    Anomalie 1 : Suppression | Référence : ${reste} | Vidéo : —
    Log To Console    C5 - Suppression finale : NON CONFORME (1 image manquante).
    Retirer Video    camera_suppression.mkv

    Verifier Une Video    ${reference}    CONFORME    ${nombre}
    Verifier Message    Images conformes : ${nombre}
    Verifier Message    Aucune anomalie après alignement.
    Log To Console    C5 - Retour à l'original : CONFORME.
    Log To Console    TEST CAMERA BOUT EN BOUT VALIDE
