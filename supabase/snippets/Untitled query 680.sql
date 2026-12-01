-- 1. Función PL/pgSQL para determinar clase textural USDA y grupo base
CREATE OR REPLACE FUNCTION public.fn_clasificar_textura_usda(
    p_arena NUMERIC,
    p_limo NUMERIC,
    p_arcilla NUMERIC
)
RETURNS TABLE (
    clase_textural VARCHAR,
    grupo_textural VARCHAR,
    densidad_aparente NUMERIC
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_clase VARCHAR;
    v_grupo VARCHAR;
    v_da NUMERIC;
BEGIN
    -- Validación básica de suma cercana a 100%
    IF ABS((p_arena + p_limo + p_arcilla) - 100) > 0.5 THEN
        RAISE EXCEPTION 'La suma de arena (%), limo (%) y arcilla (%) debe ser 100%%', p_arena, p_limo, p_arcilla;
    END IF;

    -- Reglas del triángulo textural USDA (orden de evaluación de más específico a general)
    IF p_arcilla >= 40 AND p_limo < 40 AND p_arena <= 45 THEN
        v_clase := 'Arcilloso';
    ELSIF p_arcilla >= 40 AND p_limo >= 40 THEN
        v_clase := 'Arcillo-Limoso';
    ELSIF p_arcilla >= 35 AND p_arena >= 45 THEN
        v_clase := 'Arcillo-Arenoso';
    ELSIF p_arcilla >= 27 AND p_arcilla < 40 AND p_arena > 20 AND p_arena <= 45 THEN
        v_clase := 'Franco-Arcilloso';
    ELSIF p_arcilla >= 27 AND p_arcilla < 40 AND p_arena <= 20 THEN
        v_clase := 'Franco-Arcillo-Limoso';
    ELSIF p_arcilla >= 20 AND p_arcilla < 35 AND p_limo < 28 AND p_arena > 45 THEN
        v_clase := 'Franco-Arcillo-Arenoso';
    ELSIF p_arcilla >= 7 AND p_arcilla < 27 AND p_limo >= 28 AND p_limo < 50 AND p_arena <= 52 THEN
        v_clase := 'Franco';
    ELSIF p_limo >= 50 AND p_arcilla >= 12 AND p_arcilla < 27 THEN
        v_clase := 'Franco-Limoso';
    ELSIF p_limo >= 80 AND p_arcilla < 12 THEN
        v_clase := 'Limoso';
    ELSIF p_arcilla < 20 AND p_arcilla + (2 * p_limo) >= 30 AND p_arena <= 85 THEN
        v_clase := 'Franco-Arenoso';
    ELSIF p_arcilla + (1.5 * p_limo) < 15 THEN
        v_clase := 'Arenoso';
    ELSE
        v_clase := 'Franco-Arenoso';
    END IF;

    -- Agrupación para matriz ERF y mineralización
    IF v_clase IN ('Arenoso', 'Franco-Arenoso') THEN
        v_grupo := 'Arenoso';
    ELSIF v_clase IN ('Arcilloso', 'Arcillo-Limoso', 'Arcillo-Arenoso', 'Franco-Arcilloso', 'Franco-Arcillo-Limoso') THEN
        v_grupo := 'Arcilloso';
    ELSE
        v_grupo := 'Franco';
    END IF;

    -- Busca densidad aparente en tabla de referencia o usa estimación por defecto
    SELECT COALESCE(t.densidad_aparente_promedio,
        CASE v_grupo
            WHEN 'Arenoso' THEN 1.50
            WHEN 'Franco' THEN 1.35
            ELSE 1.25
        END)
    INTO v_da
    FROM public.ref_clases_texturales t
    WHERE t.nombre_textura = v_clase
    LIMIT 1;

    IF v_da IS NULL THEN
        v_da := CASE v_grupo
            WHEN 'Arenoso' THEN 1.50
            WHEN 'Franco' THEN 1.35
            ELSE 1.25
        END;
    END IF;

    RETURN QUERY SELECT v_clase, v_grupo, v_da;
END;
$$;

-- 2. Tabla de relaciones: Nutriente disponible vs. total según textura y método analítico
CREATE TABLE IF NOT EXISTS public.ref_relacion_disponibilidad_nutrientes (
    id SERIAL PRIMARY KEY,
    elemento VARCHAR(20) NOT NULL, -- 'N', 'P', 'K', 'S', 'Ca', 'Mg', 'Zn', 'B', etc.
    grupo_textural VARCHAR(20) NOT NULL, -- 'Arenoso', 'Franco', 'Arcilloso', 'TODOS'
    metodo_extraccion VARCHAR(80) NOT NULL, -- Ej: 'Olsen', 'Bray II', 'Mehlich-3', 'KCl_1M', 'Total_Digest'
    factor_conversion_a_util NUMERIC(6,4) NOT NULL, -- Factor para llevar el dato de laboratorio a fracción aprovechable/disponible
    unidad_entrada VARCHAR(20) NOT NULL, -- 'ppm', 'meq/100g', '%'
    observaciones TEXT
);