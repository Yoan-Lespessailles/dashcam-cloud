*** Settings ***
Documentation    Reprise depuis une nouvelle session navigateur et vérification indépendante.
Resource         ressources/commun.robot
Library          ressources/verification_cloud.py
Library          ressources/verification_reprise.py
Test Setup       Ouvrir Application
Test Teardown    Fermer Application

*** Keywords ***
Lire Compteur Reprise
    [Arguments]    ${libelle}
    ${valeur}=    Get Text
    ...    css=[data-testid="stMetric"]:has-text("${libelle}") >> css=[data-testid="stMetricValue"]
    ${nombre}=    Convert To Integer    ${valeur}
    RETURN    ${nombre}

Reprendre Et Verifier
    [Arguments]    ${trajet}    ${reference}    ${avant}    ${reste}
    Se Connecter    %{SUPABASE_EMAIL_C1}    %SUPABASE_PASSWORD_C1
    Verifier Message    Véhicule sélectionné.
    Click    text="Trajets à synchroniser"
    # La fixture vient d'être créée : c'est le trajet récupérable le plus récent.
    Wait For Elements State    css=code:has-text("${trajet}")    visible
    ${n}=    Lire Compteur Reprise    Empreintes à synchroniser
    Should Be Equal As Integers    ${n}    ${reste}
    Click    role=button[name="Reprendre la synchronisation"]
    Wait For Elements State    text="Synchronisation reprise et trajet terminé."    visible    timeout=90s
    ${total}=    Lire Compteur Reprise    Empreintes confirmées
    ${restantes}=    Lire Compteur Reprise    Empreintes en attente
    ${nouvelles}=    Lire Compteur Reprise    Confirmées pendant la reprise
    Should Be Equal As Integers    ${total}    10
    Should Be Equal As Integers    ${restantes}    0
    Should Be Equal As Integers    ${nouvelles}    ${reste}
    Verifier Reprise Cloud Local    ${trajet}    ${reference}    ${avant}
    Click    role=button[name="Retour à l'accueil"]
    Verifier Message    Nouveau trajet

*** Test Cases ***
I7.1 - Reprise des empreintes apres ouverture
    ${trajet}    ${reference}=    Preparer Trajet A Reprendre
    ${avant}=    Recuperer Ids Trajets
    Reprendre Et Verifier    ${trajet}    ${reference}    ${avant}    7

I7.2 - Reprise avec file vide et RPC restant
    ${trajet}    ${reference}=    Preparer Trajet A Reprendre    ${True}
    ${avant}=    Recuperer Ids Trajets
    Reprendre Et Verifier    ${trajet}    ${reference}    ${avant}    0

I7.3 - Trajet non expose a un autre conducteur
    ${trajet}    ${reference}=    Preparer Trajet A Reprendre
    ${avant}=    Recuperer Ids Trajets
    Se Connecter    %{SUPABASE_EMAIL_C2}    %SUPABASE_PASSWORD_C2
    Verifier Message    Aucun véhicule n'est associé
    Wait For Elements State    text="Trajets à synchroniser"    detached
    Wait For Elements State    css=code:has-text("${trajet}")    detached
    Se Deconnecter
    Reprendre Et Verifier    ${trajet}    ${reference}    ${avant}    7
