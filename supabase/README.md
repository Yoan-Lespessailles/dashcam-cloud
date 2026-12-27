# Smart Dashcam — Installation Supabase

## 1. Choisir le mode d'installation

- **Nouvelle instance Supabase** : exécuter `schema.sql` une fois. Ce fichier est issu de l'export de la base finale du 27 décembre 2026 (PostgreSQL 17.11). Il crée les six tables applicatives, contraintes, index, six fonctions métier, trois triggers et treize politiques RLS, sans données.
- **Instance déjà utilisée pour le projet** : ne pas exécuter `schema.sql` ni rejouer les migrations. Les migrations 001 à 008 retracent les évolutions successives. Elles ne constituent pas une seconde procédure d'installation depuis une base vide.

Le schéma `auth`, les rôles Supabase et le schéma `public` doivent préexister. La fonction technique `rls_auto_enable` exportée n'est pas réinstallée : l'activation RLS est explicite sur chacune des six tables. Les privilèges globaux par défaut de l'ancienne instance ne sont pas importés. Les autorisations sont rétablies explicitement pour les objets du projet ; les fonctions internes ne sont pas directement accessibles aux clients. Les définitions métier sont conservées telles quelles, y compris la tolérance de cinq secondes de la migration 008. La purge horaire n'est pas activée par `schema.sql`.

## 2. Initialiser un nouveau projet Supabase

1. Créer un projet de développement distinct et sauvegarder le mot de passe de la base dans un endroit privé.
2. Activer la Data API pour le schéma `public`. Ne pas accorder automatiquement des droits d'accès aux nouveaux objets (si cette option est proposée). Activer RLS par défaut si possible.
3. Dans SQL Editor, ouvrir une nouvelle requête en tant que `postgres`, copier **l'intégralité** de `schema.sql` et exécuter. Le script est transactionnel ; en cas d'erreur, ne pas poursuivre l'installation avant de l'avoir résolue.
4. Effectuer les contrôles ci-dessous. Ne pas exécuter `001` à `008` après l'installation du schéma final.

```sql
SELECT c.relname AS table, c.relrowsecurity AS rls_active
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relname IN
    ('assureur','conducteur','conducteur_vehicule','empreinte','trajet','vehicule')
ORDER BY c.relname;

SELECT tablename, count(*) AS politiques
FROM pg_policies WHERE schemaname = 'public'
AND tablename IN ('assureur','conducteur','conducteur_vehicule','empreinte','trajet','vehicule')
GROUP BY tablename ORDER BY tablename;

SELECT has_function_privilege('authenticated', 'public.terminer_acquisition(uuid,timestamptz,integer)', 'EXECUTE') AS rpc_conducteur,
       has_function_privilege('anon', 'public.terminer_acquisition(uuid,timestamptz,integer)', 'EXECUTE') AS rpc_anonyme,
       has_function_privilege('authenticated', 'public.purger_trajets_expires()', 'EXECUTE') AS purge_client,
       has_table_privilege('authenticated','public.trajet','UPDATE') AS modification_directe,
       has_table_privilege('authenticated','public.trajet','TRUNCATE') AS vidage_direct;
```

Attendu : six tables avec RLS active, treize politiques au total, puis `true, false, false, false, false` dans la dernière requête. Toute différence doit être examinée avant de connecter l'application.

## 3. Créer les comptes et les données de démonstration

Dans **Authentication → Users**, créer trois utilisateurs confirmés (avec des mots de passe de test distincts choisis localement) :

| Compte | Adresse | Profil |
|---|---|---|
| C1 | conducteur1@exemple.com | Conducteur1 Test1, un véhicule |
| C2 | conducteur2@exemple.com | Conducteur2 Test2, aucun véhicule |
| A | assureur@exemple.com | Assureur |

Les adresses, prénoms et caractéristiques du véhicule correspondent aux données de démonstration utilisées dans les tests existants. Ne pas créer un profil conducteur pour le compte assureur. Les UUID sont générés par Auth et seront différents de ceux de l'instance d'origine.

Sur cette nouvelle instance seulement, exécuter dans SQL Editor l'initialisation suivante (une fois, après la création des trois utilisateurs) :

```sql
BEGIN;
DO $$
DECLARE
    c1 uuid;
    c2 uuid;
    a uuid;
    v uuid;
BEGIN
    SELECT id INTO STRICT c1 FROM auth.users WHERE email = 'conducteur1@exemple.com';
    SELECT id INTO STRICT c2 FROM auth.users WHERE email = 'conducteur2@exemple.com';
    SELECT id INTO STRICT a FROM auth.users WHERE email = 'assureur@exemple.com';
    IF EXISTS (SELECT 1 FROM public.conducteur)
       OR EXISTS (SELECT 1 FROM public.assureur)
       OR EXISTS (SELECT 1 FROM public.vehicule) THEN
        RAISE EXCEPTION 'Données déjà présentes : initialisation annulée';
    END IF;
    INSERT INTO public.conducteur(id, nom, prenom)
    VALUES (c1, 'Test1', 'Conducteur1'), (c2, 'Test2', 'Conducteur2');
    INSERT INTO public.assureur(id) VALUES (a);
    INSERT INTO public.vehicule(immatriculation, marque, modele)
    VALUES ('CT 564 YY', 'Volkswagen', 'Golf') RETURNING id INTO v;
    INSERT INTO public.conducteur_vehicule(conducteur_id, vehicule_id, role_assurance)
    VALUES (c1, v, 'principal');
END;
$$;
COMMIT;
```

Récupérer les identifiants pour le fichier `.env` local :

```sql
SELECT email, id FROM auth.users WHERE email IN
('conducteur1@exemple.com','conducteur2@exemple.com','assureur@exemple.com')
ORDER BY email;
```

À la racine du dépôt, copier `.env.example` vers `.env` si ce dernier n'existe pas, puis renseigner l'URL, la clé publique (anon/publishable) du nouveau projet et les paramètres des trois comptes. Ne pas remplacer un `.env` existant sans sauvegarde. Ne jamais versionner le vrai `.env`, les mots de passe ou les clés privilégiées. Les trajets historiques ne sont pas importés ; les tests anciens dépendant d'un UUID ou d'une vidéo expérimentale exigent leur propre préparation.

## 4. Tester l'installation

Sur une instance de développement, sans trafic simultané, exécuter séparément chacun des scripts SQL complets du dossier `tests/` dans SQL Editor en tant que `postgres` :

- `test_cycle_vie_nominal.sql`
- `test_comportements_interdits.sql`
- `test_securite.sql`
- `test_purge.sql`
- `test_tolerance_horodatage.sql`

Examiner les préconditions de chaque script. Les quatre premiers sont transactionnels et se terminent par `ROLLBACK`. Vérifier de même le dernier script avant exécution. Le test de purge s'annule si des trajets existants sont déjà éligibles. Une absence d'erreur à l'issue de l'exécution intégrale permet de valider les assertions du script.

Puis lancer les deux applications et la campagne A7 suivant le README principal. Les tests de concurrence, de performances et les tests physiques nécessitent des préconditions supplémentaires ; ils ne sont pas tous inclus dans A7.

## 5. Activer la purge automatique (optionnel)

La fonction `public.purger_trajets_expires()` est présente dans le schéma final, mais la tâche planifiée n'est pas incluse. Après validation du test de purge, contrôler les lignes concernées :

```sql
SELECT id, statut, date_creation, date_fin, date_expiration
FROM public.trajet
WHERE (statut IN ('synchronisation','termine','expire') AND date_expiration <= now())
   OR (statut = 'en_cours' AND date_creation + INTERVAL '30 days' <= now());
```

Si la politique de rétention est souhaitée, exécuter **uniquement** `migrations/007_planification_cron.sql` en tant que `postgres` sur la nouvelle instance. Le script active `pg_cron` et planifie la suppression réelle des trajets expirés chaque heure ; leurs empreintes sont supprimées en cascade. Ne pas lancer cette opération sur une instance existante sans examen des données et de la configuration cron.

## 6. Portée

Les fichiers d'installation ne contiennent ni données historiques, ni identifiants secrets, ni comptes Auth exportés. Le script de schéma a été contrôlé statiquement contre l'export. La reproductibilité a ensuite été validée le 27 décembre 2026 sur une nouvelle instance Supabase de développement (R1 : 5/5). Les cinq scripts SQL ont été exécutés sans erreur et la campagne A7 a validé 28 suites sur 28 et 190 scénarios sur 190 en 672,318 secondes. L'activation de la purge planifiée reste une opération séparée.
