*** Settings ***
Documentation    Arrêt volontaire depuis l'interface et contrôle du préfixe transmis.
Resource         ressources/commun.robot
Library          ressources/verification_cloud.py
Library          ressources/verification_arret.py
Test Setup       Ouvrir Application
Test Teardown    Fermer Application

*** Variables ***
${ARRET}          role=button[name="Arrêter le trajet"]
${DEMARRE}        role=button[name="Démarrer le trajet"]
${NOUVEAU}        role=button[name="Préparer un nouveau trajet"]
${TXT}            ${CURDIR}/donnees/empreintes_suivi.txt
${VIDEO}          ${CURDIR}/donnees/video_suivi.mp4

*** Keywords ***
Lire Compteur
    [Arguments]    ${libelle}
    ${valeur}=    Get Text
    ...    css=[data-testid="stMetric"]:has-text("${libelle}") >> css=[data-testid="stMetricValue"]
    ${nombre}=    Convert To Integer    ${valeur}
    RETURN    ${nombre}

Arreter Et Verifier
    [Arguments]    ${source}    ${chemin}    ${total}
    Se Connecter
    ...    %{SUPABASE_EMAIL_C1}
    ...    %SUPABASE_PASSWORD_C1
    Verifier Message    Véhicule sélectionné.
    ${ids_avant}=    Recuperer Ids Trajets
    IF    '${source}' == 'txt'
        Click    text="Fichier d'empreintes TXT"
        ${champ}=    Set Variable    input[type="file"][accept*=".txt"]
    ELSE
        Click    text="Simulation vidéo"
        ${champ}=    Set Variable    input[type="file"][accept*=".mp4"]
    END
    Wait For Elements State    ${champ}    attached
    Upload File By Selector    ${champ}    ${chemin}
    Wait For Elements State    ${DEMARRE}    enabled
    Click    ${DEMARRE}
    Wait For Elements State    ${ARRET}    enabled    timeout=15s
    ${avant}=    Lire Compteur    Empreintes traitées
    Should Be True    0 < ${avant} < ${total}
    Click    ${ARRET}
    Wait For Elements State
    ...    text="Trajet terminé et synchronisé."
    ...    visible
    ...    timeout=90s
    Verifier Message    Acquisition arrêtée volontairement.
    ${nombre}=    Lire Compteur    Empreintes traitées
    ${confirmees}=    Lire Compteur    Empreintes confirmées
    ${attente}=    Lire Compteur    Empreintes en attente
    Should Be True    0 < ${avant} <= ${nombre} < ${total}
    Should Be Equal As Integers    ${nombre}    ${confirmees}
    Should Be Equal As Integers    ${attente}    0
    Get Element Count    ${ARRET}    ==    0
    Verifier Arret Cloud Local    ${ids_avant}    ${source}    ${chemin}    ${nombre}
    Log To Console    Arrêt : ${nombre}/${total} empreintes, toutes confirmées.
    Click    ${NOUVEAU}
    Verifier Message    Nouveau trajet
    Wait For Elements State    ${DEMARRE}    visible

*** Test Cases ***
I5.5.1 - Arret volontaire depuis TXT
    Arreter Et Verifier    txt    ${TXT}    600

I5.5.2 - Arret volontaire depuis video
    Arreter Et Verifier    video    ${VIDEO}    450
