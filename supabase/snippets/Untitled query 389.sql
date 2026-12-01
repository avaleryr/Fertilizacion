-- 1. Catálogo de los 5 escenarios y su aplicabilidad según tipo_ciclo ('CORTO' / 'LARGO')
CREATE TABLE IF NOT EXISTS public.ref_escenarios_fertilizacion (
    codigo VARCHAR(40) PRIMARY KEY,
    numero_escenario SMALLINT NOT NULL UNIQUE CHECK (numero_escenario BETWEEN 1 AND 5),
    titulo VARCHAR(120) NOT NULL,
    descripcion TEXT NOT NULL,
    aplica_ciclo_corto BOOLEAN NOT NULL DEFAULT TRUE,
    aplica_ciclo_largo BOOLEAN NOT NULL DEFAULT TRUE,
    usa_suelo BOOLEAN NOT NULL DEFAULT FALSE,
    usa_fraccionamiento BOOLEAN NOT NULL DEFAULT FALSE,
    usa_mo_bioles BOOLEAN NOT NULL DEFAULT FALSE,
    bono_eficiencia_fracc NUMERIC(5, 4) NOT NULL DEFAULT 0.0000,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

INSERT INTO public.ref_escenarios_fertilizacion (
    codigo, numero_escenario, titulo, descripcion,
    aplica_ciclo_corto, aplica_ciclo_largo,
    usa_suelo, usa_fraccionamiento, usa_mo_bioles, bono_eficiencia_fracc
) VALUES
(
    'ESC_1_DEMANDA_SIN_FRACC', 1,
    '1. Demanda cultivo sin fraccionamiento',
    'Calcula según extracción del cultivo sin descontar suelo y en una sola aplicación (referencia base). No aplica en ciclo largo.',
    TRUE, FALSE, FALSE, FALSE, FALSE, 0.0000
),
(
    'ESC_2_SUELO_SIN_FRACC', 2,
    '2. Demanda + suelo sin fraccionamiento',
    'Descuenta aportes del suelo pero mantiene aplicación única sin fraccionamiento. No aplica en ciclo largo.',
    TRUE, FALSE, TRUE, FALSE, FALSE, 0.0000
),
(
    'ESC_3_DEMANDA_CON_FRACC', 3,
    '3. Demanda cultivo con fraccionamiento',
    'Parte de la demanda del cultivo (sin descontar suelo) con fraccionamiento para reducir pérdidas y ahorrar fertilizante.',
    TRUE, TRUE, FALSE, TRUE, FALSE, 0.1500
),
(
    'ESC_4_SUELO_CON_FRACC', 4,
    '4. Demanda + suelo con fraccionamiento',
    'Combina el balance con el suelo y el fraccionamiento con reducción de pérdidas.',
    TRUE, TRUE, TRUE, TRUE, FALSE, 0.1800
),
(
    'ESC_5_SUELO_FRACC_MO_BIOLES', 5,
    '5. Suelo + fraccionamiento + MO y bioles',
    'Integra balance de suelo, fraccionamiento, MO (retención/efecto buffer acotado) y bioles (activación microbiana/raíz/solubilización), con proyección a mediano/largo plazo.',
    TRUE, TRUE, TRUE, TRUE, TRUE, 0.2200
)
ON CONFLICT (codigo) DO UPDATE SET
    titulo = EXCLUDED.titulo,
    descripcion = EXCLUDED.descripcion,
    aplica_ciclo_corto = EXCLUDED.aplica_ciclo_corto,
    aplica_ciclo_largo = EXCLUDED.aplica_ciclo_largo,
    usa_suelo = EXCLUDED.usa_suelo,
    usa_fraccionamiento = EXCLUDED.usa_fraccionamiento,
    usa_mo_bioles = EXCLUDED.usa_mo_bioles,
    bono_eficiencia_fracc = EXCLUDED.bono_eficiencia_fracc;


-- 2. Tabla de referencia para MO (t/ha), Biol (L/ha) y reducción adicional en Escenario 5
CREATE TABLE IF NOT EXISTS public.ref_manejo_mo_bioles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tipo_ciclo VARCHAR(15) NOT NULL CHECK (tipo_ciclo IN ('CORTO', 'LARGO')),
    grupo_textural VARCHAR(20) NOT NULL, -- 'GRUESO', 'MEDIO', 'FINO'
    nivel_mo VARCHAR(15) NOT NULL CHECK (nivel_mo IN ('BAJO', 'MEDIO', 'ALTO')),
    mo_sugerida_t_ha NUMERIC(6, 2) NOT NULL CHECK (mo_sugerida_t_ha >= 0),
    mo_maxima_t_ha NUMERIC(6, 2) NOT NULL CHECK (mo_maxima_t_ha >= mo_sugerida_t_ha),
    biol_sugerido_l_ha NUMERIC(6, 2) NOT NULL CHECK (biol_sugerido_l_ha >= 0),
    reduccion_adicional_pct NUMERIC(5, 2) NOT NULL CHECK (reduccion_adicional_pct BETWEEN 0 AND 40),
    reduccion_mediano_plazo_pct NUMERIC(5, 2) NOT NULL CHECK (reduccion_mediano_plazo_pct BETWEEN 0 AND 60),
    observaciones TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uq_mo_bioles_perfil UNIQUE (tipo_ciclo, grupo_textural, nivel_mo)
);

INSERT INTO public.ref_manejo_mo_bioles (
    tipo_ciclo, grupo_textural, nivel_mo,
    mo_sugerida_t_ha, mo_maxima_t_ha, biol_sugerido_l_ha,
    reduccion_adicional_pct, reduccion_mediano_plazo_pct, observaciones
) VALUES
-- CICLO CORTO (por ciclo)
('CORTO', 'GRUESO', 'BAJO',  4.50, 6.00, 40.00, 22.00, 32.00, 'Prioridad en retención de agua y cationes; evita lavado en suelos arenosos/gruesos'),
('CORTO', 'GRUESO', 'MEDIO', 3.00, 4.00, 30.00, 18.00, 28.00, 'Mantenimiento de retención y sincronización con biol'),
('CORTO', 'GRUESO', 'ALTO',  1.50, 2.50, 20.00, 14.00, 22.00, 'Reposición ligera y activación biológica'),

('CORTO', 'MEDIO',  'BAJO',  3.50, 5.00, 40.00, 20.00, 30.00, 'Mejora de estructura, CIC y mineralización asistida por biol'),
('CORTO', 'MEDIO',  'MEDIO', 2.00, 3.00, 30.00, 16.00, 25.00, 'Mantenimiento de buffer y eficiencia radicelar'),
('CORTO', 'MEDIO',  'ALTO',  1.00, 2.00, 20.00, 12.00, 20.00, 'Reposición moderada; suelo con buena base orgánica'),

('CORTO', 'FINO',   'BAJO',  3.00, 4.00, 40.00, 18.00, 28.00, 'Apoyo a agregación y quelación de P sin saturar poros'),
('CORTO', 'FINO',   'MEDIO', 2.00, 3.00, 30.00, 15.00, 24.00, 'Mantenimiento de agregación y actividad microbiana'),
('CORTO', 'FINO',   'ALTO',  1.00, 1.50, 20.00, 11.00, 18.00, 'Tope bajo por ciclo para evitar exceso de humedad/compactación'),

-- CICLO LARGO (anual / por horizonte productivo)
('LARGO', 'GRUESO', 'BAJO',  6.00, 8.00, 60.00, 25.00, 40.00, 'Programa anual de recuperación de buffer, CIC y biología en perennes'),
('LARGO', 'GRUESO', 'MEDIO', 4.00, 5.00, 45.00, 20.00, 35.00, 'Sostenimiento anual y reducción progresiva de pérdidas'),
('LARGO', 'GRUESO', 'ALTO',  2.00, 3.00, 30.00, 15.00, 28.00, 'Reposición anual moderada con monitoreo de extracción'),

('LARGO', 'MEDIO',  'BAJO',  4.50, 6.00, 60.00, 22.00, 38.00, 'Consolidación de estructura y mineralización progresiva con bioles'),
('LARGO', 'MEDIO',  'MEDIO', 3.00, 4.00, 45.00, 18.00, 32.00, 'Mantenimiento anual y eficiencia del sistema radical'),
('LARGO', 'MEDIO',  'ALTO',  1.50, 3.00, 30.00, 14.00, 25.00, 'Reposición anual controlada; sostener aporte biológico'),

('LARGO', 'FINO',   'BAJO',  4.00, 5.00, 60.00, 20.00, 35.00, 'Mejora de estructura, drenaje/aireación y solubilización rizosférica'),
('LARGO', 'FINO',   'MEDIO', 2.50, 3.50, 45.00, 16.00, 30.00, 'Mantenimiento anual con dosis acotadas para no exceder escala'),
('LARGO', 'FINO',   'ALTO',  1.50, 2.50, 30.00, 12.00, 22.00, 'Tope anual conservador con seguimiento de balance nutricional')
ON CONFLICT (tipo_ciclo, grupo_textural, nivel_mo) DO UPDATE SET
    mo_sugerida_t_ha = EXCLUDED.mo_sugerida_t_ha,
    mo_maxima_t_ha = EXCLUDED.mo_maxima_t_ha,
    biol_sugerido_l_ha = EXCLUDED.biol_sugerido_l_ha,
    reduccion_adicional_pct = EXCLUDED.reduccion_adicional_pct,
    reduccion_mediano_plazo_pct = EXCLUDED.reduccion_mediano_plazo_pct,
    observaciones = EXCLUDED.observaciones;