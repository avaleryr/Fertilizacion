-- 1. Agregar columna de grupo base en ref_clases_texturales si aún no existe
ALTER TABLE public.ref_clases_texturales
ADD COLUMN IF NOT EXISTS grupo_textural VARCHAR(30);

-- 2. Cargar las 12 clases del triángulo textural USDA
INSERT INTO public.ref_clases_texturales (nombre_textura, grupo_textural, densidad_aparente_promedio)
VALUES
    ('Arenoso', 'Arenoso', 1.55),
    ('Franco-Arenoso', 'Arenoso', 1.45),
    ('Franco', 'Franco', 1.35),
    ('Franco-Limoso', 'Franco', 1.32),
    ('Limoso', 'Franco', 1.30),
    ('Franco-Arcillo-Arenoso', 'Arcilloso', 1.40),
    ('Franco-Arcilloso', 'Arcilloso', 1.30),
    ('Franco-Arcillo-Limoso', 'Arcilloso', 1.28),
    ('Arcillo-Arenoso', 'Arcilloso', 1.35),
    ('Arcillo-Limoso', 'Arcilloso', 1.25),
    ('Arcilloso', 'Arcilloso', 1.22)
ON CONFLICT (nombre_textura) DO UPDATE
SET
    grupo_textural = EXCLUDED.grupo_textural,
    densidad_aparente_promedio = EXCLUDED.densidad_aparente_promedio;

-- 3. Función del triángulo textural USDA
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
    IF ABS((p_arena + p_limo + p_arcilla) - 100) > 0.5 THEN
        RAISE EXCEPTION 'La suma de arena (%), limo (%) y arcilla (%) debe ser 100%%', p_arena, p_limo, p_arcilla;
    END IF;

    -- Fronteras del triángulo textural USDA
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
    ELSIF p_arcilla < 20 AND (p_arcilla + (2 * p_limo)) >= 30 AND p_arena <= 85 THEN
        v_clase := 'Franco-Arenoso';
    ELSIF (p_arcilla + (1.5 * p_limo)) < 15 THEN
        v_clase := 'Arenoso';
    ELSE
        v_clase := 'Franco-Arenoso';
    END IF;

    SELECT
        COALESCE(t.grupo_textural,
            CASE
                WHEN v_clase IN ('Arenoso', 'Franco-Arenoso') THEN 'Arenoso'
                WHEN v_clase IN ('Franco', 'Franco-Limoso', 'Limoso') THEN 'Franco'
                ELSE 'Arcilloso'
            END
        ),
        COALESCE(t.densidad_aparente_promedio, 1.35)
    INTO v_grupo, v_da
    FROM public.ref_clases_texturales t
    WHERE t.nombre_textura = v_clase
    LIMIT 1;

    RETURN QUERY SELECT v_clase, v_grupo, v_da;
END;
$$;