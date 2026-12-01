import json
import os
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

CULTIVOS_BASE = [
    ("Acelga", None, 150, 120, 200, 6.0, 7.5, "HORTALIZA"),
    ("Aguacate", None, 350, 350, 500, 5.5, 7.0, "FRUTAL"),
    ("Ají", None, 110, 120, 120, 6.0, 7.0, "HORTALIZA"),
    ("Ajo", None, 120, 80, 120, 5.8, 7.0, "HORTALIZA"),
    ("Ajonjolí", None, 75, 75, 75, 5.5, 6.5, "OLEAGINOSA"),
    ("Cebolla", None, 120, 80, 120, 5.8, 7.0, "HORTALIZA"),
    ("Alcachofa", None, 200, 150, 120, 6.0, 8.0, "HORTALIZA"),
    ("Higuerilla", "Esquema 1", 100, 80, 170, 6.2, 7.5, "OLEAGINOSA"),
    ("Algodón", None, 120, 80, 80, 5.8, 7.5, "INDUSTRIAL"),
    ("Apio", None, 120, 85, 170, 6.0, 7.5, "HORTALIZA"),
    ("Apio España", None, 150, 70, 200, 6.0, 7.5, "HORTALIZA"),
    ("Arroz", None, 110, 80, 110, 5.0, 6.4, "CEREAL"),
    ("Arveja", None, 80, 80, 120, 6.0, 7.5, "LEGUMINOSA"),
    ("Calabacín", None, 90, 95, 130, 5.5, 7.5, "HORTALIZA"),
    ("Badea", None, 120, 110, 100, 5.5, 7.0, "FRUTAL"),
    ("Banano", None, 100, 50, 300, 5.5, 7.0, "FRUTAL"),
    ("Batata", None, 150, 110, 250, 5.8, 6.5, "RAIZ_TUBERCULO"),
    ("Ahuyama", None, 120, 120, 120, 6.0, 7.0, "HORTALIZA"),
    ("Cacao", None, 80, 70, 100, 4.8, 5.5, "FRUTAL"),
    ("Café", None, 60, 25, 100, 4.5, 6.5, "FRUTAL"),
    ("Caña de Azúcar", None, 150, 90, 220, 5.5, 6.5, "INDUSTRIAL"),
    ("Caraota", None, 80, 140, 120, 6.0, 7.5, "LEGUMINOSA"),
    ("Cilantro", None, 150, 60, 120, 5.5, 7.0, "HORTALIZA"),
    ("Limón", None, 550, 720, 300, 6.0, 7.0, "FRUTAL"),
    ("Azalea", None, 120, 120, 100, 6.0, 7.5, "ORNAMENTAL"),
    ("Coco", None, 480, 480, 680, 7.0, 9.0, "FRUTAL"),
    ("Coliflor", None, 120, 120, 160, 5.5, 7.5, "HORTALIZA"),
    ("Flores", None, 120, 120, 100, 5.5, 7.0, "ORNAMENTAL"),
    ("Durazno", None, 200, 240, 345, 5.5, 7.5, "FRUTAL"),
    ("Espárragos", None, 100, 150, 200, 6.5, 7.5, "HORTALIZA"),
    ("Albahaca", None, 160, 100, 200, 6.0, 7.5, "HORTALIZA"),
    ("Fresa", None, 100, 100, 120, 4.8, 6.0, "FRUTAL"),
    ("Frijol", None, 130, 90, 120, 5.3, 6.5, "LEGUMINOSA"),
    ("Forestales", None, 150, 90, 170, 5.6, 6.4, "FORESTAL"),
    ("Guanábana", None, 400, 400, 600, 5.5, 7.0, "FRUTAL"),
    ("Guayaba", None, 350, 280, 300, 5.5, 7.0, "FRUTAL"),
    ("Higuerilla", "Esquema 2", 250, 260, 300, 5.5, 7.0, "OLEAGINOSA"),
    ("Lechosa", None, 100, 150, 140, 5.5, 7.0, "FRUTAL"),
    ("Lechuga", None, 150, 80, 100, 5.5, 6.5, "HORTALIZA"),
    ("Lino", None, 120, 80, 150, 5.0, 7.0, "INDUSTRIAL"),
    ("Maíz", None, 120, 70, 110, 5.6, 7.0, "CEREAL"),
    ("Maíz Forrajero", None, 150, 60, 110, 5.6, 7.0, "FORRAJE"),
    ("Mango", None, 450, 450, 600, 5.5, 7.0, "FRUTAL"),
    ("Tártago", None, 130, 80, 100, 5.3, 7.0, "OLEAGINOSA"),
    ("Manzana", None, 240, 150, 175, 5.5, 7.0, "FRUTAL"),
    ("Geranio", None, 100, 90, 150, 6.0, 7.5, "ORNAMENTAL"),
    ("Melón", None, 100, 90, 130, 6.0, 7.5, "HORTALIZA"),
    ("Membrillo", None, 40, 40, 40, 5.0, 7.0, "FRUTAL"),
    ("Merey", None, 240, 240, 340, 5.5, 7.5, "FRUTAL"),
    ("Mora", None, 100, 90, 120, 6.0, 7.0, "FRUTAL"),
    ("Nabo", None, 80, 50, 100, 5.5, 6.8, "RAIZ_TUBERCULO"),
    ("Naranja", None, 80, 80, 40, 5.5, 6.5, "FRUTAL"),
    ("Níspero", None, 350, 280, 300, 5.5, 7.0, "FRUTAL"),
    ("Ñame", None, 100, 90, 150, 6.0, 7.5, "RAIZ_TUBERCULO"),
    ("Ocumo", None, 100, 90, 150, 6.0, 7.5, "RAIZ_TUBERCULO"),
    ("Palma Aceitera", None, 380, 180, 440, 4.0, 8.0, "FRUTAL"),
    ("Papa", None, 150, 110, 250, 4.8, 6.5, "RAIZ_TUBERCULO"),
    ("Parchita", None, 120, 120, 120, 5.5, 7.0, "FRUTAL"),
    ("Pasto Azul", None, 100, 60, 70, 5.5, 7.5, "FORRAJE"),
    ("Pasto Estrella", None, 100, 60, 70, 6.0, 7.0, "FORRAJE"),
    ("Pasto de Corte", None, 230, 90, 250, 5.5, 7.0, "FORRAJE"),
    ("Pasto Humidicola", None, 100, 60, 70, 5.0, 6.0, "FORRAJE"),
    ("Pasto Kikuyo", None, 130, 65, 70, 6.0, 7.5, "FORRAJE"),
    ("Pasto Pastoreo", None, 100, 60, 70, 5.5, 7.0, "FORRAJE"),
    ("Pasto Sudán", None, 100, 60, 70, 5.0, 6.5, "FORRAJE"),
    ("Patilla", None, 100, 90, 150, 5.4, 6.2, "HORTALIZA"),
    ("Pepino", None, 100, 90, 120, 5.8, 7.5, "HORTALIZA"),
    ("Perejil", None, 150, 60, 120, 5.5, 7.0, "HORTALIZA"),
    ("Pimentón", None, 120, 150, 120, 6.0, 7.0, "HORTALIZA"),
    ("Pino", None, 150, 100, 100, 4.0, 6.5, "FORESTAL"),
    ("Piña", None, 160, 100, 200, 4.8, 5.5, "FRUTAL"),
    ("Plátano", None, 120, 100, 270, 5.5, 7.5, "FRUTAL"),
    ("Rábano", None, 60, 40, 100, 6.0, 7.0, "RAIZ_TUBERCULO"),
    ("Ramio", None, 120, 80, 160, 5.5, 7.0, "INDUSTRIAL"),
    ("Estevia", None, 150, 120, 200, 6.0, 7.5, "INDUSTRIAL"),
    ("Repollo", None, 180, 100, 200, 5.5, 7.5, "HORTALIZA"),
    ("Rosa", None, 150, 150, 150, 6.0, 7.0, "ORNAMENTAL"),
    ("Sorgo", None, 100, 70, 100, 5.6, 7.0, "CEREAL"),
    ("Soya", None, 100, 140, 120, 6.0, 7.5, "LEGUMINOSA"),
    ("Tabaco", None, 160, 80, 200, 5.5, 7.5, "INDUSTRIAL"),
    ("Trigo", None, 60, 77, 60, 5.5, 8.2, "CEREAL"),
    ("Tomate", None, 120, 80, 200, 6.0, 7.5, "HORTALIZA"),
    ("Uva", None, 90, 100, 135, 6.0, 7.0, "FRUTAL"),
    ("Vainita", None, 110, 100, 110, 6.0, 7.5, "LEGUMINOSA"),
    ("Yuca", None, 100, 100, 240, 4.8, 5.3, "RAIZ_TUBERCULO"),
    ("Zanahoria", None, 120, 80, 200, 5.5, 7.3, "RAIZ_TUBERCULO"),
    ("Zapote", None, 140, 40, 100, 5.5, 6.0, "FRUTAL"),
]

COMPLEMENTO_GRUPO = {
    "HORTALIZA":       {"cao": 90.0,  "mgo": 35.0, "s": 25.0, "fe": 2.5, "mn": 1.2, "zn": 0.8, "cu": 0.3},
    "RAIZ_TUBERCULO": {"cao": 85.0,  "mgo": 35.0, "s": 25.0, "fe": 2.5, "mn": 1.0, "zn": 0.8, "cu": 0.3},
    "FRUTAL":         {"cao": 140.0, "mgo": 55.0, "s": 35.0, "fe": 4.0, "mn": 1.8, "zn": 1.2, "cu": 0.5},
    "CEREAL":         {"cao": 45.0,  "mgo": 25.0, "s": 20.0, "fe": 2.0, "mn": 1.0, "zn": 0.9, "cu": 0.25},
    "LEGUMINOSA":     {"cao": 75.0,  "mgo": 30.0, "s": 22.0, "fe": 2.2, "mn": 1.0, "zn": 0.8, "cu": 0.25},
    "OLEAGINOSA":     {"cao": 70.0,  "mgo": 30.0, "s": 28.0, "fe": 2.2, "mn": 1.0, "zn": 0.8, "cu": 0.25},
    "FORRAJE":        {"cao": 55.0,  "mgo": 28.0, "s": 22.0, "fe": 2.5, "mn": 1.2, "zn": 0.7, "cu": 0.25},
    "FORESTAL":       {"cao": 80.0,  "mgo": 35.0, "s": 20.0, "fe": 3.0, "mn": 1.5, "zn": 0.8, "cu": 0.3},
    "INDUSTRIAL":     {"cao": 80.0,  "mgo": 35.0, "s": 25.0, "fe": 2.5, "mn": 1.2, "zn": 0.8, "cu": 0.3},
    "ORNAMENTAL":     {"cao": 95.0,  "mgo": 40.0, "s": 25.0, "fe": 3.0, "mn": 1.2, "zn": 0.8, "cu": 0.3},
}

# Configuración por defecto según grupo:
# (tipo_ciclo, duracion_dias, frecuencia_cosecha, rendimiento_ref_t_ha, etiqueta_rendimiento)
PERFIL_GRUPO_DEFAULT = {
    "CEREAL":         ("CORTO", 120, "AL_CIERRE",  5.5,  "t/ha (cosecha al cierre del ciclo)"),
    "LEGUMINOSA":     ("CORTO", 95,  "AL_CIERRE",  2.2,  "t/ha (cosecha al cierre del ciclo)"),
    "HORTALIZA":      ("CORTO", 90,  "AL_CIERRE",  18.0, "t/ha (cosecha al cierre del ciclo)"),
    "RAIZ_TUBERCULO": ("CORTO", 130, "AL_CIERRE",  16.0, "t/ha (cosecha al cierre del ciclo)"),
    "OLEAGINOSA":     ("CORTO", 110, "AL_CIERRE",  2.5,  "t/ha (cosecha al cierre del ciclo)"),
    "ORNAMENTAL":     ("CORTO", 100, "AL_CIERRE",  10.0, "t/ha (producción al cierre)"),
    "FRUTAL":         ("LARGO", 365, "ANUAL",      12.0, "t/ha/año (cosecha anual estimada)"),
    "FORRAJE":        ("LARGO", 365, "MENSUAL",    24.0, "t/ha/año (cortes mensuales/rotacionales)"),
    "INDUSTRIAL":     ("LARGO", 365, "ANUAL",      15.0, "t/ha/año (cosecha anual estimada)"),
    "FORESTAL":       ("LARGO", 365, "ANUAL",      18.0, "t/ha/año (incremento anual estimado)"),
}

# Overrides específicos por cultivo para mayor precisión agronómica
OVERRIDES_CULTIVO = {
    "Maíz":           ("CORTO", 120, "AL_CIERRE",  6.0,  "t/ha (a cosecha del ciclo)"),
    "Tomate":         ("CORTO", 105, "AL_CIERRE",  28.0, "t/ha (a cosecha del ciclo)"),
    "Papa":           ("CORTO", 120, "AL_CIERRE",  22.0, "t/ha (a cosecha del ciclo)"),
    "Caraota":        ("CORTO", 85,  "AL_CIERRE",  2.0,  "t/ha (a cosecha del ciclo)"),
    "Café":           ("LARGO", 365, "ANUAL",      1.8,  "t/ha/año (cosecha principal anual)"),
    "Cacao":          ("LARGO", 365, "ANUAL",      1.2,  "t/ha/año (cosecha anual en mazorca seca)"),
    "Palma Aceitera": ("LARGO", 365, "MENSUAL",    22.0, "t/ha/año (recolección mensual / quincenal)"),
    "Banano":         ("LARGO", 365, "MENSUAL",    35.0, "t/ha/año (cosecha continua / mensual)"),
    "Plátano":        ("LARGO", 365, "MENSUAL",    20.0, "t/ha/año (cosecha continua / mensual)"),
    "Caña de Azúcar": ("LARGO", 365, "ANUAL",      85.0, "t/ha/año (zafra / corte anual)"),
}


def obtener_perfil_cultivo(especie: str, grupo: str):
    if especie in OVERRIDES_CULTIVO:
        return OVERRIDES_CULTIVO[especie]
    return PERFIL_GRUPO_DEFAULT.get(
        grupo,
        ("CORTO", 120, "AL_CIERRE", 6.0, "t/ha (rendimiento estimado)"),
    )


def main():
    if not DATABASE_URL:
        raise ValueError("Falta DATABASE_URL en el archivo .env")

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        cols_info = conn.execute(
            """
            SELECT column_name, is_nullable, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = 'ref_cultivos_necesidades';
            """
        ).fetchall()
        cols = {r["column_name"] for r in cols_info}
        not_null_cols = {
            r["column_name"]
            for r in cols_info
            if r["is_nullable"] == "NO" and r["column_name"] not in ("id", "created_at")
        }

        print("Columnas detectadas:", sorted(cols))

        insertados = 0
        actualizados = 0

        for especie, variedad, n, p2o5, k2o, ph_min, ph_max, grupo in CULTIVOS_BASE:
            comp = COMPLEMENTO_GRUPO.get(grupo, COMPLEMENTO_GRUPO["INDUSTRIAL"])
            tipo_ciclo, duracion_dias, freq_cosecha, rend_ref, etiqueta_rend = obtener_perfil_cultivo(
                especie, grupo
            )

            base_rend = rend_ref if rend_ref > 0 else 1.0
            ext_n = round(n / base_rend, 4)
            ext_p = round(p2o5 / base_rend, 4)
            ext_k = round(k2o / base_rend, 4)
            ext_cao = round(comp["cao"] / base_rend, 4)
            ext_mgo = round(comp["mgo"] / base_rend, 4)
            ext_s = round(comp["s"] / base_rend, 4)

            curva_default = json.dumps([
                {"etapa": "Establecimiento / Inicio", "pct_ciclo_inicio": 0, "pct_ciclo_fin": 25, "pct_n": 25, "pct_p2o5": 40, "pct_k2o": 20},
                {"etapa": "Desarrollo vegetativo / Crecimiento", "pct_ciclo_inicio": 26, "pct_ciclo_fin": 65, "pct_n": 45, "pct_p2o5": 35, "pct_k2o": 40},
                {"etapa": "Producción / Llenado / Cosecha", "pct_ciclo_inicio": 66, "pct_ciclo_fin": 100, "pct_n": 30, "pct_p2o5": 25, "pct_k2o": 40},
            ])

            candidatos = {
                "especie": especie,
                "variedad": variedad,
                "grupo_cultivo": grupo,
                "tipo_ciclo": tipo_ciclo,
                "duracion_ciclo_dias": duracion_dias,
                "frecuencia_cosecha": freq_cosecha,
                "etiqueta_rendimiento": etiqueta_rend,
                "rendimiento_referencia_t_ha": rend_ref,
                "extraccion_n_kg_t": ext_n,
                "extraccion_p2o5_kg_t": ext_p,
                "extraccion_k2o_kg_t": ext_k,
                "extraccion_cao_kg_t": ext_cao,
                "extraccion_mgo_kg_t": ext_mgo,
                "extraccion_s_kg_t": ext_s,
                "n_kg_ha": n,
                "demanda_n_kg_ha": n,
                "p2o5_kg_ha": p2o5,
                "demanda_p2o5_kg_ha": p2o5,
                "k2o_kg_ha": k2o,
                "demanda_k2o_kg_ha": k2o,
                "cao_kg_ha": comp["cao"],
                "demanda_cao_kg_ha": comp["cao"],
                "mgo_kg_ha": comp["mgo"],
                "demanda_mgo_kg_ha": comp["mgo"],
                "s_kg_ha": comp["s"],
                "demanda_s_kg_ha": comp["s"],
                "fe_kg_ha": comp["fe"],
                "mn_kg_ha": comp["mn"],
                "zn_kg_ha": comp["zn"],
                "cu_kg_ha": comp["cu"],
                "ph_min": ph_min,
                "ph_max": ph_max,
                "curva_fenologica_json": curva_default,
            }

            payload = {k: v for k, v in candidatos.items() if k in cols}

            for r in cols_info:
                c = r["column_name"]
                if c in not_null_cols and c not in payload:
                    if r["data_type"] in ("numeric", "real", "double precision", "integer", "bigint", "smallint"):
                        payload[c] = 0
                    elif r["data_type"] == "boolean":
                        payload[c] = False
                    elif "varchar" in r["data_type"] or "text" in r["data_type"]:
                        payload[c] = ""

            if "variedad" in cols:
                existente = conn.execute(
                    """
                    SELECT id FROM public.ref_cultivos_necesidades
                    WHERE especie = %s AND COALESCE(variedad, '') = COALESCE(%s, '')
                    LIMIT 1;
                    """,
                    (especie, variedad),
                ).fetchone()
            else:
                existente = conn.execute(
                    "SELECT id FROM public.ref_cultivos_necesidades WHERE especie = %s LIMIT 1;",
                    (especie,),
                ).fetchone()

            if existente:
                campos_upd = {k: v for k, v in payload.items() if k not in ("especie", "variedad")}
                if campos_upd:
                    set_clause = ", ".join([f"{k} = %s" for k in campos_upd.keys()])
                    conn.execute(
                        f"UPDATE public.ref_cultivos_necesidades SET {set_clause} WHERE id = %s;",
                        list(campos_upd.values()) + [existente["id"]],
                    )
                    actualizados += 1
                continue

            columnas_sql = ", ".join(payload.keys())
            placeholders_sql = ", ".join(["%s"] * len(payload))

            conn.execute(
                f"INSERT INTO public.ref_cultivos_necesidades ({columnas_sql}) VALUES ({placeholders_sql});",
                list(payload.values()),
            )
            insertados += 1

        conn.commit()
        print(f"Listo: {insertados} cultivos insertados y {actualizados} actualizados en public.ref_cultivos_necesidades.")


if __name__ == "__main__":
    main()[cite: 2]