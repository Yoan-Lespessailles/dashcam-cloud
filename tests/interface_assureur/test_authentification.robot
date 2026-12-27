*** Settings ***
Documentation    A1 - Authentification et contrôle du profil assureur.
Resource         ressources/commun.robot

Test Setup       Ouvrir Application Assureur
Test Teardown    Fermer Application Assureur

*** Test Cases ***
A1.1 - Connexion assureur
    Se Connecter    %{SUPABASE_EMAIL_A}    %SUPABASE_PASSWORD_A
    Verifier Acces Autorise
    Click    text=Mon compte
    Verifier Message    %{SUPABASE_EMAIL_A}

A1.2 - Refus conducteur 1
    Se Connecter    %{SUPABASE_EMAIL_C1}    %SUPABASE_PASSWORD_C1
    Verifier Acces Refuse    Ce compte ne possède pas de profil assureur.

A1.3 - Refus conducteur 2
    Se Connecter    %{SUPABASE_EMAIL_C2}    %SUPABASE_PASSWORD_C2
    Verifier Acces Refuse    Ce compte ne possède pas de profil assureur.

A1.4 - Mot de passe incorrect
    Fill Text    ${CHAMP_EMAIL}    %{SUPABASE_EMAIL_A}
    Fill Text    ${CHAMP_MDP}    mot_de_passe_fictif_incorrect
    Click    ${BOUTON_CONNEXION}
    Verifier Acces Refuse    Connexion impossible.

A1.5.1 - Identifiants vides
    Click    ${BOUTON_CONNEXION}
    Verifier Acces Refuse    Veuillez renseigner vos identifiants.

A1.5.2 - Mot de passe vide
    Fill Text    ${CHAMP_EMAIL}    %{SUPABASE_EMAIL_A}
    Click    ${BOUTON_CONNEXION}
    Verifier Acces Refuse    Veuillez renseigner vos identifiants.

A1.5.3 - Adresse email vide
    Fill Text    ${CHAMP_MDP}    mot_de_passe_fictif
    Click    ${BOUTON_CONNEXION}
    Verifier Acces Refuse    Veuillez renseigner vos identifiants.

A1.6 - Deconnexion et changement de compte
    Se Connecter    %{SUPABASE_EMAIL_A}    %SUPABASE_PASSWORD_A
    Verifier Acces Autorise
    Se Deconnecter
    Reload
    Wait For Elements State    ${BOUTON_CONNEXION}    visible
    Se Connecter    %{SUPABASE_EMAIL_C1}    %SUPABASE_PASSWORD_C1
    Verifier Acces Refuse    Ce compte ne possède pas de profil assureur.
    Se Connecter    %{SUPABASE_EMAIL_A}    %SUPABASE_PASSWORD_A
    Verifier Acces Autorise

A1.7 - Adaptation ecran ordinateur
    ${resultat}=    Evaluate JavaScript    ${None}
    ...    () => document.documentElement.scrollWidth <= window.innerWidth
    Should Be True    ${resultat}
    Wait For Elements State    ${CHAMP_EMAIL}    visible
    Wait For Elements State    ${CHAMP_MDP}    visible
    Se Connecter    %{SUPABASE_EMAIL_A}    %SUPABASE_PASSWORD_A
    Verifier Acces Autorise
    ${resultat}=    Evaluate JavaScript    ${None}
    ...    () => document.documentElement.scrollWidth <= window.innerWidth
    Should Be True    ${resultat}
