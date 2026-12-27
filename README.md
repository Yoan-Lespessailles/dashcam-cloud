# Smart Dashcam

Projet Cloud — Master 1 MIAGE, Université de Haute-Alsace.

Smart Dashcam est une preuve de concept (POC) permettant de vérifier, après un incident, l'intégrité de la séquence d'images d'une vidéo embarquée. L'application conducteur calcule ou reçoit les empreintes SHA-256, les conserve temporairement dans SQLite et les transmet à Supabase. L'application assureur compare une vidéo fournie ultérieurement aux empreintes du trajet enregistré.

La vidéo brute n'est pas stockée dans Supabase. Elle est conservée localement lorsqu'elle est enregistrée avec la caméra du poste.

## 1. Fonctionnalités

### Application conducteur — Encoder / Transmitter

- Authentification et sélection d'un véhicule associé au compte.
- Trois sources : simulation à partir d'une vidéo, import d'un fichier d'empreintes TXT, acquisition avec une caméra locale.
- Calcul SHA-256 sur les images décodées (sauf import TXT, qui fournit directement les empreintes).
- Stockage temporaire SQLite, transmission par lots et vérification des empreintes reçues dans Supabase.
- Suivi de l'acquisition, compteurs, arrêt volontaire, reprise de synchronisation et historique des trajets.
- Enregistrement local de la caméra en MKV/FFV1 sans perte, relecture et contrôle des empreintes avant validation de la vidéo.
- Interface Streamlit adaptée à un écran mobile simulé.

### Application assureur — Decoder

- Authentification et vérification du profil assureur.
- Recherche de trajets par UUID, conducteur, immatriculation et statut.
- Consultation des informations du trajet et dépôt d'une vidéo à vérifier.
- Comparaison des empreintes SHA-256 et verdict de conformité.
- Diagnostic : images modifiées, manquantes ou supplémentaires ; alignement des séquences pour localiser les anomalies liées à un décalage.

## 2. Architecture

```mermaid
flowchart LR
    A[Vidéo ou caméra] --> B[Acquisition et SHA-256]
    T[Fichier TXT] --> C[SQLite local]
    B --> C
    C --> D[Transmission par lots]
    D --> E[(Supabase PostgreSQL)]
    E --> F[Décodeur assureur]
    V[Vidéo à vérifier] --> F
    F --> G[Verdict et diagnostic]
    B -. Caméra uniquement .-> H[Vidéo MKV locale]
```

L'encodeur sépare l'acquisition/hachage, l'écriture locale et la transmission réseau en trois threads. Une empreinte n'est retirée de la file locale qu'après confirmation de son enregistrement et contrôle des données distantes. La base cloud conserve les références ordonnées par numéro d'image ; les droits d'accès sont contrôlés par Supabase Auth et les politiques RLS (Row Level Security).

Configuration utilisée : cadence de simulation vidéo basée sur les FPS de la source, cadence TXT sélectionnable (30 empreintes/s par défaut), intervalle d'envoi 0,5 s, taille maximale d'un lot 250 empreintes. La cadence réelle dépend de la source et du matériel. La cadence TXT représente des empreintes/s, et non une mesure de décodage vidéo.

## 3. Organisation du projet

```text
.
├── app_conducteur.py          # Interface conducteur
├── app_assureur.py            # Interface assureur
├── dashcam/                   # Modules métier Python
│   ├── acquisition.py
│   ├── acquisition_camera.py
│   ├── hachage.py
│   ├── lecture_empreintes.py
│   ├── encodeur.py
│   ├── transmission.py
│   ├── stockage_local.py
│   ├── stockage_cloud.py
│   ├── decodeur.py
│   ├── profil_assureur.py
│   ├── consultation_assureur.py
│   ├── selection_video.py
│   ├── verification_assureur.py
│   ├── diagnostic_assureur.py
│   ├── interface_verification.py
│   ├── alignement.py
│   ├── gestionnaire_trajet.py
│   ├── suivi_trajet.py
│   ├── reprise.py
│   ├── historique.py
│   ├── authentification.py
│   └── configuration.py
├── supabase/                  # Scripts SQL et documentation
│   ├── schema.sql             # Installation sur Supabase neuf
│   ├── README.md              # Procédure SQL et comptes de test
│   ├── migrations/
│   └── tests/
├── tests/
│   ├── test_*.py              # Tests Python
│   ├── interface/             # Robot Framework conducteur
│   ├── interface_assureur/    # Robot Framework assureur
│   ├── interface_bout_en_bout/
│   ├── lancer_non_regression.py
│   └── resultats/             # Bilans expérimentaux
├── requirements.txt           # Dépendances et versions
├── .env.example               # Modèle sans secrets
├── stockage_local/            # Généré à l'exécution, ignoré par Git
└── .env                       # Configuration privée, non versionnée
```

Arborescence simplifiée : elle ne recense pas tous les modules, ressources ou fichiers de test.

## 4. Prérequis et installation

Environnement de validation : Linux Mint, Python 3.12, Git, une connexion Internet vers Supabase. Un navigateur est nécessaire pour les deux interfaces. La webcam n'est nécessaire que pour les tests physiques.

Depuis la racine du dépôt cloné :

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

Les versions sont épinglées dans `requirements.txt`. Les dépendances comprennent notamment Streamlit, Supabase, OpenCV, python-dotenv, psycopg, psutil et Robot Framework Browser. SQLite, hashlib et les outils de concurrence utilisés sont intégrés à Python.

Installer Chromium pour les tests automatisés. Le fichier `requirements.txt` contient déjà `robotframework-browser-batteries` : aucun Node.js externe n'est requis avec cette méthode.

```bash
rfbrowser install chromium
```

Les jeux de données (TXT, MP4 et MKV) des tests d'interface sont versionnés dans les trois dossiers `tests/interface/donnees/`, `tests/interface_assureur/donnees/` et `tests/interface_bout_en_bout/donnees/`. Les grandes vidéos expérimentales de `tests/videos_test/` ou `videos_test/` restent ignorées et doivent être fournies séparément pour les anciens benchmarks qui en dépendent.

## 5. Configuration Supabase

Le projet repose sur Supabase : PostgreSQL, Auth, API de données et politiques RLS (Row Level Security).

Pour installer une **nouvelle instance de développement**, suivre [la procédure Supabase](supabase/README.md), qui décrit :

1. La création du projet et l'installation de `supabase/schema.sql` dans SQL Editor, en tant que `postgres`.
2. La création des trois comptes Auth et l'initialisation des profils et du véhicule de démonstration.
3. Les contrôles RLS, les tests SQL et, éventuellement, l'activation de la purge planifiée.

Le schéma final contient les définitions applicatives issues de la base utilisée, avec les autorisations explicites de chaque rôle. Les migrations 001 à 008 sont conservées à titre historique : **ne pas les rejouer sur le schéma final**. La migration 007 sert uniquement à activer la tâche de purge si souhaité. Ne jamais exécuter `schema.sql` sur une instance déjà utilisée pour le projet.

Créer `.env` à partir du modèle si le fichier n'existe pas déjà :

```bash
cp -n .env.example .env
```

Compléter les valeurs avec l'URL Supabase, la clé publique du projet et les identifiants des trois comptes :

| Compte | Profil | Situation attendue |
|---|---|---|
| C1 | Conducteur1 Test1 | Volkswagen Golf — CT 564 YY |
| C2 | Conducteur2 Test2 | Aucun véhicule associé |
| A | Assureur | Profil assureur présent, lecture autorisée |

Les UUID sont spécifiques à chaque instance et doivent être récupérés après création des comptes. Certains tests historiques nécessitent des trajets ou des ressources propres à l'instance d'origine ; la campagne A7 est distincte de ces tests.

Utiliser la clé publique (anon/publishable) pour `SUPABASE_KEY`, jamais une clé secrète ou `service_role`. `SUPABASE_DB_URL` et `SUPABASE_SECRET_KEY`, facultatives pour des opérations administratives spécifiques, doivent rester privées. Les variables doivent être écrites sous la forme `NOM=valeur`, sans espace autour du signe égal. `python-dotenv` charge les valeurs du fichier pour le code applicatif. Pour les tests Robot qui lisent les variables d'environnement, les commandes ci-dessous utilisent `python -m dotenv run --`.

Ne jamais versionner `.env`, les mots de passe, les chaînes de connexion privées ou les fichiers SQLite et vidéos enregistrées localement.

La reproductibilité a été validée le 27 décembre 2026 sur une nouvelle instance Supabase (R1 : 5/5). Les cinq scripts SQL et la campagne A7 ont été exécutés avec succès sur cette instance.

## 6. Lancement des applications

Ouvrir deux terminaux à la racine du projet, en activant `.venv` dans chacun.

**Terminal 1 — Conducteur :**

```bash
source .venv/bin/activate
streamlit run app_conducteur.py --server.headless true --server.port 8501
```

Accès : <http://localhost:8501>.

**Terminal 2 — Assureur :**

```bash
source .venv/bin/activate
streamlit run app_assureur.py --server.headless true --server.port 8502
```

Accès : <http://localhost:8502>.

Le conducteur est présenté dans une largeur mobile. Pour simuler un smartphone, activer le mode responsive des outils développeur du navigateur (par exemple 400 × 844 px). L'assureur est conçu pour la consultation sur un écran plus large.

## 7. Utilisation

### Conducteur

1. Se connecter avec le compte C1, puis sélectionner un véhicule.
2. Choisir la source d'acquisition :
   - **Simulation vidéo** : sélectionner un fichier vidéo compatible ; les empreintes sont calculées sur les images décodées.
   - **Fichier d'empreintes TXT** : sélectionner un fichier UTF-8 contenant une empreinte hexadécimale SHA-256 de 64 caractères par ligne, puis choisir la cadence simulée.
   - **Caméra locale** : démarrer la capture depuis la webcam du poste hébergeant Streamlit (aucun fichier à sélectionner).
3. Démarrer le trajet, observer les compteurs et, si nécessaire, arrêter l'acquisition volontairement.
4. Attendre la fin de la synchronisation et conserver l'UUID du trajet. En cas d'interruption, les empreintes non confirmées restent en SQLite afin de permettre leur reprise.
5. Pour une capture caméra terminée et vérifiée, télécharger la vidéo MKV locale depuis le bilan. L'original filmé doit être conservé pour une vérification ultérieure.

Le mode caméra de l'interface est limité à 60 secondes pour la démonstration. La vidéo est enregistrée en FFV1 dans le stockage local ; l'application contrôle qu'elle restitue les mêmes images avant de la déclarer vérifiée.

### Assureur

1. Se connecter avec le compte assureur.
2. Rechercher un trajet, par exemple via son UUID, et ouvrir sa fiche.
3. Sélectionner la vidéo correspondant au trajet et lancer la vérification d'intégrité.
4. Consulter le verdict et le diagnostic des anomalies. Une vidéo conforme présente la même séquence d'empreintes que la référence cloud.

Pour vérifier le fonctionnement, comparer d'abord la vidéo d'origine, puis une copie comportant une modification ou suppression d'image. Un réencodage avec perte peut lui-même modifier les images décodées et produire des divergences ; conserver la référence originale.

## 8. Exécution des tests

Les tests impliquant Supabase créent ou manipulent des données de test. Utiliser une instance de développement dédiée, sans trafic applicatif simultané ; ne jamais lancer la campagne contre une base de production.

### Tests Python ciblés

```bash
python -m tests.test_lecture_empreintes
python -m tests.test_suivi_trajet
python -m tests.test_alignement
```

### Tests Robot Framework ciblés

Avec les deux serveurs actifs et les comptes de test configurés :

```bash
python -m dotenv run -- python -m robot --pythonpath . \
  --outputdir tests/resultats/interface/authentification_local \
  tests/interface/test_authentification.robot

python -m dotenv run -- python -m robot --pythonpath . \
  --outputdir tests/resultats/interface_assureur/selection_video_local \
  tests/interface_assureur/test_selection_video.robot
```

### Campagne de non-régression A7

Le scénario I6 nécessite que le mode de simulation réseau soit activé **au démarrage du serveur conducteur**. Arrêter le serveur conducteur habituel, puis le relancer dans son terminal avec :

```bash
DASHCAM_MODE_TEST_RESEAU=1 streamlit run app_conducteur.py \
  --server.headless true --server.port 8501
```

Conserver le serveur assureur sur le port 8502. Dans un troisième terminal :

```bash
source .venv/bin/activate
python -m tests.lancer_non_regression --liste
python -m dotenv run -- python -m tests.lancer_non_regression --essai 5
```

Choisir un numéro d'essai non utilisé. Ne pas manipuler les applications pendant la campagne. Les résultats sont écrits dans `tests/resultats/interface_non_regression/essai_5/` pour cet exemple : `bilan.txt`, `bilan.csv` et `details/` (rapports et journaux locaux).

Une fois les tests terminés, arrêter le serveur conducteur et le redémarrer sans `DASHCAM_MODE_TEST_RESEAU=1` pour désactiver la simulation.

### Tests physiques C1 à C5 (Linux)

Vérifier que la webcam est disponible :

```bash
ls -l /dev/video*
python -m tests.test_acquisition_camera
```

Si le test réussit, vérifier l'enregistrement sans perte et l'intégration cloud :

```bash
python -m tests.test_enregistrement_camera --camera 0 --duree 10
python -m dotenv run -- python -m tests.test_integration_camera --camera 0 --duree 10
```

Puis, avec les serveurs actifs et la webcam libre :

```bash
python -m dotenv run -- python -m robot --pythonpath . \
  --outputdir tests/resultats/interface/camera/essai_local \
  tests/interface/test_camera.robot

python -m dotenv run -- python -m robot --pythonpath . \
  --outputdir tests/resultats/interface_bout_en_bout/camera/essai_local \
  tests/interface_bout_en_bout/test_camera_bout_en_bout.robot
```

Le test C5 vérifie la chaîne de bout en bout avec une vidéo de caméra originale, une variante modifiée et une variante avec suppression d'image. Les tests physiques sont distincts de la campagne générique A7.

## 9. Résultats de validation

Dernière campagne A7 : 27 décembre 2026, essai 4, sur une nouvelle instance Supabase.

| Indicateur | Résultat |
|---|---:|
| Modules Python | 13/13 |
| Scénarios Python comptabilisés | 110/110 |
| Suites Robot Framework | 15/15 |
| Cas Robot Framework | 80/80 |
| Total suites | 28/28 |
| Total scénarios comptabilisés | 190/190 |
| Durée | 672,318 s (11 min 12,318 s) |

Les scripts Python à assertions comptabilisent les scénarios par bloc lorsque celui-ci réussit. La campagne couvre les fonctionnalités génériques, mais exclut les tests matériels C1 à C5 et les benchmarks.

Les bilans des quatre campagnes sont conservés dans `tests/resultats/interface_non_regression/`. Les journaux détaillés Robot Framework (HTML, XML, captures d'échec, journaux Playwright) restent locaux. L'essai 3 a été exécuté sur la branche `feature/acquisition-camera` avec les corrections I6 et A3 présentes dans l'arbre de travail, avant leur commit. L'essai 4 confirme la reproductibilité de ces résultats sur une nouvelle instance Supabase, avec 190 scénarios validés sur 190.

## 10. Sécurité, limites et périmètre du POC

- Le contrôle d'intégrité porte sur les images décodées et leur ordre ; il ne garantit pas la véracité de la scène, l'authenticité de la captation, ni l'intégrité du son et de toutes les métadonnées du conteneur vidéo.
- Un fichier TXT importé fournit des empreintes déjà calculées. Il permet de tester l'ingestion et la transmission, sans prouver qu'elles correspondent à une capture réelle.
- Les empreintes SHA-256 sont sensibles aux changements de pixels, y compris ceux introduits par une compression avec perte. Les répétitions d'images peuvent aussi rendre certains alignements ambigus.
- Le stockage local et la reprise réduisent le risque de perte lors d'une coupure réseau ; ils ne garantissent pas la récupération de données non écrites avant un arrêt brutal, ni après la destruction du support local.
- Les accès sont contrôlés par authentification et RLS. La présence d'un hash ne remplace ni une signature de confiance ni un dispositif d'acquisition sécurisé contre un conducteur malveillant.
- La caméra utilisée est celle du serveur Linux qui exécute Streamlit, via V4L2. Il ne s'agit pas d'une application native mobile ni d'une capture de la webcam du navigateur distant. La capture courte ne démontre pas l'autonomie ou la tenue en charge d'une dashcam réelle sur un trajet prolongé.
- La simulation de coupure cloud reproduit des échecs d'appels locaux ; elle ne couvre pas toutes les pannes physiques et réseau possibles.
- Les tests validés établissent le comportement attendu dans le périmètre testé, pas l'absence générale de défauts.

Les choix d'architecture, les mesures détaillées, les scénarios de tests, leurs résultats intermédiaires et les limites sont décrits dans le compte rendu du projet.
