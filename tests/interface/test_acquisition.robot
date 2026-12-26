*** Settings ***
Documentation    Validation de la préparation d'un trajet.
Resource         ressources/commun.robot

Test Setup       Ouvrir Application
Test Teardown    Fermer Application


*** Variables ***
${BOUTON_DEMARRER}    role=button[name="Démarrer le trajet"]
${CHAMP_FICHIER}      input[type="file"]

${VIDEO_TEST}        ${CURDIR}/donnees/video_interface.mp4
${TXT_TEST}          ${CURDIR}/donnees/empreintes_interface.txt

${CHAMP_VIDEO}    input[type="file"][accept*=".mp4"]
${CHAMP_TXT}      input[type="file"][accept*=".txt"]

${TXT_VIDE}        ${CURDIR}/donnees/empreintes_vides.txt
${TXT_INVALIDE}    ${CURDIR}/donnees/empreintes_invalides.txt

${SELECTEUR_CADENCE}    css=[data-testid="stSelectbox"]:has-text("Cadence simulée")
${CHAMP_CADENCE}    ${SELECTEUR_CADENCE} >> role=combobox
${OUVRIR_CADENCE}   ${SELECTEUR_CADENCE} >> role=button[name="Open"]

${SUPPRIMER_FICHIER}    role=button[name="Remove empreintes_interface.txt"]

*** Keywords ***
Connecter Conducteur 1
    Se Connecter
    ...    %{SUPABASE_EMAIL_C1}
    ...    %SUPABASE_PASSWORD_C1

    Verifier Message    Véhicule sélectionné.
    Verifier Message    Nouveau trajet


Selectionner Source Video
    Click    text="Simulation vidéo"

    Wait For Elements State
    ...    ${CHAMP_VIDEO}
    ...    attached


Selectionner Source TXT
    Click    text="Fichier d'empreintes TXT"

    Wait For Elements State
    ...    ${CHAMP_TXT}
    ...    attached


Verifier Demarrage Desactive
    Wait For Elements State
    ...    ${BOUTON_DEMARRER}
    ...    disabled


Verifier Demarrage Autorise
    Wait For Elements State
    ...    ${BOUTON_DEMARRER}
    ...    enabled

Verifier Cadence
    [Arguments]    ${valeur}
    Get Property    ${CHAMP_CADENCE}    value    ==    ${valeur}

Selectionner Cadence
    [Arguments]    ${valeur}

    Evaluate JavaScript    ${SELECTEUR_CADENCE}
    ...    (el) => el.scrollIntoView({block: "center"})

    Click    ${OUVRIR_CADENCE}

    Wait For Elements State    role=option[name="${valeur}"]    visible

    Click    role=option[name="${valeur}"]

    Verifier Cadence    ${valeur}

*** Test Cases ***
I2.1 - Conducteur sans véhicule
    Se Connecter
    ...    %{SUPABASE_EMAIL_C2}
    ...    %SUPABASE_PASSWORD_C2

    Verifier Message    Aucun véhicule n'est associé

    Get Element Count    text=Nouveau trajet    ==    0
    Get Element Count    ${BOUTON_DEMARRER}    ==    0


I2.2 - Vidéo sans fichier
    Connecter Conducteur 1
    Selectionner Source Video

    Verifier Demarrage Desactive


I2.3 - Sélection d'une vidéo
    Connecter Conducteur 1
    Selectionner Source Video

    Upload File By Selector
    ...    ${CHAMP_FICHIER}
    ...    ${VIDEO_TEST}

    Verifier Demarrage Autorise


I2.4 - TXT sans fichier
    Connecter Conducteur 1
    Selectionner Source TXT

    Verifier Demarrage Desactive


I2.5 - Sélection d'un fichier TXT
    Connecter Conducteur 1
    Selectionner Source TXT

    Upload File By Selector
    ...    ${CHAMP_TXT}
    ...    ${TXT_TEST}

    Verifier Message    empreintes_interface.txt

    Verifier Demarrage Autorise


I2.6 - Changement de source
    Connecter Conducteur 1
    Selectionner Source Video

    Upload File By Selector
    ...    ${CHAMP_FICHIER}
    ...    ${VIDEO_TEST}

    Verifier Demarrage Autorise

    Selectionner Source TXT

    Verifier Demarrage Desactive

I2.7 - Cadence par défaut
    Connecter Conducteur 1
    Selectionner Source TXT

    Verifier Cadence    30


I2.8 - Changement de cadence
    Connecter Conducteur 1
    Selectionner Source TXT

    FOR    ${cadence}    IN    15    25    30    50
        Selectionner Cadence    ${cadence}
    END


I2.9 - Extension incorrecte
    Connecter Conducteur 1
    Selectionner Source TXT

    Upload File By Selector
    ...    ${CHAMP_TXT}
    ...    ${VIDEO_TEST}

    Wait For Elements State
    ...    text=/not allowed/i
    ...    visible

    Verifier Demarrage Desactive


I2.10 - Fichier TXT vide
    Connecter Conducteur 1
    Selectionner Source TXT

    Upload File By Selector
    ...    ${CHAMP_TXT}
    ...    ${TXT_VIDE}

    Verifier Message
    ...    Le fichier ne contient aucune empreinte.

    Verifier Demarrage Desactive


I2.11 - Empreintes invalides
    Connecter Conducteur 1
    Selectionner Source TXT

    Upload File By Selector
    ...    ${CHAMP_TXT}
    ...    ${TXT_INVALIDE}

    Verifier Message
    ...    Empreinte SHA-256 invalide à la ligne 1.

    Verifier Demarrage Desactive


I2.12 - Retrait du fichier
    Connecter Conducteur 1
    Selectionner Source TXT

    Upload File By Selector
    ...    ${CHAMP_TXT}
    ...    ${TXT_TEST}

    Verifier Message    empreintes_interface.txt

    Click    ${SUPPRIMER_FICHIER}

    Verifier Demarrage Desactive


I2.13 - Affichage en mode paysage
    Set Viewport Size    844    400

    ${resultat}=    Evaluate JavaScript    ${None}
    ...    () => document.documentElement.scrollWidth <= window.innerWidth

    Should Be True    ${resultat}

    Connecter Conducteur 1
    Selectionner Source TXT

    ${resultat}=    Evaluate JavaScript    ${None}
    ...    () => document.documentElement.scrollWidth <= window.innerWidth

    Should Be True    ${resultat}

    Wait For Elements State
    ...    ${CHAMP_CADENCE}
    ...    visible

    Verifier Demarrage Desactive