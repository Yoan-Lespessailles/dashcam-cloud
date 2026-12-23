-- C.1 : cycle complet et rejeu idempotent des RPC.
BEGIN;

DO $$
DECLARE
    v_conducteur UUID;
    v_vehicule UUID;
BEGIN
    SELECT cv.conducteur_id, cv.vehicule_id
    INTO v_conducteur, v_vehicule
    FROM public.conducteur_vehicule cv
    JOIN auth.users u ON u.id = cv.conducteur_id
    WHERE u.email = 'conducteur1@exemple.com'
    LIMIT 1;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Aucune association trouvée pour le conducteur 1';
    END IF;

    PERFORM set_config('request.jwt.claim.sub', v_conducteur::TEXT, true);
    PERFORM set_config('request.jwt.claims',
        json_build_object('sub', v_conducteur, 'role', 'authenticated')::TEXT, true);
    PERFORM set_config('test.vehicule_id', v_vehicule::TEXT, true);
END;
$$;

SET LOCAL ROLE authenticated;

DO $$
DECLARE
    v_trajet_id UUID := gen_random_uuid();
    v_date_debut TIMESTAMPTZ := now() - INTERVAL '1 minute';
    v_date_fin TIMESTAMPTZ := now();
    v_trajet public.trajet%ROWTYPE;
    v_nombre BIGINT;
BEGIN
    INSERT INTO public.trajet (id, conducteur_id, vehicule_id, date_debut)
    VALUES (v_trajet_id, auth.uid(),
            current_setting('test.vehicule_id')::UUID, v_date_debut);

    SELECT * INTO STRICT v_trajet FROM public.trajet WHERE id = v_trajet_id;
    IF v_trajet.statut IS DISTINCT FROM 'en_cours'
       OR v_trajet.date_creation IS NULL
       OR v_trajet.date_fin IS NOT NULL
       OR v_trajet.date_expiration IS NOT NULL THEN
        RAISE EXCEPTION 'ÉCHEC : création du trajet';
    END IF;

    INSERT INTO public.empreinte (trajet_id, numero_image, hash, date_capture)
    SELECT v_trajet_id, numero, repeat('a', 64), v_date_debut
    FROM generate_series(0, 2) AS numero;

    PERFORM public.terminer_acquisition(v_trajet_id, v_date_fin, 5);

    SELECT * INTO STRICT v_trajet FROM public.trajet WHERE id = v_trajet_id;

    IF v_trajet.statut IS DISTINCT FROM 'synchronisation'
       OR v_trajet.nombre_images IS DISTINCT FROM 5
       OR v_trajet.date_fin IS DISTINCT FROM v_date_fin
       OR v_trajet.date_expiration IS DISTINCT FROM
          (v_date_fin + INTERVAL '30 days') THEN
        RAISE EXCEPTION 'ÉCHEC : fin d''acquisition';
    END IF;

    PERFORM public.terminer_acquisition(v_trajet_id, v_date_fin, 5);

    INSERT INTO public.empreinte (trajet_id, numero_image, hash, date_capture)
    SELECT v_trajet_id, numero, repeat('b', 64), v_date_fin
    FROM generate_series(3, 4) AS numero;

    PERFORM public.finaliser_trajet(v_trajet_id);
    PERFORM public.finaliser_trajet(v_trajet_id);

    SELECT * INTO STRICT v_trajet FROM public.trajet WHERE id = v_trajet_id;
    SELECT COUNT(*) INTO v_nombre FROM public.empreinte WHERE trajet_id = v_trajet_id;

    IF v_trajet.statut IS DISTINCT FROM 'termine'
       OR v_nombre <> 5
       OR v_trajet.nombre_images IS DISTINCT FROM 5
       OR v_trajet.date_fin IS DISTINCT FROM v_date_fin
       OR v_trajet.date_expiration IS DISTINCT FROM
          (v_date_fin + INTERVAL '30 days') THEN
        RAISE EXCEPTION 'ÉCHEC : finalisation du trajet';
    END IF;

    RAISE NOTICE 'Statut final : %', v_trajet.statut;
    RAISE NOTICE 'Empreintes présentes : %', v_nombre;
    RAISE NOTICE 'TEST C.1 VALIDE';
END;
$$;

RESET ROLE;
ROLLBACK;
