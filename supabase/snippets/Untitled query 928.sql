ALTER TABLE public.ref_relacion_disponibilidad_nutrientes
ADD CONSTRAINT uq_elemento_textura_metodo
UNIQUE (elemento, grupo_textural, metodo_analitico, unidad_entrada);