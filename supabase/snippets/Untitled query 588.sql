ALTER TABLE public.ref_cultivos_necesidades
ADD COLUMN IF NOT EXISTS tipo_ciclo VARCHAR(15) NOT NULL DEFAULT 'CORTO',
ADD COLUMN IF NOT EXISTS duracion_ciclo_dias INTEGER NOT NULL DEFAULT 120,
ADD COLUMN IF NOT EXISTS frecuencia_cosecha VARCHAR(20) NOT NULL DEFAULT 'AL_CIERRE',
ADD COLUMN IF NOT EXISTS etiqueta_rendimiento VARCHAR(80) NOT NULL DEFAULT 't/ha (a cosecha)';

-- Ejemplos de ajuste para cultivos contrastantes
UPDATE public.ref_cultivos_necesidades
SET tipo_ciclo = 'CORTO', duracion_ciclo_dias = 115, frecuencia_cosecha = 'AL_CIERRE',
    rendimiento_referencia_t_ha = 5.5, etiqueta_rendimiento = 't/ha (a cosecha)'
WHERE especie ILIKE 'Maíz';

UPDATE public.ref_cultivos_necesidades
SET tipo_ciclo = 'CORTO', duracion_ciclo_dias = 100, frecuencia_cosecha = 'AL_CIERRE',
    rendimiento_referencia_t_ha = 25.0, etiqueta_rendimiento = 't/ha (a cosecha)'
WHERE especie ILIKE 'Tomate';

UPDATE public.ref_cultivos_necesidades
SET tipo_ciclo = 'LARGO', duracion_ciclo_dias = 365, frecuencia_cosecha = 'ANUAL',
    rendimiento_referencia_t_ha = 1.5, etiqueta_rendimiento = 't/ha/año (cosecha anual)'
WHERE especie ILIKE 'Café';

UPDATE public.ref_cultivos_necesidades
SET tipo_ciclo = 'LARGO', duracion_ciclo_dias = 365, frecuencia_cosecha = 'ANUAL',
    rendimiento_referencia_t_ha = 1.2, etiqueta_rendimiento = 't/ha/año (cosecha anual)'
WHERE especie ILIKE 'Cacao';

UPDATE public.ref_cultivos_necesidades
SET tipo_ciclo = 'LARGO', duracion_ciclo_dias = 365, frecuencia_cosecha = 'MENSUAL',
    rendimiento_referencia_t_ha = 20.0, etiqueta_rendimiento = 't/ha/año (cosecha mensual/quincenal)'
WHERE especie ILIKE 'Palma Aceitera';