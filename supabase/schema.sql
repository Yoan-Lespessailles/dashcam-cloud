-- Smart Dashcam : installation du schéma applicatif final.
-- Source : export public PostgreSQL 17.11 du 27/12/2026, pg_dump 17.12.
-- À exécuter UNE FOIS comme postgres dans une NOUVELLE instance Supabase.
-- Ne pas exécuter sur le projet existant et ne pas rejouer 001-008.
-- Auth, les rôles et le schéma public sont fournis par Supabase.
-- Pas de comptes, de données, de mots de passe ni de tâche cron dans ce fichier.
BEGIN;

-- Protection contre une exécution sur un schéma déjà installé.
DO $$
BEGIN
    IF current_user <> 'postgres' THEN
        RAISE EXCEPTION 'Installer le schéma depuis le SQL Editor en tant que postgres';
    END IF;
    IF to_regclass('auth.users') IS NULL OR to_regprocedure('auth.uid()') IS NULL THEN
        RAISE EXCEPTION 'Supabase Auth doit être initialisé';
    END IF;
    IF EXISTS (
        SELECT 1 FROM unnest(ARRAY['assureur','conducteur','conducteur_vehicule',
                                   'empreinte','trajet','vehicule']) AS t(nom)
        WHERE to_regclass('public.' || t.nom) IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Schéma déjà présent : installation annulée';
    END IF;
END;
$$;

-- Les six tables, contraintes, index, fonctions, triggers et politiques RLS
-- ci-dessous reprennent les définitions exportées sans modification métier.

CREATE TABLE public.assureur (
    id uuid NOT NULL
);


--
-- Name: conducteur; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.conducteur (
    id uuid NOT NULL,
    nom text NOT NULL,
    prenom text NOT NULL
);


--
-- Name: conducteur_vehicule; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.conducteur_vehicule (
    conducteur_id uuid NOT NULL,
    vehicule_id uuid NOT NULL,
    role_assurance text NOT NULL,
    CONSTRAINT conducteur_vehicule_role_assurance_check CHECK ((role_assurance = ANY (ARRAY['principal'::text, 'secondaire'::text])))
);


--
-- Name: empreinte; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.empreinte (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    trajet_id uuid NOT NULL,
    numero_image integer NOT NULL,
    hash text NOT NULL,
    date_capture timestamp with time zone NOT NULL,
    date_reception timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT empreintes_hash_check CHECK ((hash ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT empreintes_numero_image_check CHECK ((numero_image >= 0))
);


--
-- Name: trajet; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trajet (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    conducteur_id uuid NOT NULL,
    date_debut timestamp with time zone NOT NULL,
    vehicule_id uuid NOT NULL,
    date_fin timestamp with time zone,
    statut text DEFAULT 'en_cours'::text,
    nombre_images integer,
    date_expiration timestamp with time zone,
    date_creation timestamp with time zone DEFAULT now(),
    CONSTRAINT trajet_date_fin_check CHECK ((date_fin >= date_debut)),
    CONSTRAINT trajet_nombre_images_check CHECK ((nombre_images >= 0)),
    CONSTRAINT trajet_statut_check CHECK ((statut = ANY (ARRAY['en_cours'::text, 'synchronisation'::text, 'termine'::text, 'expire'::text])))
);


--
-- Name: vehicule; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vehicule (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    immatriculation text NOT NULL,
    marque text NOT NULL,
    modele text NOT NULL
);


--
-- Name: assureur assureur_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.assureur
    ADD CONSTRAINT assureur_pkey PRIMARY KEY (id);


--
-- Name: conducteur conducteur_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conducteur
    ADD CONSTRAINT conducteur_pkey PRIMARY KEY (id);


--
-- Name: conducteur_vehicule conducteur_vehicule_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conducteur_vehicule
    ADD CONSTRAINT conducteur_vehicule_pkey PRIMARY KEY (conducteur_id, vehicule_id);


--
-- Name: empreinte empreinte_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.empreinte
    ADD CONSTRAINT empreinte_pkey PRIMARY KEY (id);


--
-- Name: empreinte empreintes_trajet_id_numero_image_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.empreinte
    ADD CONSTRAINT empreintes_trajet_id_numero_image_key UNIQUE (trajet_id, numero_image);


--
-- Name: trajet trajet_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trajet
    ADD CONSTRAINT trajet_pkey PRIMARY KEY (id);


--
-- Name: vehicule vehicule_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vehicule
    ADD CONSTRAINT vehicule_pkey PRIMARY KEY (id);


--
-- Name: idx_trajets_conducteur; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trajets_conducteur ON public.trajet USING btree (conducteur_id);


-- Fonctions métier issues de l’export du 27 décembre 2026.

CREATE FUNCTION public.calculer_date_expiration() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
BEGIN
    IF NEW.date_fin IS NULL THEN
        RAISE EXCEPTION 'Date de fin manquante';
    END IF;

    NEW.date_expiration :=
        NEW.date_fin + INTERVAL '30 days';

    RETURN NEW;
END;
$$;

CREATE FUNCTION public.finaliser_trajet(p_trajet_id uuid) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_trajet public.trajet%ROWTYPE;
    v_nombre BIGINT;
    v_nombre_distinct BIGINT;
    v_min INTEGER;
    v_max INTEGER;

BEGIN
    -- Vérification de l'authentification
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'Utilisateur non authentifié';
    END IF;

    -- Recherche et verrouillage du trajet
    SELECT *
    INTO v_trajet
    FROM public.trajet
    WHERE id = p_trajet_id
      AND conducteur_id = auth.uid()
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trajet introuvable ou accès interdit';
    END IF;

    -- Gestion d'un appel répété
    IF v_trajet.statut = 'termine' THEN
        RETURN;
    END IF;

    -- Vérification du statut
    IF v_trajet.statut IS DISTINCT FROM 'synchronisation' THEN
        RAISE EXCEPTION 'Le trajet doit être en synchronisation';
    END IF;

    IF v_trajet.nombre_images IS NULL
       OR v_trajet.nombre_images <= 0
       OR v_trajet.date_fin IS NULL THEN
        RAISE EXCEPTION 'Métadonnées du trajet invalides';
    END IF;

    -- Analyse des empreintes présentes
    SELECT
        COUNT(*),
        COUNT(DISTINCT numero_image),
        MIN(numero_image),
        MAX(numero_image)
    INTO
        v_nombre,
        v_nombre_distinct,
        v_min,
        v_max
    FROM public.empreinte
    WHERE trajet_id = p_trajet_id;

    -- Vérification du nombre d'empreintes
    IF v_nombre <> v_trajet.nombre_images THEN
        RAISE EXCEPTION
            'Nombre incorrect : % empreintes reçues sur % attendues',
            v_nombre,
            v_trajet.nombre_images;
    END IF;

    -- Vérification de l'unicité et de la continuité
    IF v_nombre_distinct <> v_nombre
       OR v_min IS DISTINCT FROM 0
       OR v_max IS DISTINCT FROM (v_trajet.nombre_images - 1) THEN
        RAISE EXCEPTION 'Numérotation des empreintes non conforme';
    END IF;

    -- Finalisation du trajet
    UPDATE public.trajet
    SET statut = 'termine'
    WHERE id = p_trajet_id;

END;
$$;

CREATE FUNCTION public.initialiser_date_creation() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
BEGIN
    NEW.date_creation := now();
    RETURN NEW;
END;
$$;

CREATE FUNCTION public.purger_trajets_expires() RETURNS bigint
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
DECLARE
    v_nombre_supprimes BIGINT;

BEGIN
    DELETE FROM public.trajet
    WHERE (
        statut IN ('synchronisation', 'termine', 'expire')
        AND date_expiration <= now()
    )
    OR (
        statut = 'en_cours'
        AND date_creation + INTERVAL '30 days' <= now()
    );

    GET DIAGNOSTICS v_nombre_supprimes = ROW_COUNT;

    RETURN v_nombre_supprimes;
END;
$$;

CREATE FUNCTION public.terminer_acquisition(p_trajet_id uuid, p_date_fin timestamp with time zone, p_nombre_images integer) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_trajet public.trajet%ROWTYPE;

BEGIN
    -- Vérification de l'authentification
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'Utilisateur non authentifié';
    END IF;

    -- Recherche et verrouillage du trajet du conducteur
    SELECT *
    INTO v_trajet
    FROM public.trajet
    WHERE id = p_trajet_id
      AND conducteur_id = auth.uid()
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trajet introuvable ou accès interdit';
    END IF;

    -- Gestion des retransmissions identiques
    IF v_trajet.statut IN ('synchronisation', 'termine')
       AND v_trajet.date_fin = p_date_fin
       AND v_trajet.nombre_images = p_nombre_images THEN
        RETURN;
    END IF;

    -- Vérification du statut
    IF v_trajet.statut IS DISTINCT FROM 'en_cours' THEN
        RAISE EXCEPTION 'Le trajet doit être en cours';
    END IF;

    -- Vérification du nombre d'images
    IF p_nombre_images IS NULL
       OR p_nombre_images <= 0 THEN
        RAISE EXCEPTION 'Nombre d''images invalide';
    END IF;

    -- Vérification de la date de fin
    IF p_date_fin IS NULL
       OR p_date_fin < v_trajet.date_debut
       OR p_date_fin > now() + INTERVAL '5 seconds' THEN
        RAISE EXCEPTION 'Date de fin invalide';
    END IF;

    -- Fin de l'acquisition
    UPDATE public.trajet
    SET date_fin = p_date_fin,
        nombre_images = p_nombre_images,
        statut = 'synchronisation'
    WHERE id = p_trajet_id;

END;
$$;

CREATE FUNCTION public.verifier_insertion_empreinte() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_statut TEXT;
    v_nombre_images INTEGER;

BEGIN
    -- Verrouillage partagé du trajet
    SELECT statut, nombre_images
    INTO v_statut, v_nombre_images
    FROM public.trajet
    WHERE id = NEW.trajet_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Trajet introuvable';
    END IF;

    -- Vérification du statut
    IF v_statut IS NULL
       OR v_statut NOT IN ('en_cours', 'synchronisation') THEN
        RAISE EXCEPTION
            'Insertion interdite pour ce statut de trajet';
    END IF;

    -- Vérification du numéro d'image
    IF NEW.numero_image IS NULL
       OR NEW.numero_image < 0 THEN
        RAISE EXCEPTION 'Numéro d''image invalide';
    END IF;

    -- Contrôle des limites après la fin de l'acquisition
    IF v_statut = 'synchronisation' THEN
        IF v_nombre_images IS NULL
           OR NEW.numero_image >= v_nombre_images THEN
            RAISE EXCEPTION
                'Numéro d''image hors des limites du trajet';
        END IF;
    END IF;

    RETURN NEW;

END;
$$;

--
-- Name: trajet calcul_expiration_trajet; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER calcul_expiration_trajet BEFORE UPDATE OF statut ON public.trajet FOR EACH ROW WHEN (((old.statut = 'en_cours'::text) AND (new.statut = 'synchronisation'::text))) EXECUTE FUNCTION public.calculer_date_expiration();


--
-- Name: empreinte controle_insertion_empreinte; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER controle_insertion_empreinte BEFORE INSERT ON public.empreinte FOR EACH ROW EXECUTE FUNCTION public.verifier_insertion_empreinte();


--
-- Name: trajet initialisation_date_creation_trajet; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER initialisation_date_creation_trajet BEFORE INSERT ON public.trajet FOR EACH ROW EXECUTE FUNCTION public.initialiser_date_creation();


--
-- Name: assureur assureur_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.assureur
    ADD CONSTRAINT assureur_id_fkey FOREIGN KEY (id) REFERENCES auth.users(id);


--
-- Name: conducteur conducteur_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conducteur
    ADD CONSTRAINT conducteur_id_fkey FOREIGN KEY (id) REFERENCES auth.users(id);


--
-- Name: conducteur_vehicule conducteur_vehicule_conducteur_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conducteur_vehicule
    ADD CONSTRAINT conducteur_vehicule_conducteur_id_fkey FOREIGN KEY (conducteur_id) REFERENCES public.conducteur(id);


--
-- Name: conducteur_vehicule conducteur_vehicule_vehicule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conducteur_vehicule
    ADD CONSTRAINT conducteur_vehicule_vehicule_id_fkey FOREIGN KEY (vehicule_id) REFERENCES public.vehicule(id);


--
-- Name: empreinte empreinte_trajet_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.empreinte
    ADD CONSTRAINT empreinte_trajet_id_fkey FOREIGN KEY (trajet_id) REFERENCES public.trajet(id) ON DELETE CASCADE;


--
-- Name: trajet trajet_conducteur_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trajet
    ADD CONSTRAINT trajet_conducteur_id_fkey FOREIGN KEY (conducteur_id) REFERENCES public.conducteur(id);


--
-- Name: trajet trajet_vehicule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trajet
    ADD CONSTRAINT trajet_vehicule_id_fkey FOREIGN KEY (vehicule_id) REFERENCES public.vehicule(id);


--
-- Name: empreinte ajouter_son_empreinte; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY ajouter_son_empreinte ON public.empreinte FOR INSERT TO authenticated WITH CHECK ((EXISTS ( SELECT 1
   FROM public.trajet t
  WHERE ((t.id = empreinte.trajet_id) AND (t.conducteur_id = ( SELECT auth.uid() AS uid)) AND (t.statut = ANY (ARRAY['en_cours'::text, 'synchronisation'::text]))))));


--
-- Name: trajet ajouter_son_trajet; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY ajouter_son_trajet ON public.trajet FOR INSERT TO authenticated WITH CHECK (((conducteur_id = ( SELECT auth.uid() AS uid)) AND (EXISTS ( SELECT 1
   FROM public.conducteur_vehicule cv
  WHERE ((cv.vehicule_id = trajet.vehicule_id) AND (cv.conducteur_id = ( SELECT auth.uid() AS uid))))) AND (statut = 'en_cours'::text) AND (date_fin IS NULL) AND (nombre_images IS NULL) AND (date_expiration IS NULL)));


--
-- Name: assureur; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.assureur ENABLE ROW LEVEL SECURITY;

--
-- Name: conducteur assureur_lecture; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY assureur_lecture ON public.conducteur FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.assureur a
  WHERE (a.id = ( SELECT auth.uid() AS uid)))));


--
-- Name: conducteur_vehicule assureur_lecture; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY assureur_lecture ON public.conducteur_vehicule FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.assureur a
  WHERE (a.id = ( SELECT auth.uid() AS uid)))));


--
-- Name: empreinte assureur_lecture; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY assureur_lecture ON public.empreinte FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.assureur a
  WHERE (a.id = ( SELECT auth.uid() AS uid)))));


--
-- Name: trajet assureur_lecture; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY assureur_lecture ON public.trajet FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.assureur a
  WHERE (a.id = ( SELECT auth.uid() AS uid)))));


--
-- Name: vehicule assureur_lecture; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY assureur_lecture ON public.vehicule FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.assureur a
  WHERE (a.id = ( SELECT auth.uid() AS uid)))));


--
-- Name: conducteur; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.conducteur ENABLE ROW LEVEL SECURITY;

--
-- Name: conducteur_vehicule; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.conducteur_vehicule ENABLE ROW LEVEL SECURITY;

--
-- Name: empreinte; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.empreinte ENABLE ROW LEVEL SECURITY;

--
-- Name: conducteur_vehicule lire_ses_associations; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY lire_ses_associations ON public.conducteur_vehicule FOR SELECT TO authenticated USING ((conducteur_id = ( SELECT auth.uid() AS uid)));


--
-- Name: empreinte lire_ses_empreintes; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY lire_ses_empreintes ON public.empreinte FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.trajet t
  WHERE ((t.id = empreinte.trajet_id) AND (t.conducteur_id = ( SELECT auth.uid() AS uid))))));


--
-- Name: trajet lire_ses_trajets; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY lire_ses_trajets ON public.trajet FOR SELECT TO authenticated USING ((conducteur_id = ( SELECT auth.uid() AS uid)));


--
-- Name: vehicule lire_ses_vehicules; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY lire_ses_vehicules ON public.vehicule FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.conducteur_vehicule cv
  WHERE ((cv.vehicule_id = vehicule.id) AND (cv.conducteur_id = ( SELECT auth.uid() AS uid))))));


--
-- Name: conducteur lire_son_profil; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY lire_son_profil ON public.conducteur FOR SELECT TO authenticated USING ((id = ( SELECT auth.uid() AS uid)));


--
-- Name: assureur lire_son_statut_assureur; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY lire_son_statut_assureur ON public.assureur FOR SELECT TO authenticated USING ((id = ( SELECT auth.uid() AS uid)));


--
-- Name: trajet; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.trajet ENABLE ROW LEVEL SECURITY;

--
-- Name: vehicule; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.vehicule ENABLE ROW LEVEL SECURITY;

-- Permissions applicatives : neutraliser les droits hérités des réglages
-- par défaut de création d'objets, sans modifier ceux des autres objets.
GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;

REVOKE ALL ON TABLE public.assureur, public.conducteur,
    public.conducteur_vehicule, public.empreinte, public.trajet, public.vehicule
    FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT ON TABLE public.assureur, public.conducteur,
    public.conducteur_vehicule, public.vehicule TO authenticated;
GRANT SELECT, INSERT ON TABLE public.empreinte, public.trajet TO authenticated;
-- Droits service_role constatés dans l'export (rôle exclusivement serveur).
GRANT REFERENCES, TRIGGER, TRUNCATE, MAINTAIN ON TABLE public.assureur,
    public.conducteur, public.conducteur_vehicule, public.empreinte,
    public.trajet, public.vehicule TO service_role;

REVOKE ALL ON FUNCTION public.calculer_date_expiration(),
    public.finaliser_trajet(uuid), public.initialiser_date_creation(),
    public.purger_trajets_expires(),
    public.terminer_acquisition(uuid, timestamptz, integer),
    public.verifier_insertion_empreinte()
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.finaliser_trajet(uuid),
    public.terminer_acquisition(uuid, timestamptz, integer) TO authenticated;
-- Les autres fonctions sont utilisées par les triggers ou l'administrateur.
-- Les triggers sont créés par postgres et ne nécessitent pas de droit
-- EXECUTE directement accordé aux utilisateurs de l'application.

COMMIT;
