CREATE OR REPLACE FUNCTION public.fn_calcular_nutriente_disponible_suelo(
    p_elemento VARCHAR,
    p_arena_pct NUMERIC,
    p_limo_pct NUMERIC,
    p_arcilla_pct NUMERIC,
    p_metodo_analitico VARCHAR,
    p_unidad_entrada VARCHAR,
    p_valor_entrada NUMERIC,
    p_profundidad_cm NUMERIC DEFAULT 20.0,
    p_densidad_aparente NUMERIC DEFAULT NULL
)
RETURNS TABLE (
    clase_textural VARCHAR,
    grupo_textural VARCHAR,
    densidad_aparente NUMERIC,
    ms_ton_ha NUMERIC,
    valor_ppm NUMERIC,
    kg_ha_bruto NUMERIC,
    factor_disponibilidad NUMERIC,
    kg_ha_disponible NUMERIC
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_clase VARCHAR;
    v_grupo VARCHAR;
    v_da NUMERIC;
    v_ms_ha NUMERIC;
    v_factor_ppm NUMERIC := 1.0;
    v_factor_disp NUMERIC := 1.0;
    v_valor_ppm NUMERIC;
    v_kg_bruto NUMERIC;
    v_kg_disp NUMERIC;
BEGIN
    -- 1. Clasificación textural USDA y densidad aparente base
    SELECT t.clase_textural, t.grupo_textural, t.densidad_aparente
    INTO v_clase, v_grupo, v_da
    FROM public.fn_clasificar_textura_usda(p_arena_pct, p_limo_pct, p_arcilla_pct) t;

    IF p_densidad_aparente IS NOT NULL AND p_densidad_aparente > 0 THEN
        v_da := p_densidad_aparente;
    END IF;

    -- 2. Masa de suelo por hectárea (profundidad en metros * 10,000 m2 * DA en t/m3)
    v_ms_ha := (p_profundidad_cm / 100.0) * 10000.0 * v_da;

    -- 3. Buscar regla más específica (grupo_textural exacto o 'TODOS')
    SELECT r.factor_a_ppm, r.factor_disponibilidad
    INTO v_factor_ppm, v_factor_disp
    FROM public.ref_relacion_disponibilidad_nutrientes r
    WHERE UPPER(r.elemento) = UPPER(p_elemento)
      AND r.metodo_analitico = p_metodo_analitico
      AND r.unidad_entrada = p_unidad_entrada
      AND r.grupo_textural IN (v_grupo, 'TODOS')
    ORDER BY CASE WHEN r.grupo_textural = v_grupo THEN 1 ELSE 2 END
    LIMIT 1;

    IF v_factor_ppm IS NULL THEN
        v_factor_ppm := 1.0;
        v_factor_disp := 1.0;
    END IF;

    -- 4. Conversión a ppm y kg/ha (1 ppm * 1 t/ha = 0.001 kg/ha -> con MS en t/ha: ppm * MS_ha * 0.001)
    v_valor_ppm := p_valor_entrada * v_factor_ppm;
    v_kg_bruto := v_valor_ppm * v_ms_ha * 0.001;
    v_kg_disp := v_kg_bruto * v_factor_disp;

    RETURN QUERY SELECT
        v_clase,
        v_grupo,
        v_da,
        ROUND(v_ms_ha, 2),
        ROUND(v_valor_ppm, 4),
        ROUND(v_kg_bruto, 2),
        v_factor_disp,
        ROUND(v_kg_disp, 2);
END;
$$;