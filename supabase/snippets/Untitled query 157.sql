CREATE OR REPLACE FUNCTION public.fn_calcular_balance_nutricional(
    p_cultivo_id UUID,
    p_rendimiento_objetivo_t_ha NUMERIC,
    p_dias_ciclo INTEGER,
    p_arena_pct NUMERIC,
    p_limo_pct NUMERIC,
    p_arcilla_pct NUMERIC,
    p_mo_pct NUMERIC,
    p_profundidad_cm NUMERIC DEFAULT 20.0,
    p_densidad_aparente NUMERIC DEFAULT NULL,
    -- Valores de entrada de laboratorio (en ppm o según regla configurada)
    p_p_ppm NUMERIC DEFAULT 0,
    p_p_metodo VARCHAR DEFAULT 'Olsen',
    p_p_unidad VARCHAR DEFAULT 'ppm',
    p_k_valor NUMERIC DEFAULT 0,
    p_k_metodo VARCHAR DEFAULT 'AmAcetato_1M',
    p_k_unidad VARCHAR DEFAULT 'ppm',
    p_n_mineral_ppm NUMERIC DEFAULT 0,
    -- Enmienda orgánica opcional (kg/ha de producto y relación C/N)
    p_enmienda_kg_ha NUMERIC DEFAULT 0,
    p_enmienda_n_pct NUMERIC DEFAULT 0,
    p_enmienda_p2o5_pct NUMERIC DEFAULT 0,
    p_enmienda_k2o_pct NUMERIC DEFAULT 0,
    p_enmienda_cn NUMERIC DEFAULT NULL,
    -- Fraccionamiento y manejo
    p_num_aplicaciones INTEGER DEFAULT 2,
    p_es_fertirriego BOOLEAN DEFAULT FALSE
)
RETURNS TABLE (
    nutriente VARCHAR,
    demanda_cultivo_kg_ha NUMERIC,
    aporte_suelo_kg_ha NUMERIC,
    aporte_mo_kg_ha NUMERIC,
    aporte_enmienda_kg_ha NUMERIC,
    deficit_neto_kg_ha NUMERIC,
    erf_ajustado NUMERIC,
    dosis_fertilizante_kg_ha NUMERIC
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_clase VARCHAR;
    v_grupo VARCHAR;
    v_da NUMERIC;
    v_ms_ha NUMERIC;
    v_nivel_mo VARCHAR;
    v_f_ciclo NUMERIC;
    -- Extracción cultivo
    v_ext_n NUMERIC;
    v_ext_p NUMERIC;
    v_ext_k NUMERIC;
    -- Aportes suelo disponible
    v_disp_n NUMERIC := 0;
    v_disp_p NUMERIC := 0;
    v_disp_k NUMERIC := 0;
    -- MO y mineralización
    v_mo_kg_ha NUMERIC;
    v_n_org_total NUMERIC;
    v_k_min_anual NUMERIC;
    v_min_n NUMERIC;
    v_min_p2o5 NUMERIC;
    v_min_k2o NUMERIC;
    -- Enmienda
    v_k_enm_n NUMERIC := 0.25;
    v_k_enm_p NUMERIC := 0.50;
    v_k_enm_k NUMERIC := 0.80;
    v_enm_n NUMERIC := 0;
    v_enm_p2o5 NUMERIC := 0;
    v_enm_k2o NUMERIC := 0;
    -- ERF base y fraccionamiento
    v_erf_n_base NUMERIC;
    v_erf_p_base NUMERIC;
    v_erf_k_base NUMERIC;
    v_delta_frac NUMERIC;
    v_erf_n NUMERIC;
    v_erf_p NUMERIC;
    v_erf_k NUMERIC;
    -- Déficit y dosis final
    v_dem_n NUMERIC;
    v_dem_p NUMERIC;
    v_dem_k NUMERIC;
    v_def_n NUMERIC;
    v_def_p NUMERIC;
    v_def_k NUMERIC;
BEGIN
    -- 1. Textura, DA y masa de suelo
    SELECT t.clase_textural, t.grupo_textural, t.densidad_aparente
    INTO v_clase, v_grupo, v_da
    FROM public.fn_clasificar_textura_usda(p_arena_pct, p_limo_pct, p_arcilla_pct) t;

    IF p_densidad_aparente IS NOT NULL AND p_densidad_aparente > 0 THEN
        v_da := p_densidad_aparente;
    END IF;

    v_ms_ha := (p_profundidad_cm / 100.0) * 10000.0 * v_da;
    v_f_ciclo := GREATEST(0.05, p_dias_ciclo::NUMERIC / 365.0);

    v_nivel_mo := CASE
        WHEN p_mo_pct < 1.5 THEN 'CRITICO'
        WHEN p_mo_pct <= 3.0 THEN 'MEDIO'
        ELSE 'OPTIMO'
    END;

    -- 2. Necesidades del cultivo
    SELECT c.extraccion_n_kg_t, c.extraccion_p2o5_kg_t, c.extraccion_k2o_kg_t
    INTO v_ext_n, v_ext_p, v_ext_k
    FROM public.ref_cultivos_necesidades c
    WHERE c.id = p_cultivo_id;

    IF v_ext_n IS NULL THEN
        RAISE EXCEPTION 'No se encontró el cultivo con id %', p_cultivo_id;
    END IF;

    v_dem_n := p_rendimiento_objetivo_t_ha * v_ext_n;
    v_dem_p := p_rendimiento_objetivo_t_ha * v_ext_p;
    v_dem_k := p_rendimiento_objetivo_t_ha * v_ext_k;

    -- 3. Disponibilidad desde análisis de suelo
    v_disp_n := COALESCE(p_n_mineral_ppm, 0) * v_ms_ha * 0.001;

    SELECT COALESCE(s.kg_ha_disponible, 0)
    INTO v_disp_p
    FROM public.fn_calcular_nutriente_disponible_suelo(
        'P', p_arena_pct, p_limo_pct, p_arcilla_pct,
        p_p_metodo, p_p_unidad, p_p_ppm, p_profundidad_cm, v_da
    ) s;
    -- Convertir P elemental disponible a P2O5 equivalente si aplica
    v_disp_p := v_disp_p * 2.291;

    SELECT COALESCE(s.kg_ha_disponible, 0)
    INTO v_disp_k
    FROM public.fn_calcular_nutriente_disponible_suelo(
        'K', p_arena_pct, p_limo_pct, p_arcilla_pct,
        p_k_metodo, p_k_unidad, p_k_valor, p_profundidad_cm, v_da
    ) s;
    -- Convertir K elemental disponible a K2O equivalente
    v_disp_k := v_disp_k * 1.205;

    -- 4. Matriz ERF y mineralización anual de MO
    SELECT m.erf_n_base, m.erf_p_base, m.erf_k_base, m.tasa_mineralizacion_anual
    INTO v_erf_n_base, v_erf_p_base, v_erf_k_base, v_k_min_anual
    FROM public.ref_matriz_suelo_erf m
    WHERE m.grupo_textural = v_grupo
      AND m.nivel_mo = v_nivel_mo
    LIMIT 1;

    v_erf_n_base := COALESCE(v_erf_n_base, 0.50);
    v_erf_p_base := COALESCE(v_erf_p_base, 0.25);
    v_erf_k_base := COALESCE(v_erf_k_base, 0.70);
    v_k_min_anual := COALESCE(v_k_min_anual, 0.020);

    v_mo_kg_ha := v_ms_ha * 1000.0 * (p_mo_pct / 100.0);
    v_n_org_total := v_mo_kg_ha * 0.05;
    v_min_n := v_n_org_total * v_k_min_anual * v_f_ciclo;
    v_min_p2o5 := (v_min_n * 0.15) * 2.291;
    v_min_k2o := (v_min_n * 0.12) * 1.205;

    -- 5. Aporte de enmienda orgánica según relación C/N
    IF p_enmienda_kg_ha > 0 THEN
        IF p_enmienda_cn IS NOT NULL AND p_enmienda_cn < 15 THEN
            v_k_enm_n := 0.45; v_k_enm_p := 0.60; v_k_enm_k := 0.85;
        ELSIF p_enmienda_cn IS NOT NULL AND p_enmienda_cn > 25 THEN
            v_k_enm_n := 0.05; v_k_enm_p := 0.35; v_k_enm_k := 0.75;
        ELSE
            v_k_enm_n := 0.25; v_k_enm_p := 0.50; v_k_enm_k := 0.80;
        END IF;

        v_enm_n := p_enmienda_kg_ha * (p_enmienda_n_pct / 100.0) * v_k_enm_n;
        v_enm_p2o5 := p_enmienda_kg_ha * (p_enmienda_p2o5_pct / 100.0) * v_k_enm_p;
        v_enm_k2o := p_enmienda_kg_ha * (p_enmienda_k2o_pct / 100.0) * v_k_enm_k;
    END IF;

    -- 6. Incremento de eficiencia por fraccionamiento
    IF p_es_fertirriego THEN
        v_delta_frac := 0.25;
    ELSIF p_num_aplicaciones <= 1 THEN
        v_delta_frac := 0.00;
    ELSIF p_num_aplicaciones = 2 THEN
        v_delta_frac := 0.12;
    ELSIF p_num_aplicaciones = 3 THEN
        v_delta_frac := 0.18;
    ELSE
        v_delta_frac := LEAST(0.24, 0.18 + (p_num_aplicaciones - 3) * 0.02);
    END IF;

    v_erf_n := LEAST(0.88, ROUND(v_erf_n_base + v_delta_frac, 3));
    v_erf_p := LEAST(0.88, ROUND(v_erf_p_base + (v_delta_frac * 0.5), 3));
    v_erf_k := LEAST(0.88, ROUND(v_erf_k_base + (v_delta_frac * 0.7), 3));

    -- 7. Déficit neto y dosis ajustada por ERF
    v_def_n := GREATEST(0, v_dem_n - (v_disp_n + v_min_n + v_enm_n));
    v_def_p := GREATEST(0, v_dem_p - (v_disp_p + v_min_p2o5 + v_enm_p2o5));
    v_def_k := GREATEST(0, v_dem_k - (v_disp_k + v_min_k2o + v_enm_k2o));

    RETURN QUERY
    SELECT 'N'::VARCHAR, ROUND(v_dem_n, 2), ROUND(v_disp_n, 2), ROUND(v_min_n, 2), ROUND(v_enm_n, 2),
           ROUND(v_def_n, 2), v_erf_n, ROUND(v_def_n / NULLIF(v_erf_n, 0), 2)
    UNION ALL
    SELECT 'P2O5'::VARCHAR, ROUND(v_dem_p, 2), ROUND(v_disp_p, 2), ROUND(v_min_p2o5, 2), ROUND(v_enm_p2o5, 2),
           ROUND(v_def_p, 2), v_erf_p, ROUND(v_def_p / NULLIF(v_erf_p, 0), 2)
    UNION ALL
    SELECT 'K2O'::VARCHAR, ROUND(v_dem_k, 2), ROUND(v_disp_k, 2), ROUND(v_min_k2o, 2), ROUND(v_enm_k2o, 2),
           ROUND(v_def_k, 2), v_erf_k, ROUND(v_def_k / NULLIF(v_erf_k, 0), 2);
END;
$$;
