*** Settings ***
Documentation    Validation du suivi dynamique des trajets.
Resource         ressources/commun.robot

Library          Process
Library          ressources/verification_cloud.py
Library          ressources/verification_locale.py

Test Setup       Ouvrir Application
Test Teardown    Fermer Application


*** Variables ***
${BOUTON_DEMARRER}    role=button[name="Démarrer le trajet"]
${BOUTON_DECONNEXION}    role=button[name="Se déconnecter"]
${BOUTON_NOUVEAU}     role=button[name="Préparer un nouveau trajet"]

${CHAMP_TXT}         input[type="file"][accept*=".txt"]
${CHAMP_VIDEO}       input[type="file"][accept*=".mp4"]

${TXT_SUIVI}         ${CURDIR}/donnees/empreintes_suivi.txt
${VIDEO_SUIVI}       ${CURDIR}/donnees/video_suivi.mp4
${TXT_COURT}         ${CURDIR}/donnees/empreintes_interface.txt
${VIDEO_INVALIDE}    ${CURDIR}/donnees/video_invalide.mp4

${NOMBRE_TXT}        600


*** Keywords ***
Connecter Conducteur 1
    Se Connecter
    ...    %{SUPABASE_EMAIL_C1}
    ...    %SUPABASE_PASSWORD_C1

    Verifier Message    Véhicule sélectionné.


Lancer Depuis TXT
    [Arguments]    ${chemin}

    Click    text="Fichier d'empreintes TXT"

    Wait For Elements State    ${CHAMP_TXT}    attached

    Upload File By Selector    ${CHAMP_TXT}    ${chemin}

    Wait For Elements State    ${BOUTON_DEMARRER}    enabled

    Click    ${BOUTON_DEMARRER}


Lancer Depuis Video
    [Arguments]    ${chemin}

    Click    text="Simulation vidéo"

    Wait For Elements State    ${CHAMP_VIDEO}    attached

    Upload File By Selector    ${CHAMP_VIDEO}    ${chemin}

    Wait For Elements State    ${BOUTON_DEMARRER}    enabled

    Click    ${BOUTON_DEMARRER}


Lire Metrique
    [Arguments]    ${libelle}

    ${valeur}=    Get Text
    ...    css=[data-testid="stMetric"]:has-text("${libelle}") >> css=[data-testid="stMetricValue"]

    RETURN    ${valeur}


Verifier Metrique
    [Arguments]    ${libelle}    ${attendu}

    ${valeur}=    Lire Metrique    ${libelle}

    Should Be Equal As Integers    ${valeur}    ${attendu}


Compter Images Video
    [Arguments]    ${chemin}

    ${resultat}=    Run Process
    ...    ffprobe
    ...    -v    error
    ...    -select_streams    v:0
    ...    -count_frames
    ...    -show_entries    stream\=nb_read_frames
    ...    -of    default\=nokey\=1:noprint_wrappers\=1
    ...    ${chemin}

    Should Be Equal As Integers    ${resultat.rc}    0

    ${nombre}=    Convert To Integer    ${resultat.stdout}

    Should Be True    ${nombre} > 0

    RETURN    ${nombre}


Lire Indicateurs
    ${etat}=    Evaluate JavaScript    ${None}
    ...    () => {
    ...      const lire = (nom) => {
    ...        const bloc = Array.from(document.querySelectorAll('[data-testid="stMetric"]')).find(el => el.querySelector('[data-testid="stMetricLabel"]')?.textContent.trim() === nom);
    ...        return bloc?.querySelector('[data-testid="stMetricValue"]')?.textContent.trim();
    ...      };
    ...      return {
    ...        traitees: Number(lire('Empreintes traitées')),
    ...        confirmees: Number(lire('Empreintes confirmées')),
    ...        non_confirmees: Number(lire('Empreintes non confirmées')),
    ...        temps: lire('Temps écoulé')
    ...      };
    ...    }

    RETURN    ${etat}


Verifier Coherence Indicateurs
    [Arguments]    ${etat}

    Should Be True
    ...    0 <= $etat["confirmees"] <= $etat["traitees"]

    Should Be True
    ...    $etat["non_confirmees"] == $etat["traitees"] - $etat["confirmees"]

    Should Match Regexp
    ...    ${etat}[temps]
    ...    ^[0-9]{2}:[0-9]{2}:[0-9]{2}$


Verifier Progression
    [Arguments]    ${precedent}

    ${suivant}=    Lire Indicateurs

    Verifier Coherence Indicateurs    ${suivant}

    Should Be True
    ...    $suivant["traitees"] > $precedent["traitees"]

    Should Be True
    ...    $suivant["confirmees"] >= $precedent["confirmees"]

    Should Be True
    ...    $suivant["confirmees"] > 0

    Should Be True
    ...    $suivant["temps"] > $precedent["temps"]

    Log To Console    Premier relevé : ${precedent}
    Log To Console    Second relevé : ${suivant}


Verifier Suivi Dynamique

    Wait For Elements State
    ...    text="Trajet en cours"
    ...    visible
    ...    timeout=15s

    Verifier Message    Acquisition en cours

    Wait For Elements State
    ...    text=/Progression : [0-9]+ %/
    ...    visible

    ${precedent}=    Lire Indicateurs

    Verifier Coherence Indicateurs    ${precedent}

    Wait Until Keyword Succeeds
    ...    8s
    ...    500ms
    ...    Verifier Progression
    ...    ${precedent}


Verifier Protection Trajet

    Get Element Count    ${BOUTON_DEMARRER}    ==    0

    Click    text=Mon compte

    Wait For Elements State
    ...    ${BOUTON_DECONNEXION}
    ...    disabled


Verifier Affichage Mobile

    ${resultat}=    Evaluate JavaScript    ${None}
    ...    () => document.documentElement.scrollWidth <= window.innerWidth

    Should Be True    ${resultat}


Verifier Bilan Final
    [Arguments]    ${nombre}

    Wait For Elements State
    ...    text="Trajet terminé et synchronisé."
    ...    visible
    ...    timeout=180s

    Verifier Message    Bilan du trajet

    Verifier Metrique    Empreintes traitées    ${nombre}

    Verifier Metrique    Empreintes confirmées    ${nombre}

    Verifier Metrique    Empreintes en attente    0


*** Test Cases ***
I4.5.1 - Suivi dynamique depuis un TXT

    Connecter Conducteur 1

    ${ids_avant}=    Recuperer Ids Trajets

    Lancer Depuis TXT    ${TXT_SUIVI}

    Verifier Suivi Dynamique

    Verifier Protection Trajet

    Verifier Affichage Mobile

    Verifier Bilan Final    ${NOMBRE_TXT}

    ${trajet}=    Verifier Trajet Txt
    ...    ${ids_avant}
    ...    ${TXT_SUIVI}

    Verifier Trajet Local    ${trajet}


I4.5.2 - Suivi dynamique depuis une video

    ${nombre}=    Compter Images Video    ${VIDEO_SUIVI}

    Log To Console    Images attendues : ${nombre}

    Connecter Conducteur 1

    ${ids_avant}=    Recuperer Ids Trajets

    Lancer Depuis Video    ${VIDEO_SUIVI}

    Verifier Suivi Dynamique

    Verifier Protection Trajet

    Verifier Affichage Mobile

    Verifier Bilan Final    ${nombre}

    ${trajet}=    Verifier Trajet Video
    ...    ${ids_avant}
    ...    ${VIDEO_SUIVI}

    Verifier Trajet Local    ${trajet}


I4.5.3 - Preparation d'un nouveau trajet

    Connecter Conducteur 1

    ${ids_avant}=    Recuperer Ids Trajets

    Lancer Depuis TXT    ${TXT_COURT}

    Verifier Bilan Final    10

    ${trajet}=    Verifier Trajet Txt
    ...    ${ids_avant}
    ...    ${TXT_COURT}

    Verifier Trajet Local    ${trajet}

    Click    ${BOUTON_NOUVEAU}

    Verifier Message    Nouveau trajet

    Get Element Count    text="Bilan du trajet"    ==    0

    Get Element Count    text="Trajet en cours"    ==    0

    Wait For Elements State
    ...    ${BOUTON_DEMARRER}
    ...    visible


I4.5.4 - Gestion d'une video invalide

    Connecter Conducteur 1

    ${ids_avant}=    Recuperer Ids Trajets
    ${bases_avant}=    Recuperer Bases Locales

    Lancer Depuis Video    ${VIDEO_INVALIDE}

    Wait For Elements State
    ...    text="Impossible de terminer le trajet : Impossible d'ouvrir la vidéo."
    ...    visible
    ...    timeout=30s

    Get Element Count    text="Bilan du trajet"    ==    0

    Verifier Absence Nouveau Trajet    ${ids_avant}

    Verifier Absence Nouvelle Base    ${bases_avant}

    Click    ${BOUTON_NOUVEAU}

    Verifier Message    Nouveau trajet

    Wait For Elements State    ${BOUTON_DEMARRER}    visible