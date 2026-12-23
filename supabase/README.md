# Scripts SQL — Cycle de vie des trajets

Ces scripts reprennent les requêtes de la phase A à C, regroupées par
responsabilité. Leur mise en forme a été harmonisée sans changement voulu
des règles métier testées.

## Installation sur une base de développement

Pré-requis : schéma initial déjà créé (tables au singulier : trajet,
empreinte, conducteur, vehicule, conducteur_vehicule, assureur), relations,
contraintes d'origine, comptes de test et politiques RLS initiales
(ajouter_son_trajet et ajouter_son_empreinte notamment).

1. Exécuter les migrations 001 à 006 dans cet ordre, une seule fois.
2. Exécuter les quatre tests SQL séparément dans le SQL Editor en tant que
   postgres. Chaque test complet se termine par ROLLBACK.
3. Examiner les trajets éligibles à la purge (SELECT de la migration 006).
4. Activer la migration 007 seulement après validation et examen des données.
   La tâche planifiée supprime réellement les trajets expirés chaque heure.

Ne pas rejouer 001 à 007 sur l'instance déjà migrée : les conserver dans Git.
Il ne s'agit pas d'une installation complète depuis une base vide ni d'un
projet Supabase CLI initialisé : les tests sont des scripts SQL autonomes,
pas des suites pgTAP.

## Comptes de test

Les tests C.1 à C.3 supposent les comptes conducteur1@exemple.com,
conducteur2@exemple.com et assureur@exemple.com (selon le test), ainsi
qu'une association véhicule pour C1 et l'inscription de l'assureur dans
public.assureur. Adapter seulement les adresses de test si nécessaire.

Success. No rows returned sans erreur signifie que les assertions ont réussi,
à condition d'avoir exécuté le script complet. Lancer les tests sur une base
de développement, sans trafic applicatif simultané ; le test de purge
s'annule si des trajets réels sont déjà éligibles.

## Périmètre

Le test de concurrence Python reste dans tests/test_concurrence_trajet.py
à la racine du dépôt. Les identifiants de connexion ne doivent pas être
versionnés. Les limites identifiées dans le chapitre 14 du compte rendu
restent applicables. Aucune modification supplémentaire n'est apportée
à la règle de rétention ou aux RPC dans cette archive.
