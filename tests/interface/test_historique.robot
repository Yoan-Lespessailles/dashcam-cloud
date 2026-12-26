*** Settings ***
Documentation    Historique cloud mobile, filtres, pagination et séparation des comptes.
Resource         ressources/commun.robot
Library          ressources/verification_cloud.py
Library          ressources/verification_historique.py
Test Setup       Ouvrir Application
Test Teardown    Fermer Application

*** Variables ***
${HISTORIQUE}     role=button[name="Consulter mes trajets"]
${STATUT}         css=[data-testid="stSelectbox"]:has-text("Filtrer par statut")
${UUID}           input[placeholder="Identifiant du trajet"]
${SUIVANT}        role=button[name="Suivant"]
${PRECEDENT}      role=button[name="Précédent"]
${VIDE}           Aucun trajet ne correspond à ces critères.

*** Keywords ***
Ouvrir Historique
    Wait For Elements State    ${HISTORIQUE}    visible
    Click    ${HISTORIQUE}
    Verifier Message    Historique des trajets
    Wait For Elements State    ${UUID}    visible

Connexion Historique C1
    Se Connecter    %{SUPABASE_EMAIL_C1}    %SUPABASE_PASSWORD_C1
    Ouvrir Historique

Rechercher Trajet
    [Arguments]    ${id}
    Fill Text    ${UUID}    ${id}
    Press Keys    ${UUID}    Enter

Choisir Statut
    [Arguments]    ${libelle}
    Evaluate JavaScript    ${STATUT}    (el) => el.scrollIntoView({block: "center"})
    Click    ${STATUT} >> role=button[name="Open"]
    Click    role=option[name="${libelle}"]
    Get Property    ${STATUT} >> role=combobox    value    ==    ${libelle}

Verifier Nombre Declare
    [Arguments]    ${attendu}
    Get Text
    ...    css=[data-testid="stMetric"]:has-text("Empreintes déclarées") >> css=[data-testid="stMetricValue"]
    ...    ==    ${attendu}

*** Test Cases ***
I8.1 - Consultation du trajet termine
    ${id}=    Preparer Trajet Historique    termine
    ${meta}=    Lire Metadonnees Historiques    ${id}
    ${avant}=    Recuperer Ids Trajets
    Connexion Historique C1
    Rechercher Trajet    ${id}
    Wait For Elements State    css=code:has-text("${id}")    visible
    Wait Until Keyword Succeeds    10s    250ms    Get Element Count    css=code    ==    1
    Verifier Message    Finalisation confirmée par le cloud.
    Verifier Message    Début : ${meta}[debut]
    Verifier Message    Fin : ${meta}[fin]
    Verifier Message    Durée : ${meta}[duree]
    Verifier Nombre Declare    3
    Verifier Message    ${meta}[vehicule]
    ${selecteur}=    Set Variable    css=[data-testid="stSelectbox"]:has-text("Filtrer par véhicule")
    Evaluate JavaScript    ${selecteur}    (el) => el.scrollIntoView({block: "center"})
    Click    ${selecteur} >> role=button[name="Open"]
    Click    role=option[name="${meta}[vehicule]"]
    Get Property    ${selecteur} >> role=combobox    value    ==    ${meta}[vehicule]
    Wait For Elements State    css=code:has-text("${id}")    visible
    Click    role=button[name="Retour au trajet"]
    Verifier Message    Nouveau trajet
    Verifier Absence Nouveau Trajet    ${avant}

I8.2 - Filtrage et trajet non finalise
    ${id}=    Preparer Trajet Historique    en_cours
    Connexion Historique C1
    Rechercher Trajet    ${id}
    Wait For Elements State    css=code:has-text("${id}")    visible
    Wait Until Keyword Succeeds    10s    250ms    Get Element Count    css=code    ==    1
    Verifier Nombre Declare    Non déclaré
    Verifier Message    Ce trajet n'est pas une référence finalisée.
    Verifier Message    Durée : Non disponible
    Choisir Statut    Terminé
    Verifier Message    ${VIDE}
    Wait For Elements State    css=code:has-text("${id}")    detached
    Choisir Statut    En cours
    Wait For Elements State    css=code:has-text("${id}")    visible

I8.3 - Pagination et actualisation
    Verifier Pagination Disponible
    Connexion Historique C1
    Verifier Message    Page 1
    Wait For Elements State    ${PRECEDENT}    disabled
    Wait For Elements State    ${SUIVANT}    enabled
    Click    ${SUIVANT}
    Verifier Message    Page 2
    Wait For Elements State    ${PRECEDENT}    enabled
    Click    ${PRECEDENT}
    Verifier Message    Page 1
    Click    role=button[name="Actualiser l'historique"]
    Verifier Message    Page 1

I8.4 - Separation des conducteurs
    ${id}=    Preparer Trajet Historique    termine
    Verifier Isolation Rls    ${id}
    Se Connecter    %{SUPABASE_EMAIL_C2}    %SUPABASE_PASSWORD_C2
    Ouvrir Historique
    Rechercher Trajet    ${id}
    Verifier Message    ${VIDE}
    Wait For Elements State    css=code:has-text("${id}")    detached
    Se Deconnecter
    Connexion Historique C1
    Rechercher Trajet    ${id}
    Wait For Elements State    css=code:has-text("${id}")    visible

I8.5 - UUID invalide puis recherche vide
    Connexion Historique C1
    Rechercher Trajet    identifiant-invalide
    Verifier Message    Saisissez un UUID de trajet valide.
    ${absent}=    Evaluate    str(uuid.uuid4())    modules=uuid
    Rechercher Trajet    ${absent}
    Verifier Message    ${VIDE}
