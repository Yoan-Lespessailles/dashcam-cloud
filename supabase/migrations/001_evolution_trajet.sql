-- A.1-A.2 : évolution du schéma existant (à appliquer une seule fois).
BEGIN;

ALTER TABLE public.trajet
    ADD COLUMN date_fin TIMESTAMPTZ,
    ADD COLUMN statut TEXT,
    ADD COLUMN nombre_images INTEGER,
    ADD COLUMN date_expiration TIMESTAMPTZ;

ALTER TABLE public.trajet
    ADD CONSTRAINT trajet_statut_check
        CHECK (statut IN ('en_cours', 'synchronisation', 'termine', 'expire')),
    ADD CONSTRAINT trajet_nombre_images_check
        CHECK (nombre_images >= 0),
    ADD CONSTRAINT trajet_date_fin_check
        CHECK (date_fin >= date_debut);

-- Les anciens trajets restent à NULL.
ALTER TABLE public.trajet
    ALTER COLUMN statut SET DEFAULT 'en_cours';

COMMIT;
