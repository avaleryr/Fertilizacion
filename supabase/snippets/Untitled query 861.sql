-- 1. Agregar columna tipo_fraccion y etiqueta legible para UI
ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
ADD COLUMN IF NOT EXISTS tipo_fraccion VARCHAR(25) NOT NULL DEFAULT 'disponible',
ADD COLUMN IF NOT EXISTS etiqueta_ui VARCHAR(120);

ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
DROP CONSTRAINT IF EXISTS chk_tipo_fraccion_disp;

ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
ADD CONSTRAINT chk_tipo_fraccion_disp
CHECK (tipo_fraccion IN ('disponible', 'intercambiable', 'extractable', 'total'));

-- Actualizar índice único para permitir que un mismo método/unidad se registre como 'total' o 'disponible'
ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
DROP CONSTRAINT IF EXISTS uq_elemento_textura_metodo;

ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
ADD CONSTRAINT uq_elemento_textura_metodo_fraccion
UNIQUE (elemento, grupo_textural, metodo_analitico, unidad_entrada, tipo_fraccion);

-- 2. Ejemplos de reglas para diferenciar Total vs Disponible/Intercambiable
INSERT INTO public.ref_relacion_disponibilidad_nutrientes (
    elemento, grupo_textural, metodo_analitico, unidad_entrada, tipo_fraccion,
    factor_a_ppm, factor_disponibilidad, etiqueta_ui, observaciones
) VALUES
-- Fósforo total vs disponible
('P', 'TODOS', 'Digestion_Total', 'ppm', 'total', 1.0000, 0.0500, 'P Total (Digestión)', 'Solo una fracción muy baja (~5%) pasa a solución en el ciclo'),
('P', 'TODOS', 'Digestion_Total', 'pct', 'total', 10000.0000, 0.0500, 'P Total (%)', '1% = 10,000 ppm; fracción lábil ~5%'),
-- Nitrógeno total (Kjeldahl / Dumas) vs disponible (N-NO3 / N-NH4)
('N', 'TODOS', 'Kjeldahl_Total', 'pct', 'total', 10000.0000, 0.0300, 'N Total Kjeldahl (%)', 'Fracción mineralizable estimada en ciclo corto (~3%)'),
('N', 'TODOS', 'KCl_2M', 'ppm', 'disponible', 1.0000, 1.0000, 'N Mineral (NO3 + NH4)', 'Nitrógeno inorgánico directamente asimilable'),
-- Potasio total vs intercambiable
('K', 'TODOS', 'Digestion_Total', 'pct', 'total', 10000.0000, 0.0200, 'K Total (%)', 'Reserva estructural/no intercambiable; disponibilidad inmediata ~2%'),
-- Bases intercambiables (Ca, Mg)
('Ca', 'TODOS', 'AmAcetato_1M', 'cmol_kg', 'intercambiable', 200.4000, 0.9000, 'Ca Intercambiable (cmol/kg)', '1 cmol(+)/kg Ca = 200.4 ppm'),
('Mg', 'TODOS', 'AmAcetato_1M', 'cmol_kg', 'intercambiable', 121.5500, 0.9000, 'Mg Intercambiable (cmol/kg)', '1 cmol(+)/kg Mg = 121.55 ppm')
ON CONFLICT (elemento, grupo_textural, metodo_analitico, unidad_entrada, tipo_fraccion) DO NOTHING;