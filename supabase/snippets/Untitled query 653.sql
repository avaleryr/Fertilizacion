CREATE OR REPLACE FUNCTION public.fn_generar_cronograma_fenologico(
    p_cultivo_id UUID,
    p_duracion_ciclo_dias INTEGER,
    p_dosis_n_kg_ha NUMERIC,
    p_dosis_p2o5_kg_ha NUMERIC,
    p_dosis_k2o_kg_ha NUMERIC,
    p_sistema_manejo VARCHAR DEFAULT 'CONVENCIONAL'
)
RETURNS TABLE (
    etapa VARCHAR,
    dds INTEGER,
    dia_estimado INTEGER,
    n_kg_ha NUMERIC,
    p2o5_kg_ha NUMERIC,
    k2o5_kg_ha NUMERIC,
    fuente_sugerida VARCHAR,
    justificacion TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_curva JSONB;
    v_max_dds NUMERIC;
    v_factor_escala NUMERIC;
BEGIN
    SELECT c.curva_fenologica_json
    INTO v_curva
    FROM public.ref_cultivos_necesidades c
    WHERE c.id = p_cultivo_id;

    IF v_curva IS NULL THEN
        RAISE EXCEPTION 'No se encontró curva fenológica para el cultivo %', p_cultivo_id;
    END IF;

    -- Obtiene el máximo DDS de referencia en la curva para escalar a la duración real del ciclo
    SELECT COALESCE(MAX((elem->>'dds')::NUMERIC), 100)
    INTO v_max_dds
    FROM jsonb_array_elements(v_curva) AS elem;

    IF v_max_dds <= 0 THEN
        v_max_dds := 100;
    END IF;

    v_factor_escala := p_duracion_ciclo_dias::NUMERIC / v_max_dds;

    RETURN QUERY
    SELECT
        (elem->>'etapa')::VARCHAR AS etapa,
        (elem->>'dds')::INTEGER AS dds,
        ROUND(((elem->>'dds')::NUMERIC * v_factor_escala))::INTEGER AS dia_estimado,
        ROUND(p_dosis_n_kg_ha * COALESCE((elem->'peso'->>'N')::NUMERIC, 0), 2) AS n_kg_ha,
        ROUND(p_dosis_p2o5_kg_ha * COALESCE((elem->'peso'->>'P2O5')::NUMERIC, 0), 2) AS p2o5_kg_ha,
        ROUND(p_dosis_k2o_kg_ha * COALESCE((elem->'peso'->>'K2O')::NUMERIC, 0), 2) AS k2o5_kg_ha,
        CASE
            WHEN p_sistema_manejo = 'CONVENCIONAL' THEN 'Fertilizante Mineral (fraccionado)'
            WHEN p_sistema_manejo = 'TRANSICION_AGROECOLOGICA' AND (elem->>'dds')::NUMERIC = 0 THEN 'Enmienda Orgánica + Fuente Mineral'
            WHEN p_sistema_manejo = 'TRANSICION_AGROECOLOGICA' THEN 'Mezcla Orgánico-Mineral + Bioinsumos'
            ELSE 'Enmienda Orgánica / Compost / Biofertilizante'
        END::VARCHAR AS fuente_sugerida,
        CASE
            WHEN (elem->>'dds')::NUMERIC = 0 THEN 'Establecimiento radicular y disponibilidad inicial de P y base.'
            WHEN COALESCE((elem->'peso'->>'N')::NUMERIC, 0) >= 0.35 THEN 'Pico de demanda vegetativa y absorción activa; fraccionar reduce lixiviación y volatilización.'
            ELSE 'Soporte reproductivo y llenado de órganos de cosecha con mayor eficiencia de uso.'
        END::TEXT AS justificacion
    FROM jsonb_array_elements(v_curva) AS elem
    ORDER BY (elem->>'dds')::NUMERIC ASC;
END;
$$;