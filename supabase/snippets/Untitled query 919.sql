-- =====================================================================
-- 1. TABLA OPERATIVA: ANÁLISIS DE SUELOS POR LOTE
-- =====================================================================
CREATE TABLE IF NOT EXISTS public.analisis_suelos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(id),
    nombre_lote VARCHAR(150) NOT NULL,
    fecha_muestreo DATE DEFAULT CURRENT_DATE,
    profundidad_cm NUMERIC(5,2) NOT NULL DEFAULT 20.00,
    densidad_aparente NUMERIC(4,2),
    -- Fracciones granulométricas (USDA)
    arena_pct NUMERIC(5,2) NOT NULL,
    limo_pct NUMERIC(5,2) NOT NULL,
    arcilla_pct NUMERIC(5,2) NOT NULL,
    clase_textural_calculada VARCHAR(50),
    grupo_textural_calculado VARCHAR(20),
    -- Materia orgánica, pH y CIC
    mo_actual_pct NUMERIC(5,2) NOT NULL,
    mo_meta_pct NUMERIC(5,2),
    relacion_cn_suelo NUMERIC(5,2),
    ph_agua NUMERIC(4,2),
    ph_cacl2 NUMERIC(4,2),
    cic_meq_100g NUMERIC(6,2),
    -- Nutrientes y métodos analíticos en JSONB (N, P, K, Ca, Mg, S y micros)
    nutrientes_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    observaciones TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT chk_profundidad_pos CHECK (profundidad_cm > 0),
    CONSTRAINT chk_suma_textura_100 CHECK (ABS((arena_pct + limo_pct + arcilla_pct) - 100.00) <= 0.50),
    CONSTRAINT chk_mo_valida CHECK (mo_actual_pct >= 0 AND mo_actual_pct <= 100),
    CONSTRAINT chk_ph_valido CHECK (ph_agua IS NULL OR (ph_agua >= 2.0 AND ph_agua <= 11.0))
);

CREATE INDEX IF NOT EXISTS idx_analisis_suelos_user_id ON public.analisis_suelos(user_id);
CREATE INDEX IF NOT EXISTS idx_analisis_suelos_lote ON public.analisis_suelos(nombre_lote);


-- =====================================================================
-- 2. TRIGGER OPCIONAL: AUTOCOMPLETAR TEXTURA Y DA DESDE LA FUNCIÓN USDA
-- =====================================================================
CREATE OR REPLACE FUNCTION public.fn_trg_completar_textura_suelo()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_clase VARCHAR;
    v_grupo VARCHAR;
    v_da NUMERIC;
BEGIN
    SELECT t.clase_textural, t.grupo_textural, t.densidad_aparente
    INTO v_clase, v_grupo, v_da
    FROM public.fn_clasificar_textura_usda(NEW.arena_pct, NEW.limo_pct, NEW.arcilla_pct) t;

    NEW.clase_textural_calculada := v_clase;
    NEW.grupo_textural_calculado := v_grupo;

    IF NEW.densidad_aparente IS NULL OR NEW.densidad_aparente <= 0 THEN
        NEW.densidad_aparente := v_da;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_completar_textura_suelo ON public.analisis_suelos;
CREATE TRIGGER trg_completar_textura_suelo
BEFORE INSERT OR UPDATE OF arena_pct, limo_pct, arcilla_pct, densidad_aparente
ON public.analisis_suelos
FOR EACH ROW
EXECUTE FUNCTION public.fn_trg_completar_textura_suelo();


-- =====================================================================
-- 3. TABLA OPERATIVA: PLANES DE FERTILIZACIÓN GENERADOS
-- =====================================================================
CREATE TABLE IF NOT EXISTS public.planes_fertilizacion (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    analisis_suelo_id UUID NOT NULL REFERENCES public.analisis_suelos(id) ON DELETE CASCADE,
    cultivo_id UUID NOT NULL REFERENCES public.ref_cultivos_necesidades(id),
    variedad VARCHAR(100),
    sistema_manejo VARCHAR(40) NOT NULL DEFAULT 'CONVENCIONAL',
    rendimiento_objetivo_t_ha NUMERIC(6,2) NOT NULL,
    duracion_ciclo_dias INTEGER NOT NULL DEFAULT 120,
    num_fraccionamientos INTEGER NOT NULL DEFAULT 2,
    es_fertirriego BOOLEAN NOT NULL DEFAULT FALSE,
    -- Snapshot de entradas (enmiendas, biofertilizantes, parámetros de cálculo)
    inputs_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    -- Resultado del balance, dosis, cronograma fenológico y métricas de eficiencia
    resultado_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    estado VARCHAR(30) NOT NULL DEFAULT 'BORRADOR',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT chk_rendimiento_pos CHECK (rendimiento_objetivo_t_ha > 0),
    CONSTRAINT chk_ciclo_pos CHECK (duracion_ciclo_dias > 0),
    CONSTRAINT chk_fracc_pos CHECK (num_fraccionamientos >= 1),
    CONSTRAINT chk_sistema_manejo CHECK (
        sistema_manejo IN ('CONVENCIONAL', 'TRANSICION_AGROECOLOGICA', 'REGENERATIVO')
    )
);

CREATE INDEX IF NOT EXISTS idx_planes_fertilizacion_suelo ON public.planes_fertilizacion(analisis_suelo_id);
CREATE INDEX IF NOT EXISTS idx_planes_fertilizacion_cultivo ON public.planes_fertilizacion(cultivo_id);