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
        RAISE EXCEPTION 'Aucun véhicule associé';
    END IF;

    PERFORM set_config(
        'request.jwt.claim.sub',
        v_conducteur::TEXT,
        true
    );

    PERFORM set_config(
        'test.vehicule_id',
        v_vehicule::TEXT,
        true
    );
END;
$$;

SET LOCAL ROLE authenticated;

DO $$
DECLARE
    v_test RECORD;
    v_trajet UUID;
    v_debut TIMESTAMPTZ := now() - INTERVAL '1 minute';
    v_statut TEXT;
    v_accepte BOOLEAN;
    v_valides INTEGER := 0;
BEGIN
    FOR v_test IN
        SELECT * FROM (VALUES
            ('T1', now() - INTERVAL '10 seconds', true),
            ('T2', now(), true),
            ('T3', now() + INTERVAL '1.4 seconds', true),
            ('T4', now() + INTERVAL '4.999 seconds', true),
            ('T5', now() + INTERVAL '5 seconds', true),
            ('T6', now() + INTERVAL '5.001 seconds', false),
            ('T7', now() + INTERVAL '10 seconds', false),
            ('T8', now() + INTERVAL '1 hour', false),
            ('T9', v_debut - INTERVAL '1 second', false),
            ('T10', NULL::TIMESTAMPTZ, false)
        ) AS tests(nom, date_fin, attendu)
    LOOP
        v_trajet := gen_random_uuid();

        INSERT INTO public.trajet (
            id,
            conducteur_id,
            vehicule_id,
            date_debut
        )
        VALUES (
            v_trajet,
            auth.uid(),
            current_setting('test.vehicule_id')::UUID,
            v_debut
        );

        v_accepte := true;

        BEGIN
            PERFORM public.terminer_acquisition(
                v_trajet,
                v_test.date_fin,
                3
            );

        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM <> 'Date de fin invalide' THEN
                RAISE;
            END IF;

            v_accepte := false;
        END;

        IF v_accepte IS DISTINCT FROM v_test.attendu THEN
            RAISE EXCEPTION
                'ÉCHEC % : comportement inattendu',
                v_test.nom;
        END IF;

        -- Vérification de l'état du trajet
        SELECT statut INTO STRICT v_statut
        FROM public.trajet
        WHERE id = v_trajet;

        IF v_accepte THEN
            IF v_statut IS DISTINCT FROM 'synchronisation' THEN
                RAISE EXCEPTION 'Statut incorrect';
            END IF;
        ELSE
            IF v_statut IS DISTINCT FROM 'en_cours' THEN
                RAISE EXCEPTION 'Statut incorrect';
            END IF;
        END IF;

        v_valides := v_valides + 1;

        RAISE NOTICE '% : % - VALIDÉ',
            v_test.nom,
            CASE
                WHEN v_accepte THEN 'ACCEPTÉ'
                ELSE 'REFUSÉ'
            END;
    END LOOP;

    RAISE NOTICE 'Tests validés : % / 10', v_valides;
    RAISE NOTICE 'TEST DE TOLÉRANCE TEMPORELLE VALIDÉ';
END;
$$;

RESET ROLE;

ROLLBACK;