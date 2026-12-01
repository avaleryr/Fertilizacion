import json
import os
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")


def run_step(cur, title: str, query: str, params: tuple | None = None, fetch_all: bool = False):
    print(f"\n--- {title} ---")
    try:
        cur.execute(query, params)
        if cur.description is None:
            return None
        return cur.fetchall() if fetch_all else cur.fetchone()
    except psycopg.Error as exc:
        print(f"Error en '{title}': {exc}")
        cur.connection.rollback()
        return None


def main() -> None:
    if not DATABASE_URL:
        raise ValueError("Falta DATABASE_URL en el archivo .env")

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            # 1. Verificar tablas creadas en public
            tablas_rows = run_step(
                cur,
                "Tablas en schema public",
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                ORDER BY table_name;
                """,
                fetch_all=True,
            )
            if tablas_rows is not None:
                print([r["table_name"] for r in tablas_rows])

            # 2. Probar clasificación textural USDA (con ::numeric)
            textura = run_step(
                cur,
                "Clasificación textural USDA (50/30/20)",
                """
                SELECT * FROM public.fn_clasificar_textura_usda(
                    %s::numeric, %s::numeric, %s::numeric
                );
                """,
                (50.0, 30.0, 20.0),
            )
            if textura:
                print(textura)

            # 3. Probar conversión y disponibilidad de nutriente en suelo
            disp_k = run_step(
                cur,
                "Disponibilidad de K en suelo",
                """
                SELECT * FROM public.fn_calcular_nutriente_disponible_suelo(
                    %s::varchar,
                    %s::numeric, %s::numeric, %s::numeric,
                    %s::varchar, %s::varchar, %s::numeric,
                    %s::numeric, %s::numeric
                );
                """,
                ("K", 50.0, 30.0, 20.0, "AmAcetato_1M", "cmol_kg", 0.35, 20.0, None),
            )
            if disp_k:
                print(disp_k)

            # 4. Obtener un cultivo de referencia para probar balance
            cultivo = run_step(
                cur,
                "Cultivo de referencia",
                """
                SELECT id, especie, variedad, rendimiento_referencia_t_ha
                FROM public.ref_cultivos_necesidades
                LIMIT 1;
                """,
            )
            print(cultivo)

            if cultivo:
                balance = run_step(
                    cur,
                    "Balance nutricional",
                    """
                    SELECT * FROM public.fn_calcular_balance_nutricional(
                        p_cultivo_id := %s::uuid,
                        p_rendimiento_objetivo_t_ha := %s::numeric,
                        p_dias_ciclo := %s::integer,
                        p_arena_pct := %s::numeric,
                        p_limo_pct := %s::numeric,
                        p_arcilla_pct := %s::numeric,
                        p_mo_pct := %s::numeric,
                        p_p_ppm := %s::numeric,
                        p_k_valor := %s::numeric,
                        p_num_aplicaciones := %s::integer,
                        p_es_fertirriego := %s::boolean
                    );
                    """,
                    (
                        cultivo["id"],
                        cultivo["rendimiento_referencia_t_ha"],
                        120,
                        50.0, 30.0, 20.0,
                        2.2,
                        14.0,
                        0.35,
                        3,
                        False,
                    ),
                    fetch_all=True,
                )
                if balance:
                    for fila in balance:
                        print(" ", fila)

            # 5. Insertar un análisis de suelo de prueba en analisis_suelos
            nutrientes_ejemplo = {
                "P": {"valor": 14.0, "unidad": "ppm", "metodo": "Olsen"},
                "K": {"valor": 0.35, "unidad": "cmol_kg", "metodo": "AmAcetato_1M"},
                "N_mineral": {"valor": 18.0, "unidad": "ppm", "metodo": "N_Mineral_NO3_NH4"},
            }
            suelo_insertado = run_step(
                cur,
                "Insertar análisis de suelo de prueba",
                """
                INSERT INTO public.analisis_suelos (
                    nombre_lote, profundidad_cm, arena_pct, limo_pct, arcilla_pct,
                    mo_actual_pct, mo_meta_pct, ph_agua, cic_meq_100g, nutrientes_json
                )
                VALUES (
                    %s::varchar, %s::numeric, %s::numeric, %s::numeric, %s::numeric,
                    %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::jsonb
                )
                RETURNING
                    id, nombre_lote, clase_textural_calculada,
                    grupo_textural_calculado, densidad_aparente;
                """,
                (
                    "Lote Prueba Python 01",
                    20.0,
                    50.0, 30.0, 20.0,
                    2.2, 3.0,
                    6.4, 14.5,
                    json.dumps(nutrientes_ejemplo),
                ),
            )
            if suelo_insertado:
                print(suelo_insertado)

            conn.commit()
            print("\nProceso finalizado.")


if __name__ == "__main__":
    main()