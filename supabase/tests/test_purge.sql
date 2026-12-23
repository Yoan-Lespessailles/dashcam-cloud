-- Test administratif : purge et suppression en cascade, sans persistance.
BEGIN;

DO $$
DECLARE
    v_conducteur UUID;
    v_vehicule UUID;
    v_trajet_a UUID := gen_random_uuid();
    v_trajet_b UUID := gen_random_uuid();
    v_trajet_c UUID := gen_random_uuid();
    v_trajet_d UUID := gen_random_uuid();
    v_trajet UUID;
    v_supprimes BIGINT;
    v_trajets_restants BIGINT;
    v_empreintes_restantes BIGINT;
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.trajet
        WHERE (
            statut IN ('synchronisation', 'termine', 'expire')
            AND date_expiration <= now()
        ) OR (
            statut = 'en_cours'
            AND date_creation + INTERVAL '30 days' <= now()
        )
    ) THEN
        RAISE EXCEPTION
            'Des trajets existants sont éligibles à la purge. Test annulé.';
    END IF;

    SELECT conducteur_id, vehicule_id
    INTO v_conducteur, v_vehicule
    FROM public.conducteur_vehicule LIMIT 1;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Aucune association conducteur-vehicule';
    END IF;

    FOREACH v_trajet IN ARRAY ARRAY[
        v_trajet_a, v_trajet_b, v_trajet_c, v_trajet_d
    ]
    LOOP
        INSERT INTO public.trajet (
            id, conducteur_id, vehicule_id, date_debut, statut
        )
        VALUES (
            v_trajet, v_conducteur, v_vehicule,
            now() - INTERVAL '32 days', 'en_cours'
        );

        INSERT INTO public.empreinte (
            trajet_id, numero_image, hash, date_capture
        )
        VALUES
            (v_trajet, 0, repeat('a', 64), now() - INTERVAL '32 days'),
            (v_trajet, 1, repeat('b', 64), now() - INTERVAL '32 days');
    END LOOP;

    -- A et D : expirés.
    UPDATE public.trajet
    SET statut = 'synchronisation',
        date_fin = now() - INTERVAL '31 days',
        nombre_images = 2
    WHERE id IN (v_trajet_a, v_trajet_d);

    UPDATE public.trajet SET statut = 'termine' WHERE id = v_trajet_a;

    -- B : terminé, non expiré.
    UPDATE public.trajet
    SET statut = 'synchronisation',
        date_debut = now() - INTERVAL '2 days',
        date_fin = now() - INTERVAL '1 day',
        nombre_images = 2
    WHERE id = v_trajet_b;

    UPDATE public.trajet SET statut = 'termine' WHERE id = v_trajet_b;

    -- C : abandonné.
    UPDATE public.trajet
    SET date_creation = now() - INTERVAL '31 days'
    WHERE id = v_trajet_c;

    v_supprimes := public.purger_trajets_expires();

    SELECT COUNT(*) INTO v_trajets_restants FROM public.trajet
    WHERE id IN (v_trajet_a, v_trajet_b, v_trajet_c, v_trajet_d);

    SELECT COUNT(*) INTO v_empreintes_restantes FROM public.empreinte
    WHERE trajet_id IN (v_trajet_a, v_trajet_b, v_trajet_c, v_trajet_d);

    IF v_supprimes <> 3
       OR v_trajets_restants <> 1
       OR v_empreintes_restantes <> 2
       OR NOT EXISTS (
           SELECT 1 FROM public.trajet WHERE id = v_trajet_b
       )
       OR (
           SELECT COUNT(*) FROM public.empreinte WHERE trajet_id = v_trajet_b
       ) <> 2 THEN
        RAISE EXCEPTION 'TEST DE PURGE NON VALIDE';
    END IF;

    RAISE NOTICE 'Trajets supprimés : %', v_supprimes;
    RAISE NOTICE 'Trajets restants : %', v_trajets_restants;
    RAISE NOTICE 'Empreintes restantes : %', v_empreintes_restantes;
    RAISE NOTICE 'TEST DE PURGE VALIDE';
END;
$$;

ROLLBACK;
