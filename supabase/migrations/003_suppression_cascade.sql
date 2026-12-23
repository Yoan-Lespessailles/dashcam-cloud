-- A.6 : supprimer les empreintes avec leur trajet.
BEGIN;

ALTER TABLE public.empreinte
    DROP CONSTRAINT empreinte_trajet_id_fkey;

ALTER TABLE public.empreinte
    ADD CONSTRAINT empreinte_trajet_id_fkey
    FOREIGN KEY (trajet_id)
    REFERENCES public.trajet(id)
    ON DELETE CASCADE;

COMMIT;
