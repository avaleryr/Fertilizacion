-- =====================================================================
-- 1. EXTENSIONES Y CONFIGURACIÓN INICIAL
-- =====================================================================
-- Asegurar soporte para UUIDs y funciones matemáticas si es necesario
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =====================================================================
-- 2. TABLA DE REGLAS DE TEXTURA USDA (Triángulo Textural)
-- =====================================================================
-- Permite validar y almacenar rangos o reglas para asignar el nombre textural.
-- (Idealmente se procesa con una función PL/pgSQL auxiliar).
CREATE TABLE ref_clases_texturales (
    id SERIAL PRIMARY KEY,
    nombre_textura VARCHAR(50) UNIQUE NOT NULL, -- Ej: 'Franco', 'Franco-Arcillo-Arenoso', 'Arenoso'
    min_arena NUMERIC(5,2), max_arena NUMERIC(5,2),
    min_limo NUMERIC(5,2), max_limo NUMERIC(5,2),
    min_arcilla NUMERIC(5,2), max_arcilla NUMERIC(5,2),
    densidad_aparente_promedio NUMERIC(4,2) DEFAULT 1.35 -- t/m3 por defecto
);

-- Datos semilla iniciales para clases texturales principales
INSERT INTO ref_clases_texturales (nombre_textura, min_arena, max_arena, min_limo, max_limo, min_arcilla, max_arcilla, densidad_aparente_promedio) 
VALUES 
('Arenoso', 70.00, 100.00, 0.00, 30.00, 0.00, 15.00, 1.55),
('Franco-Arenoso', 43.00, 85.00, 0.00, 50.00, 0.00, 20.00, 1.45),
('Franco', 23.00, 52.00, 28.00, 50.00, 7.00, 27.00, 1.35),
('Franco-Arcilloso', 20.00, 45.00, 15.00, 53.00, 27.00, 40.00, 1.30),
('Arcilloso', 0.00, 45.00, 0.00, 40.00, 40.00, 100.00, 1.25);


-- =====================================================================
-- 3. CATÁLOGO CIENTÍFICO DE CULTIVOS Y EXTRACCIONES
-- =====================================================================
CREATE TABLE ref_cultivos_necesidades (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    especie VARCHAR(100) NOT NULL, -- Ej: 'Zea mays', 'Solanum tuberosum'
    variedad VARCHAR(100),
    rendimiento_referencia_t_ha NUMERIC(6,2) NOT NULL,
    -- Extracción total en kg de nutriente por tonelada de rendimiento esperado (kg/t)
    extraccion_n_kg_t NUMERIC(5,2) NOT NULL,
    extraccion_p2o5_kg_t NUMERIC(5,2) NOT NULL,
    extraccion_k2o_kg_t NUMERIC(5,2) NOT NULL,
    extraccion_s_kg_t NUMERIC(5,2) NOT NULL,
    -- Estructura de distribución fenológica en JSONB (ej. Fases vegetativa, floración, llenado)
    curva_fenologica_json JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Datos semilla: Maíz de alto rendimiento
INSERT INTO ref_cultivos_necesidades (especie, variedad, rendimiento_referencia_t_ha, extraccion_n_kg_t, extraccion_p2o5_kg_t, extraccion_k2o_kg_t, extraccion_s_kg_t, curva_fenologica_json)
VALUES (
    'Zea mays',
    'Híbrido de Alto Rendimiento',
    10.00,
    20.00, -- 20 kg N por tonelada (Total 200 kg N/ha para 10 t)
    8.50,  -- 8.5 kg P2O5 por tonelada
    22.00, -- 22 kg K2O por tonelada
    3.00,  -- 3 kg S por tonelada
    '[
      {"etapa": "Siembra / Establecimiento", "dds": 0, "peso": {"N": 0.10, "P2O5": 0.40, "K2O": 0.15, "S": 0.15}},
      {"etapa": "V6 - Crecimiento Vegetativo Rápido", "dds": 30, "peso": {"N": 0.40, "P2O5": 0.40, "K2O": 0.45, "S": 0.45}},
      {"etapa": "R1 - Floración / Polinización", "dds": 65, "peso": {"N": 0.35, "P2O5": 0.15, "K2O": 0.30, "S": 0.30}},
      {"etapa": "R3/R4 - Llenado de Granos", "dds": 90, "peso": {"N": 0.15, "P2O5": 0.05, "K2O": 0.10, "S": 0.10}}
    ]'::jsonb
);


-- =====================================================================
-- 4. MATRIZ DE EFICIENCIA DE RECUPERACIÓN (ERF) Y MINERALIZACIÓN
-- =====================================================================
-- Relaciona textura y materia orgánica con el comportamiento del suelo
CREATE TABLE ref_matriz_suelo_erf (
    id SERIAL PRIMARY KEY,
    grupo_textural VARCHAR(50) NOT NULL, -- 'Arenoso', 'Franco', 'Arcilloso'
    nivel_mo VARCHAR(20) NOT NULL,       -- 'CRITICO' (<1.5%), 'MEDIO' (1.5-3%), 'OPTIMO' (>3%)
    erf_n_base NUMERIC(4,3) NOT NULL,    -- Eficiencia base Nitrógeno (ej. 0.50 = 50%)
    erf_p_base NUMERIC(4,3) NOT NULL,    -- Eficiencia base Fósforo
    erf_k_base NUMERIC(4,3) NOT NULL,    -- Eficiencia base Potasio
    tasa_mineralizacion_anual NUMERIC(4,3) NOT NULL -- Fracción de N liberado de la MO al año
);

-- Datos semilla para la matriz ERF
INSERT INTO ref_matriz_suelo_erf (grupo_textural, nivel_mo, erf_n_base, erf_p_base, erf_k_base, tasa_mineralizacion_anual) VALUES
('Arenoso', 'CRITICO', 0.40, 0.20, 0.60, 0.035),
('Arenoso', 'MEDIO',   0.48, 0.22, 0.65, 0.030),
('Arenoso', 'OPTIMO',  0.55, 0.25, 0.70, 0.025),
('Franco',  'CRITICO', 0.52, 0.25, 0.70, 0.025),
('Franco',  'MEDIO',   0.60, 0.28, 0.75, 0.020),
('Franco',  'OPTIMO',  0.68, 0.32, 0.80, 0.018),
('Arcilloso','CRITICO', 0.48, 0.18, 0.65, 0.015),
('Arcilloso','MEDIO',   0.56, 0.22, 0.70, 0.012),
('Arcilloso','OPTIMO',  0.64, 0.25, 0.75, 0.010);


-- =====================================================================
-- 5. CATÁLOGO DE FERTILIZANTES COMERCIALES, ENMIENDAS Y BIOINSUMOS
-- =====================================================================
CREATE TABLE ref_catalogo_fertilizantes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nombre_comercial VARCHAR(150) NOT NULL,
    tipo_fuente VARCHAR(50) NOT NULL, -- 'MINERAL', 'ORGANICA', 'ORGANO_MINERAL', 'BIOFERTILIZANTE'
    estado_fisico VARCHAR(20) NOT NULL, -- 'SOLIDO', 'LIQUIDO'
    -- Riqueza o porcentaje garantizado de nutrientes (0 a 100%)
    riqueza_n_pct NUMERIC(5,2) DEFAULT 0.00,
    riqueza_p2o5_pct NUMERIC(5,2) DEFAULT 0.00,
    riqueza_k2o_pct NUMERIC(5,2) DEFAULT 0.00,
    riqueza_s_pct NUMERIC(5,2) DEFAULT 0.00,
    riqueza_cao_pct NUMERIC(5,2) DEFAULT 0.00,
    riqueza_mgo_pct NUMERIC(5,2) DEFAULT 0.00,
    -- Propiedades orgánicas / biológicas adicionales
    relacion_cn NUMERIC(5,2) DEFAULT NULL, -- Clave para calcular mineralización en enmiendas
    humedad_pct NUMERIC(5,2) DEFAULT 0.00,
    observaciones_agronomicas TEXT
);

-- Datos semilla: Fertilizantes sintéticos comunes y enmiendas orgánicas regenerativas
INSERT INTO ref_catalogo_fertilizantes (nombre_comercial, tipo_fuente, estado_fisico, riqueza_n_pct, riqueza_p2o5_pct, riqueza_k2o_pct, riqueza_s_pct, relacion_cn, observaciones_agronomicas) VALUES
('Urea Granulada (46% N)', 'MINERAL', 'SOLIDO', 46.00, 0.00, 0.00, 0.00, NULL, 'Alta concentración de N, riesgo de volatilización si no se incorpora.'),
('Fosfato Diamónico - DAP (18-46-0)', 'MINERAL', 'SOLIDO', 18.00, 46.00, 0.00, 0.00, NULL, 'Excelente fuente de P de alta solubilidad inicial con efecto acidificante moderado.'),
('Cloruro de Potasio - MOP (0-0-60)', 'MINERAL', 'SOLIDO', 0.00, 0.00, 60.00, 0.00, NULL, 'Fuente estándar de potasio, precaución en suelos salinos o cultivos sensibles al cloro.'),
('Compost Maduro Estabilizado', 'ORGANICA', 'SOLIDO', 1.50, 1.00, 1.20, 0.40, 14.00, 'Aporta microbiología nativa y mejora la retención de humedad y CIC a mediano plazo.'),
('Humus de Lombriz Sólido', 'ORGANICA', 'SOLIDO', 2.00, 1.50, 1.50, 0.50, 12.00, 'Alto contenido de ácidos húmicos y fúlvicos, excelente bioestimulante radicular.');