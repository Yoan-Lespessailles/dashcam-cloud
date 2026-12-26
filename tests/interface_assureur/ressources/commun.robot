*** Settings ***
Library    Browser    enable_playwright_debug=${False}

*** Variables ***
${URL}                  http://localhost:8502
${CHAMP_EMAIL}          input[placeholder="assureur@exemple.com"]
${CHAMP_MDP}            input[placeholder="Votre mot de passe"]
${BOUTON_CONNEXION}     role=button[name="Se connecter"]
${TABLEAU_DE_BORD}      role=heading[name="Tableau de bord"]

*** Keywords ***
Ouvrir Application Assureur
    New Browser    chromium    headless=False
    New Context    viewport={'width': 1280, 'height': 800}
    New Page    ${URL}
    Wait For Elements State    ${BOUTON_CONNEXION}    visible

Fermer Application Assureur
    Close Browser

Se Connecter
    [Arguments]    ${email}    ${variable_mdp}
    Fill Text    ${CHAMP_EMAIL}    ${email}
    Fill Secret    ${CHAMP_MDP}    ${variable_mdp}
    Click    ${BOUTON_CONNEXION}

Verifier Message
    [Arguments]    ${message}
    Wait For Elements State    text=${message}    visible

Verifier Acces Refuse
    [Arguments]    ${message}
    Verifier Message    ${message}
    Wait For Elements State    ${BOUTON_CONNEXION}    visible
    Get Element Count    ${TABLEAU_DE_BORD}    ==    0

Verifier Acces Autorise
    Wait For Elements State    ${TABLEAU_DE_BORD}    visible
    Verifier Message    Accès assureur autorisé.
    Get Element Count    ${BOUTON_CONNEXION}    ==    0

Se Deconnecter
    Click    text=Mon compte
    Click    role=button[name="Se déconnecter"]
    Wait For Elements State    ${BOUTON_CONNEXION}    visible
    Get Element Count    ${TABLEAU_DE_BORD}    ==    0
