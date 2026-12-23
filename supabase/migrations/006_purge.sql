-- B.5 : fonction administrative de purge.
BEGIN;

CREATE OR REPLACE FUNCTION public.purger_trajets_expires()
RETURNS BIGINT
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_nombre_supprimes BIGINT;
BEGIN
    DELETE FROM public.trajet
    WHERE (
        statut IN ('synchronisation', 'termine', 'expire')
        AND date_expiration <= now()
    )
    OR (
        statut = 'en_cours'
        AND date_creation + INTERVAL '30 days' <= now()
    );

    GET DIAGNOSTICS v_nombre_supprimes = ROW_COUNT;
    RETURN v_nombre_supprimes;
END;
$$;

REVOKE ALL ON FUNCTION public.purger_trajets_expires()
FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.purger_trajets_expires() TO postgres;

COMMIT;

-- Prévisualisation non destructive, à exécuter avant l'activation du Cron.
SELECT id, statut, date_creation, date_debut, date_fin, date_expiration
FROM public.trajet
WHERE (
    statut IN ('synchronisation', 'termine', 'expire')
    AND date_expiration <= now()
)
OR (
    statut = 'en_cours'
    AND date_creation + INTERVAL '30 days' <= now()
);
