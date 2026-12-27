*** Settings ***
Documentation    C4 : sélection, acquisition physique et arrêt depuis l'interface mobile simulée.
Resource         ressources/commun.robot
Library          ressources/verification_cloud.py
Library          ressources/verification_camera.py
Test Setup       Ouvrir Application
Test Teardown    Fermer Application

*** Variables ***
${DEMARRE}        role=button[name="Démarrer le trajet"]
${ARRET}          role=button[name="Arrêter le trajet"]
${NOUVEAU}        role=button[name="Préparer un nouveau trajet"]
${CHAMP_VIDEO}    input[type="file"][accept*=".mp4"]
${CHAMP_TXT}      input[type="file"][accept*=".txt"]

*** Keywords ***
Connecter Conducteur 1
    Se Connecter    %{SUPABASE_EMAIL_C1}    %SUPABASE_PASSWORD_C1
    Verifier Message    Véhicule sélectionné.

Selectionner Camera
    Click    text="Caméra locale"
    Verifier Message    Aucun fichier à sélectionner.
    Wait For Elements State    ${DEMARRE}    enabled
    Get Element Count    input[type="file"]    ==    0

Lire Compteur
    [Arguments]    ${libelle}
    ${valeur}=    Get Text
    ...    css=[data-testid="stMetric"]:has-text("${libelle}") >> css=[data-testid="stMetricValue"]
    ${nombre}=    Convert To Integer    ${valeur}
    RETURN    ${nombre}

Verifier Compteur Evolutif
    [Arguments]    ${avant}
    ${actuel}=    Lire Compteur    Empreintes traitées
    Should Be True    ${actuel} > ${avant}

*** Test Cases ***
C4.I1 - Selection camera sans fichier et retour aux sources finies
    Connecter Conducteur 1
    Selectionner Camera
    Click    text="Simulation vidéo"
    Wait For Elements State    ${CHAMP_VIDEO}    attached
    Wait For Elements State    ${DEMARRE}    disabled
    Click    text="Fichier d'empreintes TXT"
    Wait For Elements State    ${CHAMP_TXT}    attached
    Wait For Elements State    ${DEMARRE}    disabled
    Selectionner Camera

C4.I2 - Capture physique et arret volontaire
    Connecter Conducteur 1
    ${ids_avant}=    Recuperer Ids Trajets
    Selectionner Camera
    Click    ${DEMARRE}
    Wait For Elements State    ${ARRET}    enabled    timeout=20s
    Verifier Message    Acquisition en cours
    Verifier Message    Capture en direct : nombre total d'images non prédéfini.
    Get Element Count    text=/Progression :/    ==    0
    ${avant}=    Lire Compteur    Empreintes traitées
    Wait Until Keyword Succeeds    5s    500ms    Verifier Compteur Evolutif    ${avant}
    Click    ${ARRET}
    Wait For Elements State    text="Trajet terminé et synchronisé."    visible    timeout=90s
    Verifier Message    Acquisition arrêtée volontairement.
    Verifier Message    Vidéo locale vérifiée.
    ${nombre}=    Lire Compteur    Empreintes traitées
    ${confirmees}=    Lire Compteur    Empreintes confirmées
    ${attente}=    Lire Compteur    Empreintes en attente
    ${video}=    Lire Compteur    Images vidéo vérifiées
    Should Be True    ${nombre} > ${avant}
    Should Be Equal As Integers    ${nombre}    ${confirmees}
    Should Be Equal As Integers    ${attente}    0
    Should Be Equal As Integers    ${video}    ${nombre}
    ${trajet}=    Identifier Nouveau Trajet    ${ids_avant}
    ${chemin}=    Verifier Camera Cloud Local    ${trajet}    ${nombre}
    Wait For Elements State    text="${chemin}"    visible
    ${taille}=    Evaluate    os.path.getsize($chemin)    modules=os
    IF    ${taille} <= 100 * 1024**2
        Wait For Elements State    role=button[name="Télécharger la vidéo MKV"]    visible
    ELSE
        Verifier Message    Vidéo supérieure à 100 Mio
    END
    Get Element Count    ${ARRET}    ==    0
    Log To Console    C4 : ${nombre} images conformes, trajet ${trajet}.
    Log To Console    Vidéo : ${chemin}
    Click    ${NOUVEAU}
    Verifier Message    Nouveau trajet
