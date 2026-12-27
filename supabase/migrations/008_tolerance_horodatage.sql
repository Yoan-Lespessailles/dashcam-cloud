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
       OR p_date_fin > now() + INTERVAL '5 seconds' THEN
        RAISE EXCEPTION 'Date de fin invalide';
    END IF;

    UPDATE public.trajet
    SET date_fin = p_date_fin,
        nombre_images = p_nombre_images,
        statut = 'synchronisation'
    WHERE id = p_trajet_id;
END;
$$;

COMMIT;
