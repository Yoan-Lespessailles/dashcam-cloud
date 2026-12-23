-- C.3 : trente vérifications de sécurité et d'isolation.
BEGIN;

DO $$
DECLARE
    v_c1 UUID;
    v_c2 UUID;
    v_assureur UUID;
    v_vehicule UUID;
    v_trajet_a UUID := gen_random_uuid();
    v_trajet_b UUID := gen_random_uuid();
    v_debut TIMESTAMPTZ := now() - INTERVAL '1 minute';
BEGIN
    SELECT id INTO STRICT v_c1 FROM auth.users
    WHERE email = 'conducteur1@exemple.com';

    SELECT id INTO STRICT v_c2 FROM auth.users
    WHERE email = 'conducteur2@exemple.com';

    SELECT id INTO STRICT v_assureur FROM auth.users
    WHERE email = 'assureur@exemple.com';

    SELECT vehicule_id INTO STRICT v_vehicule
    FROM public.conducteur_vehicule WHERE conducteur_id = v_c1 LIMIT 1;

    IF NOT EXISTS (SELECT 1 FROM public.assureur WHERE id = v_assureur) THEN
        RAISE EXCEPTION 'Compte assureur non configuré';
    END IF;

    INSERT INTO public.trajet (id, conducteur_id, vehicule_id, date_debut)
    VALUES (v_trajet_a, v_c1, v_vehicule, v_debut),
           (v_trajet_b, v_c1, v_vehicule, v_debut);

    INSERT INTO public.empreinte (trajet_id, numero_image, hash, date_capture)
    VALUES (v_trajet_a, 0, repeat('a', 64), v_debut),
           (v_trajet_b, 0, repeat('b', 64), v_debut);

    UPDATE public.trajet
    SET statut = 'synchronisation', nombre_images = 1, date_fin = now()
    WHERE id = v_trajet_b;

    PERFORM set_config('test.c1', v_c1::TEXT, true);
    PERFORM set_config('test.c2', v_c2::TEXT, true);
    PERFORM set_config('test.assureur', v_assureur::TEXT, true);
    PERFORM set_config('test.trajet_a', v_trajet_a::TEXT, true);
    PERFORM set_config('test.trajet_b', v_trajet_b::TEXT, true);
END;
$$;

SET LOCAL ROLE authenticated;

DO $$
DECLARE
    v_profil RECORD;
    v_trajet_a UUID := current_setting('test.trajet_a')::UUID;
    v_trajet_b UUID := current_setting('test.trajet_b')::UUID;
    v_nombre BIGINT;
    v_lignes BIGINT;
    v_refus BOOLEAN;
    v_test RECORD;
    v_valides INTEGER := 0;
BEGIN
    FOR v_profil IN
        SELECT * FROM (VALUES
            ('Conducteur 1', current_setting('test.c1'), 2),
            ('Conducteur 2', current_setting('test.c2'), 0),
            ('Assureur', current_setting('test.assureur'), 2)
        ) AS profils(nom, uid, lecture_attendue)
    LOOP
        PERFORM set_config('request.jwt.claim.sub', v_profil.uid, true);
        PERFORM set_config('request.jwt.claims',
            json_build_object('sub', v_profil.uid, 'role', 'authenticated')::TEXT, true);

        IF auth.uid() IS DISTINCT FROM v_profil.uid::UUID THEN
            RAISE EXCEPTION 'Identité incorrecte';
        END IF;

        -- Lecture des trajets et des empreintes.
        SELECT COUNT(*) INTO v_nombre FROM public.trajet
        WHERE id IN (v_trajet_a, v_trajet_b);

        IF v_nombre <> v_profil.lecture_attendue THEN
            RAISE EXCEPTION 'ÉCHEC lecture trajets : %', v_profil.nom;
        END IF;
        v_valides := v_valides + 1;

        SELECT COUNT(*) INTO v_nombre FROM public.empreinte
        WHERE trajet_id IN (v_trajet_a, v_trajet_b);

        IF v_nombre <> v_profil.lecture_attendue THEN
            RAISE EXCEPTION 'ÉCHEC lecture empreintes : %', v_profil.nom;
        END IF;
        v_valides := v_valides + 1;

        -- Opérations directes interdites.
        FOR v_test IN
            SELECT * FROM (VALUES
                ('Modification du statut',
                 format('UPDATE public.trajet SET statut = ''termine'' WHERE id = %L::UUID',
                        v_trajet_a)),
                ('Modification de l''expiration',
                 format('UPDATE public.trajet SET date_expiration = now() + INTERVAL ''90 days''
                         WHERE id = %L::UUID', v_trajet_b)),
                ('Modification d''une empreinte',
                 format('UPDATE public.empreinte SET hash = repeat(''f'', 64)
                         WHERE trajet_id = %L::UUID', v_trajet_a)),
                ('Suppression d''une empreinte',
                 format('DELETE FROM public.empreinte WHERE trajet_id = %L::UUID', v_trajet_a)),
                ('Suppression du trajet',
                 format('DELETE FROM public.trajet WHERE id = %L::UUID', v_trajet_a))
            ) AS tests(nom, commande)
        LOOP
            v_refus := false;
            BEGIN
                EXECUTE v_test.commande;
                GET DIAGNOSTICS v_lignes = ROW_COUNT;
                v_refus := (v_lignes = 0);
            EXCEPTION WHEN insufficient_privilege THEN
                v_refus := true;
            END;
            IF NOT v_refus THEN
                RAISE EXCEPTION 'ÉCHEC % : %', v_test.nom, v_profil.nom;
            END IF;
            v_valides := v_valides + 1;
        END LOOP;

        -- Droit d'exécuter la purge.
        IF has_function_privilege(
            current_user, 'public.purger_trajets_expires()', 'EXECUTE'
        ) THEN
            RAISE EXCEPTION 'ÉCHEC droit de purge : %', v_profil.nom;
        END IF;
        v_valides := v_valides + 1;

        IF v_profil.nom <> 'Conducteur 1' THEN
            -- Insertion pour un trajet appartenant à C1.
            v_refus := false;
            BEGIN
                INSERT INTO public.empreinte (trajet_id, numero_image, hash, date_capture)
                VALUES (v_trajet_a, 1, repeat('c', 64), now());
            EXCEPTION WHEN insufficient_privilege THEN
                v_refus := true;
            END;
            IF NOT v_refus THEN
                RAISE EXCEPTION 'ÉCHEC insertion : %', v_profil.nom;
            END IF;
            v_valides := v_valides + 1;

            -- RPC de fin d'acquisition.
            v_refus := false;
            BEGIN
                PERFORM public.terminer_acquisition(v_trajet_a, now(), 1);
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM <> 'Trajet introuvable ou accès interdit'
                THEN RAISE; END IF;
                v_refus := true;
            END;
            IF NOT v_refus THEN
                RAISE EXCEPTION 'ÉCHEC fin acquisition : %', v_profil.nom;
            END IF;
            v_valides := v_valides + 1;

            -- RPC de finalisation.
            v_refus := false;
            BEGIN
                PERFORM public.finaliser_trajet(v_trajet_b);
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM <> 'Trajet introuvable ou accès interdit'
                THEN RAISE; END IF;
                v_refus := true;
            END;
            IF NOT v_refus THEN
                RAISE EXCEPTION 'ÉCHEC finalisation : %', v_profil.nom;
            END IF;
            v_valides := v_valides + 1;
        END IF;

        RAISE NOTICE 'Profil validé : %', v_profil.nom;
    END LOOP;

    IF v_valides <> 30 THEN
        RAISE EXCEPTION 'Nombre de vérifications incorrect : %', v_valides;
    END IF;

    RAISE NOTICE 'Vérifications validées : % / 30', v_valides;
    RAISE NOTICE 'TEST C.3 VALIDE';
END;
$$;

RESET ROLE;
ROLLBACK;
