-- B.6 : activation finale de la purge automatique.
-- ATTENTION : à exécuter en tant que postgres, uniquement après
-- validation de la purge et examen de la prévisualisation (006).
-- Cette tâche supprime réellement les trajets expirés à chaque heure.
BEGIN;

CREATE EXTENSION IF NOT EXISTS pg_cron;

SELECT cron.schedule(
    'purge-trajets-expires',
    '0 * * * *',
    $$ SELECT public.purger_trajets_expires(); $$
);

COMMIT;

SELECT jobid, jobname, schedule, command, username, active
FROM cron.job
WHERE jobname = 'purge-trajets-expires';

-- Historique d'exécution (indépendant des identifiants locaux de tâches).
SELECT j.jobname, r.status, r.start_time, r.end_time, r.return_message
FROM cron.job_run_details r
JOIN cron.job j ON j.jobid = r.jobid
WHERE j.jobname = 'purge-trajets-expires'
ORDER BY r.start_time DESC;
