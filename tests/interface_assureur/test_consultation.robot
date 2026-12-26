*** Settings ***
Documentation    A2 - Recherche et consultation des trajets par l'assureur.
Resource         ressources/commun.robot
Library          ressources/verification_consultation.py
Test Setup       Ouvrir Application Assureur
Test Teardown    Fermer Application Assureur

*** Variables ***
${RECHERCHE}    role=button[name="Rechercher"]
${UUID_TRAJET}    input[placeholder="UUID du trajet"]
${UUID_CONDUCTEUR}    input[placeholder="UUID du conducteur"]
${PLAQUE}    input[placeholder="CT 564 YY"]
${SELECT_STATUT}    css=[data-testid="stSelectbox"]:has-text("Statut du trajet")
${VIDE}    Aucun trajet ne correspond à la recherche.
${DETAIL}    role=heading[name="Détail du trajet"]

*** Keywords ***
Ouvrir Consultation
    Se Connecter    %{SUPABASE_EMAIL_A}    %SUPABASE_PASSWORD_A
    Verifier Acces Autorise
    Click    role=button[name="Consulter les trajets"]
    Verifier Message    Recherche des trajets
    Wait For Elements State    ${RECHERCHE}    visible
    Verifier Message    Critères soumis : aucun filtre

Rechercher UUID
    [Arguments]    ${id}
    Fill Text    ${UUID_TRAJET}    ${id}
    Click    ${RECHERCHE}
    Verifier Message    Critères soumis : trajet=${id}

Ouvrir Liste Statuts
    [Arguments]    ${statut}
    ${visible}=    Run Keyword And Return Status    Wait For Elements State    role=option[name="${statut}"]    visible    timeout=300ms
    IF    not ${visible}
        Click    ${SELECT_STATUT} >> role=combobox
    END
    Wait For Elements State    role=option[name="${statut}"]    visible    timeout=2s

Choisir Statut
    [Arguments]    ${statut}    ${meta}
    Wait Until Keyword Succeeds    8s    250ms    Ouvrir Liste Statuts    ${statut}
    Click    role=option[name="${statut}"]
    Click    ${RECHERCHE}
    Verifier Message    Critères soumis : trajet=${meta}[id] | conducteur=${meta}[conducteur_id] | immatriculation=${meta}[plaque] | statut=${statut}

Ouvrir Detail Unique
    [Arguments]    ${id}
    Wait For Elements State    css=code:has-text("${id}")    visible
    Wait Until Keyword Succeeds    10s    250ms    Get Element Count    role=button[name="Voir le trajet"]    ==    1
    Click    role=button[name="Voir le trajet"]
    Wait For Elements State    ${DETAIL}    visible

*** Test Cases ***
A2.1 - Recherche exacte et consultation trajet termine
    ${meta}=    Preparer Reference Assureur    termine
    Ouvrir Consultation
    Rechercher UUID    ${meta}[id]
    Ouvrir Detail Unique    ${meta}[id]
    Verifier Message    Conducteur : ${meta}[nom]
    Verifier Message    Véhicule : ${meta}[vehicule]
    Verifier Message    Statut : Terminé
    Verifier Message    Empreintes déclarées : 3
    Verifier Message    Début : ${meta}[debut]
    Verifier Message    Fin : ${meta}[fin]
    Verifier Message    Expiration : ${meta}[expiration]
    Verifier Message    Référence potentiellement exploitable.
    Click    role=button[name="Retour aux résultats"]
    Wait For Elements State    css=code:has-text("${meta}[id]")    visible
    Click    role=button[name="Retour au tableau de bord"]
    Verifier Acces Autorise
    Get Element Count    ${RECHERCHE}    ==    0

A2.2 - Trajet non finalise
    ${meta}=    Preparer Reference Assureur    en_cours
    Ouvrir Consultation
    Rechercher UUID    ${meta}[id]
    Ouvrir Detail Unique    ${meta}[id]
    Verifier Message    Trajet non finalisé.
    Verifier Message    Empreintes déclarées : Non déclaré
    Verifier Message    Durée : Non disponible
    Get Element Count    text=Référence potentiellement exploitable.    ==    0

A2.3 - Filtres combines conducteur vehicule statut
    ${meta}=    Preparer Reference Assureur    termine
    Ouvrir Consultation
    Fill Text    ${UUID_TRAJET}    ${meta}[id]
    Fill Text    ${UUID_CONDUCTEUR}    ${meta}[conducteur_id]
    Fill Text    ${PLAQUE}    ${meta}[plaque]
    Choisir Statut    Terminé    ${meta}
    Wait For Elements State    css=code:has-text("${meta}[id]")    visible
    Choisir Statut    En cours    ${meta}
    Verifier Message    ${VIDE}
    Wait For Elements State    css=code:has-text("${meta}[id]")    detached
    Choisir Statut    Terminé    ${meta}
    Wait For Elements State    css=code:has-text("${meta}[id]")    visible

A2.4 - Pagination et actualisation
    Preparer Pagination Assureur
    Ouvrir Consultation
    Verifier Message    Page 1
    Wait For Elements State    role=button[name="Précédent"]    disabled
    Wait For Elements State    role=button[name="Suivant"]    enabled
    Get Element Count    role=button[name="Voir le trajet"]    ==    10
    Click    role=button[name="Suivant"]
    Verifier Message    Page 2
    Wait For Elements State    role=button[name="Précédent"]    enabled
    Click    role=button[name="Actualiser les résultats"]
    Verifier Message    Page 1

A2.5 - UUID invalide et UUID inconnu
    Ouvrir Consultation
    Rechercher UUID    invalide
    Verifier Message    Saisissez un UUID de trajet valide.
    ${inconnu}=    Evaluate    str(uuid.uuid4())    modules=uuid
    Rechercher UUID    ${inconnu}
    Verifier Message    ${VIDE}
    Get Element Count    role=button[name="Voir le trajet"]    ==    0

A2.6 - Conducteur refuse et consultation inaccessible
    Se Connecter    %{SUPABASE_EMAIL_C1}    %SUPABASE_PASSWORD_C1
    Verifier Acces Refuse    Ce compte ne possède pas de profil assureur.
    Get Element Count    role=button[name="Consulter les trajets"]    ==    0
    Get Element Count    ${RECHERCHE}    ==    0
