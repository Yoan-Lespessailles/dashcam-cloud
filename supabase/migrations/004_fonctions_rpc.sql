-- B.1-B.2 : transitions contrôlées du cycle de vie.
BEGIN;

CREATE OR REPLACE FUNCTION public.terminer_acquisition(
    p_trajet_id UUID,
    p_date_fin TIMESTAMPTZ,
    p_nombre_images INTEGER
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_trajet public.trajet%ROWTYPE;
BEGIN
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'Utilisateur non authentifié';
    END IF;

    SELECT * INTO v_trajet
    FROM public.trajet
    WHERE id = p_trajet_id AND conducteur_id = auth.uid()
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trajet introuvable ou accès interdit';
    END IF;

    -- Un appel identique peut être rejoué après perte de réponse.
    IF v_trajet.statut IN ('synchronisation', 'termine')
       AND v_trajet.date_fin = p_date_fin
       AND v_trajet.nombre_images = p_nombre_images THEN
        RETURN;
    END IF;

    IF v_trajet.statut IS DISTINCT FROM 'en_cours' THEN
        RAISE EXCEPTION 'Le trajet doit être en cours';
    END IF;

    IF p_nombre_images IS NULL OR p_nombre_images <= 0 THEN
        RAISE EXCEPTION 'Nombre d''images invalide';
    END IF;

    IF p_date_fin IS NULL
       OR p_date_fin < v_trajet.date_debut
       OR p_date_fin > now() THEN
        RAISE EXCEPTION 'Date de fin invalide';
    END IF;

    UPDATE public.trajet
    SET date_fin = p_date_fin,
        nombre_images = p_nombre_images,
        statut = 'synchronisation'
    WHERE id = p_trajet_id;
END;
$$;

REVOKE ALL ON FUNCTION public.terminer_acquisition(UUID, TIMESTAMPTZ, INTEGER)
FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.terminer_acquisition(UUID, TIMESTAMPTZ, INTEGER)
TO authenticated;

CREATE OR REPLACE FUNCTION public.finaliser_trajet(p_trajet_id UUID)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_trajet public.trajet%ROWTYPE;
    v_nombre BIGINT;
    v_nombre_distinct BIGINT;
    v_min INTEGER;
    v_max INTEGER;
BEGIN
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'Utilisateur non authentifié';
    END IF;

    SELECT * INTO v_trajet
    FROM public.trajet
    WHERE id = p_trajet_id AND conducteur_id = auth.uid()
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trajet introuvable ou accès interdit';
    END IF;

    IF v_trajet.statut = 'termine' THEN
        RETURN;
    END IF;

    IF v_trajet.statut IS DISTINCT FROM 'synchronisation' THEN
        RAISE EXCEPTION 'Le trajet doit être en synchronisation';
    END IF;

    IF v_trajet.nombre_images IS NULL
       OR v_trajet.nombre_images <= 0
       OR v_trajet.date_fin IS NULL THEN
        RAISE EXCEPTION 'Métadonnées du trajet invalides';
    END IF;

    SELECT COUNT(*), COUNT(DISTINCT numero_image),
           MIN(numero_image), MAX(numero_image)
    INTO v_nombre, v_nombre_distinct, v_min, v_max
    FROM public.empreinte
    WHERE trajet_id = p_trajet_id;

    IF v_nombre <> v_trajet.nombre_images THEN
        RAISE EXCEPTION
            'Nombre incorrect : % empreintes reçues sur % attendues',
            v_nombre, v_trajet.nombre_images;
    END IF;

    IF v_nombre_distinct <> v_nombre
       OR v_min IS DISTINCT FROM 0
       OR v_max IS DISTINCT FROM (v_trajet.nombre_images - 1) THEN
        RAISE EXCEPTION 'Numérotation des empreintes non conforme';
    END IF;

    UPDATE public.trajet SET statut = 'termine' WHERE id = p_trajet_id;
END;
$$;

REVOKE ALL ON FUNCTION public.finaliser_trajet(UUID)
FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.finaliser_trajet(UUID) TO authenticated;

COMMIT;
