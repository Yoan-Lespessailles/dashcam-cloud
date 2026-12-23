-- A.4-A.5 : modification des politiques INSERT existantes.
BEGIN;

ALTER POLICY ajouter_son_trajet
ON public.trajet
WITH CHECK (
    conducteur_id = (SELECT auth.uid())
    AND EXISTS (
        SELECT 1
        FROM public.conducteur_vehicule cv
        WHERE cv.vehicule_id = trajet.vehicule_id
          AND cv.conducteur_id = (SELECT auth.uid())
    )
    AND statut = 'en_cours'
    AND date_fin IS NULL
    AND nombre_images IS NULL
    AND date_expiration IS NULL
);

ALTER POLICY ajouter_son_empreinte
ON public.empreinte
WITH CHECK (
    EXISTS (
        SELECT 1
        FROM public.trajet t
        WHERE t.id = empreinte.trajet_id
          AND t.conducteur_id = (SELECT auth.uid())
          AND t.statut IN ('en_cours', 'synchronisation')
    )
);

COMMIT;
