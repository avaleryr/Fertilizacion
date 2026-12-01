-- =====================================================================
-- TABLA DE RELACIÓN: NUTRIENTE DISPONIBLE VS. TOTAL / EXTRACCIÓN
-- =====================================================================
-- Estandariza cómo se interpreta un resultado de laboratorio según:
--   1. elemento ('N', 'P', 'K', 'Ca', 'Mg', 'S', 'Zn', 'B', 'Fe', 'Mn', 'Cu')
--   2. grupo_textural ('Arenoso', 'Franco', 'Arcilloso', 'TODOS')
--   3. metodo_analitico (ej. 'Olsen', 'Bray_I', 'Bray_II', 'Mehlich_3', 'AmAcetato_1M', 'KCl_1M', 'Kjeldahl_Total', 'Dumas')
--   4. unidad_entrada ('ppm', 'mg_kg', 'cmol_kg', 'meq_100g', 'pct')

CREATE TABLE IF NOT EXISTS public.ref_relacion_disponibilidad_nutrientes (
    id SERIAL PRIMARY KEY,
    elemento VARCHAR(20) NOT NULL,
    grupo_textural VARCHAR(20) NOT NULL DEFAULT 'TODOS',
    metodo_analitico VARCHAR(80) NOT NULL,
    unidad_entrada VARCHAR(20) NOT NULL,
    -- Factor para convertir de unidad_entrada a ppm (mg/kg) si aplica:
    -- Ej: 1 cmol(+)/kg de K (39.1 g/mol) = 391 ppm; Ca (40.08/2 = 20.04) = 200.8 ppm; Mg (24.31/2 = 12.15) = 121.5 ppm
    factor_a_ppm NUMERIC(10,4) NOT NULL DEFAULT 1.0000,
    -- Relación entre el valor reportado (total o extraído) y la fracción disponible para el cultivo (0.0000 a 1.5000)
    -- Ej: si el laboratorio reporta "total" o un extractante fuerte, factor_disponible < 1 ajusta lo realmente disponible;
    -- si ya es extracto disponible calibrado, puede ser cercano a 1.00 o modulable por textura/pH.
    factor_disponibilidad NUMERIC(6,4) NOT NULL DEFAULT 1.0000,
    -- Factor opcional de ajuste por condición química (ej. pH o CIC) en formato JSONB o texto de regla
    regla_ajuste_quimico TEXT,
    observaciones TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT chk_grupo_textural_disp CHECK (grupo_textural IN ('Arenoso', 'Franco', 'Arcilloso', 'TODOS')),
    CONSTRAINT chk_factor_disp_positivo CHECK (factor_disponibilidad > 0),
    CONSTRAINT uq_elemento_textura_metodo UNIQUE (elemento, grupo_textural, metodo_analitico, unidad_entrada)
);

-- Datos semilla iniciales (ajustables según calibración local de laboratorio)
INSERT INTO public.ref_relacion_disponibilidad_nutrientes (
    elemento, grupo_textural, metodo_analitico, unidad_entrada,
    factor_a_ppm, factor_disponibilidad, regla_ajuste_quimico, observaciones
) VALUES
-- Fósforo (P)
('P', 'Arenoso',   'Olsen',       'ppm', 1.0000, 0.9000, 'Ajustar si pH > 7.8 por precipitación cálcica', 'Olsen funciona mejor en suelos neutros/alcalinos; en arenas con bajo P disponible'),
('P', 'Franco',    'Olsen',       'ppm', 1.0000, 1.0000, NULL, 'Referencia estándar de P disponible en suelos neutros/alcalinos'),
('P', 'Arcilloso', 'Olsen',       'ppm', 1.0000, 0.7500, 'Penalizar si pH < 5.5 por fijación Fe/Al', 'En arcillas con alta fijación, parte del P extraído se re-fija rápido'),
('P', 'Arenoso',   'Bray_I',      'ppm', 1.0000, 1.0000, 'Penalizar si pH > 7.2', 'Adecuado en suelos ácidos a ligeramente neutros'),
('P', 'Arcilloso', 'Bray_II',     'ppm', 1.0000, 0.7000, 'Penalizar si pH < 5.5', 'Extractante más fuerte; suele sobreestimar fracción lábil inmediata en suelos muy fijadores'),

-- Potasio (K)
('K', 'Arenoso',   'AmAcetato_1M','cmol_kg', 391.0000, 0.8500, 'Considerar lixiviación en CIC < 6 cmol/kg', '1 cmol(+)/kg de K = 391 ppm'),
('K', 'Franco',    'AmAcetato_1M','cmol_kg', 391.0000, 0.9500, NULL, 'Alta disponibilidad del K intercambiable'),
('K', 'Arcilloso', 'AmAcetato_1M','cmol_kg', 391.0000, 0.8000, 'Posible fijación interlamelar si hay arcillas 2:1', 'Parte del K puede quedar retenido en entrecapas'),
('K', 'TODOS',     'AmAcetato_1M','ppm',     1.0000, 0.9000, NULL, 'Entrada directa en ppm por acetato de amonio'),

-- Nitrógeno (N) - Ejemplos de nitrato/amonio disponible vs. N total
('N', 'TODOS',     'N_Mineral_NO3_NH4', 'ppm', 1.0000, 1.0000, NULL, 'Nitrógeno inorgánico disponible directo en muestra'),
('N', 'Arenoso',   'Kjeldahl_Total',    'pct', 10000.0000, 0.0300, 'Multiplicar por fracción mineralizable del ciclo', 'N total (%) no es disponible de inmediato; se modela vía mineralización'),
('N', 'Franco',    'Kjeldahl_Total',    'pct', 10000.0000, 0.0200, 'Multiplicar por fracción mineralizable del ciclo', 'N total (%) convertido a ppm (1% = 10,000 ppm) como referencia'),
('N', 'Arcilloso', 'Kjeldahl_Total',    'pct', 10000.0000, 0.0120, 'Multiplicar por fracción mineralizable del ciclo', 'Menor tasa relativa de liberación por protección física'),

-- Calcio (Ca) y Magnesio (Mg) intercambiables
('Ca', 'TODOS',    'AmAcetato_1M','cmol_kg', 200.8000, 0.9500, NULL, '1 cmol(+)/kg de Ca ≈ 200.8 ppm'),
('Mg', 'TODOS',    'AmAcetato_1M','cmol_kg', 121.5000, 0.9500, NULL, '1 cmol(+)/kg de Mg ≈ 121.5 ppm'),

-- Azufre (S)
('S', 'Arenoso',   'Fosfato_Monocalcico', 'ppm', 1.0000, 0.8000, 'Riesgo de lavado de SO4-2 en lluvias intensas', 'Sulfato soluble/extraíble disponible'),
('S', 'Franco',    'Fosfato_Monocalcico', 'ppm', 1.0000, 0.9000, NULL, 'Disponibilidad moderada-alta')
ON CONFLICT (elemento, grupo_textural, metodo_analitico, unidad_entrada) DO UPDATE
SET
    factor_a_ppm = EXCLUDED.factor_a_ppm,
    factor_disponibilidad = EXCLUDED.factor_disponibilidad,
    regla_ajuste_quimico = EXCLUDED.regla_ajuste_quimico,
    observaciones = EXCLUDED.observaciones;