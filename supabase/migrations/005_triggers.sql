-- B.2 bis-B.4 : concurrence, expiration et création horodatée.
BEGIN;

CREATE OR REPLACE FUNCTION public.verifier_insertion_empreinte()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_statut TEXT;
    v_nombre_images INTEGER;
BEGIN
    SELECT statut, nombre_images
    INTO v_statut, v_nombre_images
    FROM public.trajet
    WHERE id = NEW.trajet_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trajet introuvable';
    END IF;

    IF v_statut IS NULL
       OR v_statut NOT IN ('en_cours', 'synchronisation') THEN
        RAISE EXCEPTION 'Insertion interdite pour ce statut de trajet';
    END IF;

    IF NEW.numero_image IS NULL OR NEW.numero_image < 0 THEN
        RAISE EXCEPTION 'Numéro d''image invalide';
    END IF;

    IF v_statut = 'synchronisation' THEN
        IF v_nombre_images IS NULL
           OR NEW.numero_image >= v_nombre_images THEN
            RAISE EXCEPTION 'Numéro d''image hors des limites du trajet';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER controle_insertion_empreinte
BEFORE INSERT ON public.empreinte
FOR EACH ROW
EXECUTE FUNCTION public.verifier_insertion_empreinte();

REVOKE ALL ON FUNCTION public.verifier_insertion_empreinte()
FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.calculer_date_expiration()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    IF NEW.date_fin IS NULL THEN
        RAISE EXCEPTION 'Date de fin manquante';
    END IF;
    NEW.date_expiration := NEW.date_fin + INTERVAL '30 days';
    RETURN NEW;
END;
$$;

CREATE TRIGGER calcul_expiration_trajet
BEFORE UPDATE OF statut ON public.trajet
FOR EACH ROW
WHEN (OLD.statut = 'en_cours' AND NEW.statut = 'synchronisation')
EXECUTE FUNCTION public.calculer_date_expiration();

-- Ajout sans valeur rétroactive pour les anciens trajets.
ALTER TABLE public.trajet ADD COLUMN date_creation TIMESTAMPTZ;
ALTER TABLE public.trajet ALTER COLUMN date_creation SET DEFAULT now();

CREATE OR REPLACE FUNCTION public.initialiser_date_creation()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    NEW.date_creation := now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER initialisation_date_creation_trajet
BEFORE INSERT ON public.trajet
FOR EACH ROW
EXECUTE FUNCTION public.initialiser_date_creation();

COMMIT;
