-- C.2 : dix tests négatifs sur les règles métier.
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
    v_trajet UUID := gen_random_uuid();
    v_debut TIMESTAMPTZ := now() - INTERVAL '1 minute';
    v_fin TIMESTAMPTZ := now();
    v_test RECORD;
    v_refus BOOLEAN;
    v_valides INTEGER := 0;
    v_lignes BIGINT;
    v_statut TEXT;
    v_nombre BIGINT;
BEGIN
    -- C.2.1 : création directe d'un trajet terminé.
    v_refus := false;
    BEGIN
        INSERT INTO public.trajet (conducteur_id, vehicule_id, date_debut, statut)
        VALUES (auth.uid(), current_setting('test.vehicule_id')::UUID, v_debut, 'termine');
    EXCEPTION WHEN insufficient_privilege THEN
        v_refus := true;
    END;
    IF NOT v_refus THEN RAISE EXCEPTION 'ÉCHEC C.2.1'; END IF;
    v_valides := v_valides + 1;

    INSERT INTO public.trajet (id, conducteur_id, vehicule_id, date_debut)
    VALUES (v_trajet, auth.uid(), current_setting('test.vehicule_id')::UUID, v_debut);

    -- C.2.2 à C.2.5 : RPC invalides.
    FOR v_test IN
        SELECT * FROM (VALUES
            ('C.2.2',
             format('SELECT public.finaliser_trajet(%L::UUID)', v_trajet),
             'Le trajet doit être en synchronisation'),
            ('C.2.3',
             format('SELECT public.terminer_acquisition(%L::UUID, %L::TIMESTAMPTZ, 0)',
                    v_trajet, v_fin),
             'Nombre d''images invalide'),
            ('C.2.4',
             format('SELECT public.terminer_acquisition(%L::UUID, %L::TIMESTAMPTZ, -1)',
                    v_trajet, v_fin),
             'Nombre d''images invalide'),
            ('C.2.5',
             format('SELECT public.terminer_acquisition(%L::UUID, %L::TIMESTAMPTZ, 3)',
                    v_trajet, v_debut - INTERVAL '1 second'),
             'Date de fin invalide')
        ) AS tests(nom, commande, erreur_attendue)
    LOOP
        v_refus := false;
        BEGIN
            EXECUTE v_test.commande;
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM <> v_test.erreur_attendue THEN RAISE; END IF;
            v_refus := true;
        END;
        IF NOT v_refus THEN RAISE EXCEPTION 'ÉCHEC %', v_test.nom; END IF;
        v_valides := v_valides + 1;
    END LOOP;

    INSERT INTO public.empreinte (trajet_id, numero_image, hash, date_capture)
    VALUES (v_trajet, 0, repeat('a', 64), v_debut),
           (v_trajet, 1, repeat('b', 64), v_debut);

    PERFORM public.terminer_acquisition(v_trajet, v_fin, 3);

    -- C.2.6 : empreintes manquantes.
    v_refus := false;
    BEGIN
        PERFORM public.finaliser_trajet(v_trajet);
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'Nombre incorrect : 2 empreintes reçues sur 3 attendues'
        THEN RAISE; END IF;
        v_refus := true;
    END;
    IF NOT v_refus THEN RAISE EXCEPTION 'ÉCHEC C.2.6'; END IF;
    v_valides := v_valides + 1;

    -- C.2.7 : numéro hors limites.
    v_refus := false;
    BEGIN
        INSERT INTO public.empreinte (trajet_id, numero_image, hash, date_capture)
        VALUES (v_trajet, 3, repeat('c', 64), v_fin);
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'Numéro d''image hors des limites du trajet'
        THEN RAISE; END IF;
        v_refus := true;
    END;
    IF NOT v_refus THEN RAISE EXCEPTION 'ÉCHEC C.2.7'; END IF;
    v_valides := v_valides + 1;

    -- C.2.8 : modification du nombre déclaré.
    v_refus := false;
    BEGIN
        PERFORM public.terminer_acquisition(v_trajet, v_fin, 4);
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'Le trajet doit être en cours' THEN RAISE; END IF;
        v_refus := true;
    END;
    IF NOT v_refus THEN RAISE EXCEPTION 'ÉCHEC C.2.8'; END IF;
    v_valides := v_valides + 1;

    INSERT INTO public.empreinte (trajet_id, numero_image, hash, date_capture)
    VALUES (v_trajet, 2, repeat('c', 64), v_fin);

    PERFORM public.finaliser_trajet(v_trajet);

    -- C.2.9 : insertion après finalisation.
    v_refus := false;
    BEGIN
        INSERT INTO public.empreinte (trajet_id, numero_image, hash, date_capture)
        VALUES (v_trajet, 3, repeat('d', 64), v_fin);
    EXCEPTION
        WHEN raise_exception THEN
            IF SQLERRM <> 'Insertion interdite pour ce statut de trajet'
            THEN RAISE; END IF;
            v_refus := true;
        WHEN insufficient_privilege THEN
            v_refus := true;
    END;
    IF NOT v_refus THEN RAISE EXCEPTION 'ÉCHEC C.2.9'; END IF;
    v_valides := v_valides + 1;

    -- C.2.10 : retour direct à un état antérieur.
    v_refus := false;
    BEGIN
        UPDATE public.trajet SET statut = 'en_cours' WHERE id = v_trajet;
        GET DIAGNOSTICS v_lignes = ROW_COUNT;
        v_refus := (v_lignes = 0);
    EXCEPTION WHEN insufficient_privilege THEN
        v_refus := true;
    END;
    IF NOT v_refus THEN RAISE EXCEPTION 'ÉCHEC C.2.10'; END IF;
    v_valides := v_valides + 1;

    SELECT statut INTO STRICT v_statut FROM public.trajet WHERE id = v_trajet;
    SELECT COUNT(*) INTO v_nombre FROM public.empreinte WHERE trajet_id = v_trajet;

    IF v_statut IS DISTINCT FROM 'termine' OR v_nombre <> 3 OR v_valides <> 10 THEN
        RAISE EXCEPTION 'ÉCHEC : état final incohérent';
    END IF;

    RAISE NOTICE 'Tests négatifs validés : % / 10', v_valides;
    RAISE NOTICE 'TEST C.2 VALIDE';
END;
$$;

RESET ROLE;
ROLLBACK;
