*** Settings ***
Library    Browser    enable_playwright_debug=${False}

*** Variables ***
${URL}              http://localhost:8501
${CHAMP_EMAIL}      input[placeholder="conducteur@exemple.com"]
${CHAMP_MDP}        input[placeholder="Votre mot de passe"]
${BOUTON_CONNEXION}    role=button[name="Se connecter"]

*** Keywords ***
Ouvrir Application
    New Browser    chromium    headless=False
    New Context    viewport={'width': 400, 'height': 844}
    New Page    ${URL}
    Wait For Elements State    ${BOUTON_CONNEXION}    visible

Fermer Application
    Close Browser

Se Connecter
    [Arguments]    ${email}    ${variable_mdp}
    Fill Text    ${CHAMP_EMAIL}    ${email}
    Fill Secret    ${CHAMP_MDP}    ${variable_mdp}
    Click    ${BOUTON_CONNEXION}

Verifier Message
    [Arguments]    ${message}
    Wait For Elements State    text=${message}    visible

Se Deconnecter
    Click    text=Mon compte
    Click    role=button[name="Se déconnecter"]
    Wait For Elements State    ${BOUTON_CONNEXION}    visible