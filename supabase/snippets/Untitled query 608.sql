-- Solo si existía "metodo_extraccion":
UPDATE public.ref_relacion_disponibilidad_nutrientes
SET metodo_analitico = COALESCE(metodo_analitico, metodo_extraccion, 'NO_ESPECIFICADO'),
    unidad_entrada   = COALESCE(unidad_entrada, 'ppm');

ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
    ALTER COLUMN metodo_analitico SET NOT NULL,
    ALTER COLUMN unidad_entrada SET NOT NULL;