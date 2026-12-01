-- 1. Quitar restricción NOT NULL de metodo_extraccion (si no quieres depender de ella)
ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
ALTER COLUMN metodo_extraccion DROP NOT NULL;

-- 2. Copiar metodo_analitico hacia metodo_extraccion en filas existentes y asegurar UNIQUE
UPDATE public.ref_relacion_disponibilidad_nutrientes
SET metodo_extraccion = COALESCE(metodo_extraccion, metodo_analitico)
WHERE metodo_extraccion IS NULL;

ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
DROP CONSTRAINT IF EXISTS uq_elemento_textura_metodo;

ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
ADD CONSTRAINT uq_elemento_textura_metodo
UNIQUE (elemento, grupo_textural, metodo_analitico, unidad_entrada);