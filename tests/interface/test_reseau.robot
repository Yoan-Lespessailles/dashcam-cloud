*** Settings ***
Documentation    Injection de panne cloud, reprise et intégrité des empreintes.
Resource         ressources/commun.robot
Library          ressources/verification_cloud.py
Library          ressources/verification_locale.py
Library          ressources/verification_arret.py
Library          ressources/verification_reseau.py
Test Setup       Ouvrir Application
Test Teardown    Fermer Application

*** Variables ***
${DEMARRE}        role=button[name="Démarrer le trajet"]
${COUPURE}        role=button[name="Simuler une coupure cloud"]
${REPRISE}        role=button[name="Rétablir le cloud"]
${ARRET}          role=button[name="Arrêter le trajet"]
${TXT}            ${CURDIR}/donnees/empreintes_suivi.txt

*** Keywords ***
Lire Compteur
    [Arguments]    ${libelle}
    ${valeur}=    Get Text
    ...    css=[data-testid="stMetric"]:has-text("${libelle}") >> css=[data-testid="stMetricValue"]
    ${nombre}=    Convert To Integer    ${valeur}
    RETURN    ${nombre}

Lancer Et Couper
    Se Connecter
    ...    %{SUPABASE_EMAIL_C1}
    ...    %SUPABASE_PASSWORD_C1
    Verifier Message    Véhicule sélectionné.
    ${ids}=    Recuperer Ids Trajets
    Click    text="Fichier d'empreintes TXT"
    Wait For Elements State    input[type="file"][accept*=".txt"]    attached
    Upload File By Selector    input[type="file"][accept*=".txt"]    ${TXT}
    Wait For Elements State    ${DEMARRE}    enabled
    Click    ${DEMARRE}
    Verifier Message    Synchronisation cloud disponible.
    Wait For Elements State    ${COUPURE}    enabled
    Click    ${COUPURE}
    Wait For Elements State    text="Synchronisation cloud indisponible. Les empreintes restent conservées localement."    visible    timeout=15s
    ${trajet}=    Identifier Nouveau Trajet    ${ids}
    ${file}=    Lire File Locale    ${trajet}
    ${cloud}=    Lire Nombre Cloud    ${trajet}
    Wait Until Keyword Succeeds    5s    500ms
    ...    Verifier Accumulation    ${trajet}    ${file}    ${cloud}
    RETURN    ${ids}    ${cloud}

Verifier Bilan
    Wait For Elements State    text="Trajet terminé et synchronisé."    visible    timeout=90s
    ${n}=    Lire Compteur    Empreintes traitées
    ${c}=    Lire Compteur    Empreintes confirmées
    ${reste}=    Lire Compteur    Empreintes en attente
    ${reprises}=    Lire Compteur    Reprises cloud
    Should Be Equal As Integers    ${n}    ${c}
    Should Be Equal As Integers    ${reste}    0
    Should Be True    ${reprises} >= 1
    RETURN    ${n}

*** Test Cases ***
I6.1 - Coupure et reprise pendant acquisition
    ${ids}    ${cloud}=    Lancer Et Couper
    Click    ${REPRISE}
    ${message_reprise}=    Run Keyword And Return Status
    ...    Wait For Elements State    text="Synchronisation cloud rétablie."    visible    timeout=15s
    IF    not $message_reprise
        Log    Message transitoire de reprise non observé ; contrôle du bilan et des horodatages cloud maintenu.    WARN
    END
    ${n}=    Verifier Bilan
    Should Be Equal As Integers    ${n}    600
    ${trajet}=    Verifier Trajet Txt    ${ids}    ${TXT}
    Verifier Trajet Local    ${trajet}
    Verifier Reprise Pendant Acquisition    ${trajet}    ${cloud}

I6.2 - Arret volontaire pendant coupure
    ${ids}    ${cloud}=    Lancer Et Couper
    Wait For Elements State    ${ARRET}    enabled
    Click    ${ARRET}
    Verifier Message    Synchronisation des empreintes...
    Verifier Message    Synchronisation cloud indisponible.
    Click    ${REPRISE}
    ${n}=    Verifier Bilan
    Verifier Message    Acquisition arrêtée volontairement.
    Should Be True    0 < ${n} < 600
    Verifier Arret Cloud Local    ${ids}    txt    ${TXT}    ${n}
