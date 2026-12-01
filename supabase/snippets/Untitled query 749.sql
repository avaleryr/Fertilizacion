ALTER TABLE public.ref_clases_texturales
ADD COLUMN IF NOT EXISTS grupo_textural VARCHAR(30);

-- Actualizar y completar las clases del triángulo USDA con rangos envolventes de referencia
INSERT INTO public.ref_clases_texturales (
    nombre_textura, grupo_textural,
    min_arena, max_arena, min_limo, max_limo, min_arcilla, max_arcilla,
    densidad_aparente_promedio
)
VALUES
    ('Arenoso',               'Arenoso',   85.00, 100.00,  0.00,  15.00,  0.00,  10.00, 1.55),
    ('Franco-Arenoso',        'Arenoso',   43.00,  85.00,  0.00,  50.00,  0.00,  20.00, 1.45),
    ('Franco',                'Franco',    23.00,  52.00, 28.00,  50.00,  7.00,  27.00, 1.35),
    ('Franco-Limoso',         'Franco',     0.00,  50.00, 50.00,  88.00,  0.00,  27.00, 1.32),
    ('Limoso',                'Franco',     0.00,  20.00, 80.00, 100.00,  0.00,  12.00, 1.30),
    ('Franco-Arcillo-Arenoso','Arcilloso', 45.00,  80.00,  0.00,  28.00, 20.00,  35.00, 1.40),
    ('Franco-Arcilloso',      'Arcilloso', 20.00,  45.00, 15.00,  53.00, 27.00,  40.00, 1.30),
    ('Franco-Arcillo-Limoso', 'Arcilloso',  0.00,  20.00, 40.00,  73.00, 27.00,  40.00, 1.28),
    ('Arcillo-Arenoso',       'Arcilloso', 45.00,  65.00,  0.00,  20.00, 35.00,  55.00, 1.35),
    ('Arcillo-Limoso',        'Arcilloso',  0.00,  20.00, 40.00,  60.00, 40.00,  60.00, 1.25),
    ('Arcilloso',             'Arcilloso',  0.00,  45.00,  0.00,  40.00, 40.00, 100.00, 1.22)
ON CONFLICT (nombre_textura) DO UPDATE
SET
    grupo_textural = EXCLUDED.grupo_textural,
    min_arena = EXCLUDED.min_arena,
    max_arena = EXCLUDED.max_arena,
    min_limo = EXCLUDED.min_limo,
    max_limo = EXCLUDED.max_limo,
    min_arcilla = EXCLUDED.min_arcilla,
    max_arcilla = EXCLUDED.max_arcilla,
    densidad_aparente_promedio = EXCLUDED.densidad_aparente_promedio;