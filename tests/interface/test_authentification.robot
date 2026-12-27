*** Settings ***
Documentation    Validation fonctionnelle de l'authentification.
Resource         ressources/commun.robot

Test Setup       Ouvrir Application
Test Teardown    Fermer Application


*** Test Cases ***
I1.1 - Conducteur avec véhicule
    Se Connecter
    ...    %{SUPABASE_EMAIL_C1}
    ...    %SUPABASE_PASSWORD_C1

    Verifier Message    Bienvenue, Conducteur1
    Verifier Message    Véhicule sélectionné.
    Verifier Message    CT 564 YY


I1.2 - Conducteur sans véhicule
    Se Connecter
    ...    %{SUPABASE_EMAIL_C2}
    ...    %SUPABASE_PASSWORD_C2

    Verifier Message    Bienvenue, Conducteur2
    Verifier Message    Aucun véhicule n'est associé

I1.3 - Compte assureur
    Se Connecter
    ...    %{SUPABASE_EMAIL_A}
    ...    %SUPABASE_PASSWORD_A

    Verifier Message    Ce compte ne possède pas de profil conducteur.
    Wait For Elements State    ${BOUTON_CONNEXION}    visible
    Get Element Count    text=Mon véhicule    ==    0

I1.4 - Mot de passe incorrect
    Fill Text    ${CHAMP_EMAIL}    %{SUPABASE_EMAIL_C1}
    Fill Text    ${CHAMP_MDP}    mot_de_passe_fictif_incorrect
    Click    ${BOUTON_CONNEXION}

    Verifier Message    Connexion impossible.
    Wait For Elements State    ${BOUTON_CONNEXION}    visible
    Get Element Count    text=Mon véhicule    ==    0

I1.5.1 - Identifiants vides
    Click    ${BOUTON_CONNEXION}

    Verifier Message    Veuillez renseigner vos identifiants.


I1.5.2 - Mot de passe vide
    Fill Text    ${CHAMP_EMAIL}    %{SUPABASE_EMAIL_C1}
    Click    ${BOUTON_CONNEXION}

    Verifier Message    Veuillez renseigner vos identifiants.


I1.5.3 - Adresse email vide
    Fill Text    ${CHAMP_MDP}    mot_de_passe_fictif
    Click    ${BOUTON_CONNEXION}

    Verifier Message    Veuillez renseigner vos identifiants.

I1.6 - Déconnexion et changement de compte
    Se Connecter
    ...    %{SUPABASE_EMAIL_C1}
    ...    %SUPABASE_PASSWORD_C1

    Verifier Message    Bienvenue, Conducteur1
    Verifier Message    Véhicule sélectionné.

    Se Deconnecter

    Reload

    Wait For Elements State
    ...    ${BOUTON_CONNEXION}
    ...    visible

    Se Connecter
    ...    %{SUPABASE_EMAIL_C2}
    ...    %SUPABASE_PASSWORD_C2

    Verifier Message    Bienvenue, Conducteur2
    Verifier Message    Aucun véhicule n'est associé

    Get Element Count    text=CT 564 YY    ==    0
    Get Element Count    text=Bienvenue, Conducteur1    ==    0

I1.7 - Adaptation mobile
    ${resultat}=    Evaluate JavaScript    ${None}
    ...    () => document.documentElement.scrollWidth <= window.innerWidth

    Should Be True    ${resultat}

    Wait For Elements State    ${CHAMP_EMAIL}    visible
    Wait For Elements State    ${CHAMP_MDP}    visible
    Wait For Elements State    ${BOUTON_CONNEXION}    visible

    Se Connecter
    ...    %{SUPABASE_EMAIL_C1}
    ...    %SUPABASE_PASSWORD_C1

    Verifier Message    Véhicule sélectionné.

    Wait For Elements State    role=combobox    visible

    ${resultat}=    Evaluate JavaScript    ${None}
    ...    () => document.documentElement.scrollWidth <= window.innerWidth

    Should Be True    ${resultat}