ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
    ADD COLUMN IF NOT EXISTS metodo_analitico VARCHAR(80),
    ADD COLUMN IF NOT EXISTS unidad_entrada VARCHAR(20),
    ADD COLUMN IF NOT EXISTS factor_a_ppm NUMERIC(10,4) DEFAULT 1.0000,
    ADD COLUMN IF NOT EXISTS factor_disponibilidad NUMERIC(6,4) DEFAULT 1.0000,
    ADD COLUMN IF NOT EXISTS regla_ajuste_quimico TEXT,
    ADD COLUMN IF NOT EXISTS observaciones TEXT;