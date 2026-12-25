*** Settings ***
Documentation    Vérification de l'environnement de test.
Library          Browser

*** Variables ***
${URL}    http://localhost:8501

*** Test Cases ***
Vérification de l'accès à Smart Dashcam
    New Browser    chromium    headless=False
    New Page    ${URL}
    Wait For Elements State    text=Smart Dashcam    visible
    Wait For Elements State    text=Se connecter    visible
    [Teardown]    Close Browser