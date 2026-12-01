import json
import os
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

from fertilizer_selector import recomendar_productos

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")


def _clasificar_nivel_mo(mo_pct: float) -> str:
    val = float(mo_pct or 0.0)
    if val < 1.5:
        return "BAJO"
    if val <= 3.0:
        return "MEDIO"
    return "ALTO"


def _normalizar_grupo_textural_mo(grupo_textural: str | None) -> str:
    g = (grupo_textural or "MEDIO").strip().upper()
    if g in ("GRUESO", "ARENOSO", "FRANCO_ARENOSO"):
        return "GRUESO"
    if g in ("FINO", "ARCILLOSO", "FRANCO_ARCILLOSO"):
        return "FINO"
    return "MEDIO"


def _obtener_regla_mo_bioles(cur, tipo_ciclo: str, grupo_mo: str, nivel_mo: str) -> dict:
    fallback = {
        "mo_sugerida_t_ha": 3.0 if tipo_ciclo == "LARGO" else 2.5,
        "mo_maxima_t_ha": 5.0 if tipo_ciclo == "LARGO" else 4.0,
        "biol_sugerido_l_ha": 45.0 if tipo_ciclo == "LARGO" else 30.0,
        "reduccion_adicional_pct": 18.0,
        "reduccion_mediano_plazo_pct": 30.0,
        "observaciones": "Regla por defecto de MO y bioles",
    }
    try:
        cur.execute(
            """
            SELECT mo_sugerida_t_ha, mo_maxima_t_ha, biol_sugerido_l_ha,
                   reduccion_adicional_pct, reduccion_mediano_plazo_pct, observaciones
            FROM public.ref_manejo_mo_bioles
            WHERE tipo_ciclo = %s AND grupo_textural = %s AND nivel_mo = %s
            LIMIT 1;
            """,
            (tipo_ciclo, grupo_mo, nivel_mo),
        )
        row = cur.fetchone()
        if not row:
            return fallback
        return {
            "mo_sugerida_t_ha": float(row["mo_sugerida_t_ha"]),
            "mo_maxima_t_ha": float(row["mo_maxima_t_ha"]),
            "biol_sugerido_l_ha": float(row["biol_sugerido_l_ha"]),
            "reduccion_adicional_pct": float(row["reduccion_adicional_pct"]),
            "reduccion_mediano_plazo_pct": float(row["reduccion_mediano_plazo_pct"]),
            "observaciones": row.get("observaciones") or fallback["observaciones"],
        }
    except psycopg.Error:
        return fallback


def _ahorro_porcentual(dosis_actual: dict[str, float], dosis_referencia: dict[str, float]) -> dict[str, float]:
    out = {}
    for nut in ("N", "P2O5", "K2O"):
        ref = float(dosis_referencia.get(nut, 0.0))
        act = float(dosis_actual.get(nut, 0.0))
        out[nut] = round(max(0.0, ((ref - act) / ref) * 100.0), 1) if ref > 0 else 0.0
    return out


def _obtener_cronograma_fenologico(
    conn,
    cur,
    cultivo_id: str,
    duracion_ciclo_dias: int,
    dosis_neta: dict[str, float],
    sistema_manejo: str,
    num_fraccionamientos: int,
) -> list[dict]:
    try:
        cur.execute(
            """
            SELECT *
            FROM public.fn_generar_cronograma_fenologico(
                p_cultivo_id := %s::uuid,
                p_duracion_ciclo_dias := %s::integer,
                p_dosis_n_kg_ha := %s::numeric,
                p_dosis_p2o5_kg_ha := %s::numeric,
                p_dosis_k2o_kg_ha := %s::numeric,
                p_sistema_manejo := %s::varchar
            );
            """,
            (
                cultivo_id,
                duracion_ciclo_dias,
                dosis_neta.get("N", 0.0),
                dosis_neta.get("P2O5", 0.0),
                dosis_neta.get("K2O", 0.0),
                sistema_manejo,
            ),
        )
        rows = cur.fetchall()
        if rows:
            return [
                {k: (float(v) if str(type(v)).find("Decimal") != -1 else v) for k, v in r.items()}
                for r in rows
            ]
    except psycopg.Error:
        conn.rollback()

    # Respaldo fenológico limpio si la función SQL no devuelve filas
    n_fracc = max(2, int(num_fraccionamientos or 2))
    etapas_base = [
        ("Siembra / Establecimiento", 0.15, 0.50, 0.25),
        ("Desarrollo vegetativo activo", 0.45, 0.35, 0.35),
        ("Floración / Fructificación / Llenado", 0.40, 0.15, 0.40),
    ][:n_fracc]

    total_p_n = sum(x[1] for x in etapas_base)
    total_p_p = sum(x[2] for x in etapas_base)
    total_p_k = sum(x[3] for x in etapas_base)

    crono = []
    for idx, (nombre_etapa, pn, pp, pk) in enumerate(etapas_base):
        frac_pos = (idx + 0.15) / len(etapas_base)
        dia_est = max(1, int(round(duracion_ciclo_dias * frac_pos)))
        crono.append(
            {
                "etapa": nombre_etapa,
                "dds": f"Día {dia_est}",
                "dia_estimado": dia_est,
                "n_kg_ha": round(dosis_neta.get("N", 0.0) * (pn / total_p_n), 2),
                "p2o5_kg_ha": round(dosis_neta.get("P2O5", 0.0) * (pp / total_p_p), 2),
                "k2o5_kg_ha": round(dosis_neta.get("K2O", 0.0) * (pk / total_p_k), 2),
                "fuente_sugerida": f"Fraccionamiento {idx + 1} ({sistema_manejo})",
                "justificacion": "Sincronización con demanda fenológica y reducción de pérdidas",
            }
        )
    return crono


def _etapas_mo_bioles(tipo_ciclo: str, regla_mo: dict) -> list[dict]:
    mo_t = regla_mo["mo_sugerida_t_ha"]
    biol_l = regla_mo["biol_sugerido_l_ha"]
    if tipo_ciclo == "LARGO":
        return [
            {
                "insumo": "Materia Orgánica (MO)",
                "etapa_fenologica": "Inicio de ciclo lluvioso / post-cosecha o poda",
                "dosis_sugerida": f"{mo_t} t/ha/año (máx. {regla_mo['mo_maxima_t_ha']} t/ha)",
                "rol": "Mejora estructura, retención de humedad/cationes y reserva de C/N a mediano-largo plazo",
            },
            {
                "insumo": "Biol",
                "etapa_fenologica": "Brotes nuevos, floración y llenado de fruto (aplicaciones fraccionadas)",
                "dosis_sugerida": f"{biol_l} L/ha/año en 3–4 aplicaciones dirigidas",
                "rol": "Activa microorganismos del suelo, acelera mineralización de MO y estimula raíces absorbentes",
            },
        ]
    return [
        {
            "insumo": "Materia Orgánica (MO)",
            "etapa_fenologica": "Presiembra / siembra o establecimiento temprano",
            "dosis_sugerida": f"{mo_t} t/ha por ciclo (máx. {regla_mo['mo_maxima_t_ha']} t/ha)",
            "rol": "Aumenta retención hídrica/catiónica, reduce pérdidas y aporta base orgánica progresiva",
        },
        {
            "insumo": "Biol",
            "etapa_fenologica": "Enraizamiento (V2–V3), desarrollo vegetativo y prefloración/llenado",
            "dosis_sugerida": f"{biol_l} L/ha por ciclo en 2–3 aplicaciones",
            "rol": "Estimula actividad microbiana, acelera mineralización de la MO y mejora eficiencia radicular",
        },
    ]


def generar_y_guardar_plan(
    analisis_suelo_id: str,
    cultivo_id: str,
    rendimiento_objetivo_t_ha: float,
    duracion_ciclo_dias: int = 120,
    num_fraccionamientos: int = 3,
    es_fertirriego: bool = False,
    sistema_manejo: str = "CONVENCIONAL",
    enmienda_kg_ha: float = 0.0,
    enmienda_n_pct: float = 0.0,
    enmienda_p2o5_pct: float = 0.0,
    enmienda_k2o_pct: float = 0.0,
    enmienda_cn: float | None = None,
    producto_ids_disponibles: list[str] | None = None,
) -> dict:
    if not DATABASE_URL:
        raise ValueError("Falta DATABASE_URL en el archivo .env")

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM public.analisis_suelos WHERE id = %s::uuid;", (analisis_suelo_id,))
            suelo = cur.fetchone()
            if not suelo:
                raise ValueError(f"No existe analisis_suelos con id {analisis_suelo_id}")

            cur.execute("SELECT * FROM public.ref_cultivos_necesidades WHERE id = %s::uuid;", (cultivo_id,))
            cultivo = cur.fetchone()
            if not cultivo:
                raise ValueError(f"No existe cultivo con id {cultivo_id}")

            nutrientes = suelo.get("nutrientes_json") or {}
            p_info = nutrientes.get("P", {})
            k_info = nutrientes.get("K", {})
            n_min_info = nutrientes.get("N_mineral", {})

            cur.execute(
                """
                SELECT *
                FROM public.fn_calcular_balance_nutricional(
                    p_cultivo_id := %s::uuid,
                    p_rendimiento_objetivo_t_ha := %s::numeric,
                    p_dias_ciclo := %s::integer,
                    p_arena_pct := %s::numeric,
                    p_limo_pct := %s::numeric,
                    p_arcilla_pct := %s::numeric,
                    p_mo_pct := %s::numeric,
                    p_profundidad_cm := %s::numeric,
                    p_densidad_aparente := %s::numeric,
                    p_p_ppm := %s::numeric,
                    p_p_metodo := %s::varchar,
                    p_p_unidad := %s::varchar,
                    p_k_valor := %s::numeric,
                    p_k_metodo := %s::varchar,
                    p_k_unidad := %s::varchar,
                    p_n_mineral_ppm := %s::numeric,
                    p_enmienda_kg_ha := %s::numeric,
                    p_enmienda_n_pct := %s::numeric,
                    p_enmienda_p2o5_pct := %s::numeric,
                    p_enmienda_k2o_pct := %s::numeric,
                    p_enmienda_cn := %s::numeric,
                    p_num_aplicaciones := %s::integer,
                    p_es_fertirriego := %s::boolean
                );
                """,
                (
                    cultivo_id,
                    rendimiento_objetivo_t_ha,
                    duracion_ciclo_dias,
                    suelo["arena_pct"],
                    suelo["limo_pct"],
                    suelo["arcilla_pct"],
                    suelo["mo_actual_pct"],
                    suelo["profundidad_cm"],
                    suelo["densidad_aparente"],
                    float(p_info.get("valor", 0.0)),
                    p_info.get("metodo", "Olsen"),
                    p_info.get("unidad", "ppm"),
                    float(k_info.get("valor", 0.0)),
                    k_info.get("metodo", "AmAcetato_1M"),
                    k_info.get("unidad", "ppm"),
                    float(n_min_info.get("valor", 0.0)),
                    enmienda_kg_ha,
                    enmienda_n_pct,
                    enmienda_p2o5_pct,
                    enmienda_k2o_pct,
                    enmienda_cn,
                    num_fraccionamientos,
                    es_fertirriego,
                ),
            )
            balance_rows = cur.fetchall()

            dosis_por_nutriente = {
                row["nutriente"]: float(row["dosis_fertilizante_kg_ha"])
                for row in balance_rows
            }

            recomendacion_productos = recomendar_productos(
                dosis_neta_kg_ha=dosis_por_nutriente,
                sistema_manejo=sistema_manejo,
                producto_ids_disponibles=producto_ids_disponibles,
            )

            cronograma_rows = _obtener_cronograma_fenologico(
                conn=conn,
                cur=cur,
                cultivo_id=cultivo_id,
                duracion_ciclo_dias=duracion_ciclo_dias,
                dosis_neta=dosis_por_nutriente,
                sistema_manejo=sistema_manejo,
                num_fraccionamientos=num_fraccionamientos,
            )

            inputs_snapshot = {
                "analisis_suelo_id": str(analisis_suelo_id),
                "cultivo_id": str(cultivo_id),
                "rendimiento_objetivo_t_ha": rendimiento_objetivo_t_ha,
                "duracion_ciclo_dias": duracion_ciclo_dias,
                "num_fraccionamientos": num_fraccionamientos,
                "es_fertirriego": es_fertirriego,
                "sistema_manejo": sistema_manejo,
                "producto_ids_disponibles": producto_ids_disponibles or [],
                "enmienda": {
                    "kg_ha": enmienda_kg_ha,
                    "n_pct": enmienda_n_pct,
                    "p2o5_pct": enmienda_p2o5_pct,
                    "k2o_pct": enmienda_k2o_pct,
                    "cn": enmienda_cn,
                },
            }

            resultado_payload = {
                "lote": suelo["nombre_lote"],
                "textura_usda": suelo["clase_textural_calculada"],
                "grupo_textural": suelo["grupo_textural_calculado"],
                "cultivo": cultivo["especie"],
                "tipo_ciclo": cultivo.get("tipo_ciclo") or "CORTO",
                "balance": [
                    {k: (float(v) if hasattr(v, "is_integer") or str(type(v)).find("Decimal") != -1 else v) for k, v in r.items()}
                    for r in balance_rows
                ],
                "cronograma": cronograma_rows,
                "plan_productos": recomendacion_productos,
            }

            cur.execute(
                """
                INSERT INTO public.planes_fertilizacion (
                    analisis_suelo_id, cultivo_id, variedad, sistema_manejo,
                    rendimiento_objetivo_t_ha, duracion_ciclo_dias,
                    num_fraccionamientos, es_fertirriego,
                    inputs_json, resultado_json, estado
                )
                VALUES (
                    %s::uuid, %s::uuid, %s::varchar, %s::varchar,
                    %s::numeric, %s::integer, %s::integer, %s::boolean,
                    %s::jsonb, %s::jsonb, 'GENERADO'
                )
                RETURNING id, estado, created_at;
                """,
                (
                    analisis_suelo_id,
                    cultivo_id,
                    cultivo.get("variedad"),
                    sistema_manejo,
                    rendimiento_objetivo_t_ha,
                    duracion_ciclo_dias,
                    num_fraccionamientos,
                    es_fertirriego,
                    json.dumps(inputs_snapshot),
                    json.dumps(resultado_payload, default=str),
                ),
            )
            plan_guardado = cur.fetchone()
            conn.commit()

            return {
                "plan_id": str(plan_guardado["id"]),
                "estado": plan_guardado["estado"],
                "resultado": resultado_payload,
            }


ESCENARIOS_5_BASE = [
    {
        "codigo": "ESC_1_DEMANDA_SIN_FRACC",
        "numero": 1,
        "titulo": "1. Demanda cultivo sin fraccionamiento",
        "usa_suelo": False,
        "usa_fraccionamiento": False,
        "usa_mo_bioles": False,
        "sistema_manejo": "CONVENCIONAL",
    },
    {
        "codigo": "ESC_2_SUELO_SIN_FRACC",
        "numero": 2,
        "titulo": "2. Demanda + suelo sin fraccionamiento",
        "usa_suelo": True,
        "usa_fraccionamiento": False,
        "usa_mo_bioles": False,
        "sistema_manejo": "CONVENCIONAL",
    },
    {
        "codigo": "ESC_3_DEMANDA_CON_FRACC",
        "numero": 3,
        "titulo": "3. Demanda cultivo con fraccionamiento",
        "usa_suelo": False,
        "usa_fraccionamiento": True,
        "usa_mo_bioles": False,
        "sistema_manejo": "CONVENCIONAL",
    },
    {
        "codigo": "ESC_4_SUELO_CON_FRACC",
        "numero": 4,
        "titulo": "4. Demanda + suelo con fraccionamiento",
        "usa_suelo": True,
        "usa_fraccionamiento": True,
        "usa_mo_bioles": False,
        "sistema_manejo": "CONVENCIONAL",
    },
    {
        "codigo": "ESC_5_SUELO_FRACC_MO_BIOLES",
        "numero": 5,
        "titulo": "5. Suelo + fraccionamiento + MO y bioles",
        "usa_suelo": True,
        "usa_fraccionamiento": True,
        "usa_mo_bioles": True,
        "sistema_manejo": "TRANSICION_AGROECOLOGICA",
    },
]


def generar_escenarios_fertilizacion(
    analisis_suelo_id: str,
    cultivo_id: str,
    rendimiento_objetivo_t_ha: float,
    duracion_ciclo_dias: int = 120,
    num_fraccionamientos: int = 3,
    es_fertirriego: bool = False,
    enmienda_kg_ha: float = 0.0,
    enmienda_n_pct: float = 0.0,
    enmienda_p2o5_pct: float = 0.0,
    enmienda_k2o_pct: float = 0.0,
    enmienda_cn: float | None = None,
    producto_ids_disponibles: list[str] | None = None,
) -> dict:
    if not DATABASE_URL:
        raise ValueError("Falta DATABASE_URL en el archivo .env")

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            suelo = cur.execute(
                "SELECT * FROM public.analisis_suelos WHERE id = %s::uuid;",
                (analisis_suelo_id,),
            ).fetchone()
            if not suelo:
                raise ValueError(f"No existe analisis_suelos con id {analisis_suelo_id}")

            cultivo = cur.execute(
                "SELECT * FROM public.ref_cultivos_necesidades WHERE id = %s::uuid;",
                (cultivo_id,),
            ).fetchone()
            if not cultivo:
                raise ValueError(f"No existe cultivo con id {cultivo_id}")

            tipo_ciclo = (cultivo.get("tipo_ciclo") or "CORTO").strip().upper()
            if tipo_ciclo not in ("CORTO", "LARGO"):
                tipo_ciclo = "CORTO"

            fracc_efectivo = (
                max(2, int(num_fraccionamientos or 2))
                if tipo_ciclo == "LARGO"
                else max(1, int(num_fraccionamientos or 1))
            )

            mo_actual_pct = float(suelo.get("mo_actual_pct") or 0.0)
            nivel_mo = _clasificar_nivel_mo(mo_actual_pct)
            grupo_mo = _normalizar_grupo_textural_mo(suelo.get("grupo_textural_calculado"))
            regla_mo = _obtener_regla_mo_bioles(cur, tipo_ciclo, grupo_mo, nivel_mo)

            nutrientes = suelo.get("nutrientes_json") or {}
            p_info = nutrientes.get("P", {})
            k_info = nutrientes.get("K", {})
            n_min_info = nutrientes.get("N_mineral", {})

            escenarios_salida = []
            dosis_por_numero: dict[int, dict[str, float]] = {}

            for cfg in ESCENARIOS_5_BASE:
                num = cfg["numero"]

                if tipo_ciclo == "LARGO" and num in (1, 2):
                    continue

                usa_suelo = cfg["usa_suelo"]
                usa_fracc = cfg["usa_fraccionamiento"]
                usa_mo_bioles = cfg["usa_mo_bioles"]

                mo_in = mo_actual_pct if usa_suelo else 0.0
                p_in = float(p_info.get("valor") or 0.0) if usa_suelo else 0.0
                k_in = float(k_info.get("valor") or 0.0) if usa_suelo else 0.0
                n_min_in = float(n_min_info.get("valor") or 0.0) if usa_suelo else 0.0
                enm_kg_in = float(enmienda_kg_ha) if usa_suelo else 0.0

                apps_sql = fracc_efectivo if usa_fracc else 1
                fert_sql = bool(es_fertirriego) if usa_fracc else False

                cur.execute(
                    """
                    SELECT *
                    FROM public.fn_calcular_balance_nutricional(
                        p_cultivo_id := %s::uuid,
                        p_rendimiento_objetivo_t_ha := %s::numeric,
                        p_dias_ciclo := %s::integer,
                        p_arena_pct := %s::numeric,
                        p_limo_pct := %s::numeric,
                        p_arcilla_pct := %s::numeric,
                        p_mo_pct := %s::numeric,
                        p_profundidad_cm := %s::numeric,
                        p_densidad_aparente := %s::numeric,
                        p_p_ppm := %s::numeric,
                        p_p_metodo := %s::varchar,
                        p_p_unidad := %s::varchar,
                        p_k_valor := %s::numeric,
                        p_k_metodo := %s::varchar,
                        p_k_unidad := %s::varchar,
                        p_n_mineral_ppm := %s::numeric,
                        p_enmienda_kg_ha := %s::numeric,
                        p_enmienda_n_pct := %s::numeric,
                        p_enmienda_p2o5_pct := %s::numeric,
                        p_enmienda_k2o_pct := %s::numeric,
                        p_enmienda_cn := %s::numeric,
                        p_num_aplicaciones := %s::integer,
                        p_es_fertirriego := %s::boolean
                    );
                    """,
                    (
                        cultivo_id,
                        rendimiento_objetivo_t_ha,
                        duracion_ciclo_dias,
                        suelo["arena_pct"],
                        suelo["limo_pct"],
                        suelo["arcilla_pct"],
                        mo_in,
                        suelo["profundidad_cm"],
                        suelo["densidad_aparente"],
                        p_in,
                        p_info.get("metodo", "Olsen"),
                        p_info.get("unidad", "ppm"),
                        k_in,
                        k_info.get("metodo", "AmAcetato_1M"),
                        k_info.get("unidad", "ppm"),
                        n_min_in,
                        enm_kg_in,
                        enmienda_n_pct,
                        enmienda_p2o5_pct,
                        enmienda_k2o_pct,
                        enmienda_cn,
                        apps_sql,
                        fert_sql,
                    ),
                )
                balance_rows = cur.fetchall()

                dosis_base = {
                    row["nutriente"]: float(row["dosis_fertilizante_kg_ha"])
                    for row in balance_rows
                }

                factor_red = (regla_mo["reduccion_adicional_pct"] / 100.0) if usa_mo_bioles else 0.0
                dosis_neta = {
                    nut: round(max(0.0, dosis_base.get(nut, 0.0) * (1.0 - factor_red)), 2)
                    for nut in ("N", "P2O5", "K2O")
                }
               
                dosis_por_numero[num] = dosis_neta

                productos = recomendar_productos(
                    dosis_neta_kg_ha=dosis_neta,
                    sistema_manejo=cfg["sistema_manejo"],
                    producto_ids_disponibles=producto_ids_disponibles,
                )

                etapas_fenologicas = (
                    _obtener_cronograma_fenologico(
                        conn=conn,
                        cur=cur,
                        cultivo_id=cultivo_id,
                        duracion_ciclo_dias=duracion_ciclo_dias,
                        dosis_neta=dosis_neta,
                        sistema_manejo=cfg["sistema_manejo"],
                        num_fraccionamientos=apps_sql,
                    )
                    if usa_fracc
                    else []
                )

                ahorros = {}
                if num == 2 and 1 in dosis_por_numero:
                    ahorros["vs_esc1_pct"] = _ahorro_porcentual(dosis_neta, dosis_por_numero[1])
                elif num == 3 and 1 in dosis_por_numero:
                    ahorros["vs_esc1_pct"] = _ahorro_porcentual(dosis_neta, dosis_por_numero[1])
                elif num == 4:
                    if 3 in dosis_por_numero:
                        ahorros["vs_esc3_pct"] = _ahorro_porcentual(dosis_neta, dosis_por_numero[3])
                    if 2 in dosis_por_numero:
                        ahorros["vs_esc2_pct"] = _ahorro_porcentual(dosis_neta, dosis_por_numero[2])
                elif num == 5 and 4 in dosis_por_numero:
                    ahorros["vs_esc4_pct"] = _ahorro_porcentual(dosis_neta, dosis_por_numero[4])

                item_esc = {
                    "numero": num,
                    "codigo": cfg["codigo"],
                    "titulo": cfg["titulo"],
                    "sistema_manejo": cfg["sistema_manejo"],
                    "toma_en_cuenta_suelo": usa_suelo,
                    "tiene_fraccionamiento": usa_fracc,
                    "num_fraccionamientos_aplicado": apps_sql,
                    "tiene_mo_bioles": usa_mo_bioles,
                    "dosis_neta_kg_ha": dosis_neta,
                    "ahorros": ahorros,
                    "etapas_fenologicas": etapas_fenologicas,
                    "balance": [
                        {
                            k: (float(v) if str(type(v)).find("Decimal") != -1 else v)
                            for k, v in r.items()
                        }
                        for r in balance_rows
                    ],
                    "plan_productos": productos,
                }

                if usa_mo_bioles:
                    item_esc["manejo_mo_bioles"] = {
                        "mo_sugerida_t_ha": regla_mo["mo_sugerida_t_ha"],
                        "mo_maxima_t_ha": regla_mo["mo_maxima_t_ha"],
                        "biol_sugerido_l_ha": regla_mo["biol_sugerido_l_ha"],
                        "reduccion_adicional_vs_esc4_pct": regla_mo["reduccion_adicional_pct"],
                        "reduccion_mediano_plazo_orientativa_pct": regla_mo["reduccion_mediano_plazo_pct"],
                        "etapas_mo_bioles": _etapas_mo_bioles(tipo_ciclo, regla_mo),
                        "nota_horizonte": (
                            "A mediano/largo plazo el sostenimiento de MO y bioles mejora retención y "
                            "mineralización activada por la microbiota, pero requiere mantener el aporte "
                            "orgánico/biológico y vigilar el balance de extracción del cultivo."
                        ),
                    }

                escenarios_salida.append(item_esc)
                
            return {
                "lote": suelo["nombre_lote"],
                "productor": suelo.get("nombre_productor"),
                "textura_usda": suelo["clase_textural_calculada"],
                "grupo_textural": suelo.get("grupo_textural_calculado"),
                "cultivo": cultivo["especie"],
                "tipo_ciclo": tipo_ciclo,
                "escenarios_omitidos_por_ciclo_largo": [1, 2] if tipo_ciclo == "LARGO" else [],
                "rendimiento_objetivo_t_ha": rendimiento_objetivo_t_ha,
                "escenarios": escenarios_salida,
            }
                
def _extraer_numero(row: dict, candidatos: list[str], default: float = 0.0) -> float:
    for col in candidatos:
        if col in row and row[col] is not None:
            try:
                return float(row[col])
            except (TypeError, ValueError):
                pass
    return default


def _extraer_texto(row: dict, candidatos: list[str], default: str = "") -> str:
    for col in candidatos:
        if col in row and row[col] is not None and str(row[col]).strip() != "":
            return str(row[col]).strip()
    return default


def _obtener_cronograma_fenologico(
    conn,
    cur,
    cultivo_id: str,
    duracion_ciclo_dias: int,
    dosis_neta: dict[str, float],
    sistema_manejo: str,
    num_fraccionamientos: int,
) -> list[dict]:
    req_n = float(dosis_neta.get("N", 0.0) or 0.0)
    req_p = float(dosis_neta.get("P2O5", 0.0) or 0.0)
    req_k = float(dosis_neta.get("K2O", 0.0) or 0.0)

    raw_rows = []
    try:
        cur.execute(
            """
            SELECT *
            FROM public.fn_generar_cronograma_fenologico(
                p_cultivo_id := %s::uuid,
                p_duracion_ciclo_dias := %s::integer,
                p_dosis_n_kg_ha := %s::numeric,
                p_dosis_p2o5_kg_ha := %s::numeric,
                p_dosis_k2o_kg_ha := %s::numeric,
                p_sistema_manejo := %s::varchar
            );
            """,
            (cultivo_id, duracion_ciclo_dias, req_n, req_p, req_k, sistema_manejo),
        )
        raw_rows = cur.fetchall() or []
    except psycopg.Error:
        conn.rollback()
        raw_rows = []

    if raw_rows:
        normalizadas = []
        total_etapas = len(raw_rows)

        for idx, r in enumerate(raw_rows):
            etapa = _extraer_texto(
                r,
                ["etapa", "etapa_fenologica", "fase", "nombre_etapa", "descripcion"],
                f"Etapa {idx + 1}",
            )
            dia_val = _extraer_numero(
                r,
                ["dia_estimado", "dia", "dia_aplicacion", "dias_despues_siembra", "dds_num", "dia_ciclo"],
                -1.0,
            )
            if dia_val < 0:
                frac_pos = (idx + 0.15) / max(1, total_etapas)
                dia_est = max(1, int(round(duracion_ciclo_dias * frac_pos)))
            else:
                dia_est = max(1, int(round(dia_val)))

            dds_str = _extraer_texto(r, ["dds", "rango_dds", "momento", "ventana"], f"{dia_est} DDS")

            n_val = _extraer_numero(r, ["n_kg_ha", "dosis_n_kg_ha", "dosis_n", "n", "aporte_n_kg_ha"], 0.0)
            p_val = _extraer_numero(r, ["p2o5_kg_ha", "dosis_p2o5_kg_ha", "dosis_p2o5", "p2o5", "p_kg_ha"], 0.0)
            k_val = _extraer_numero(r, ["k2o5_kg_ha", "k2o_kg_ha", "dosis_k2o_kg_ha", "dosis_k2o", "k2o", "k_kg_ha"], 0.0)

            pct_n = _extraer_numero(r, ["pct_n", "porcentaje_n", "prop_n", "peso_n"], 0.0)
            pct_p = _extraer_numero(r, ["pct_p2o5", "porcentaje_p2o5", "pct_p", "prop_p", "peso_p"], 0.0)
            pct_k = _extraer_numero(r, ["pct_k2o", "porcentaje_k2o", "pct_k2o5", "prop_k", "peso_k"], 0.0)

            fuente = _extraer_texto(
                r,
                ["fuente_sugerida", "fuente", "producto_sugerido", "fertilizante_sugerido"],
                f"Fraccionamiento {idx + 1} ({sistema_manejo})",
            )
            justif = _extraer_texto(
                r,
                ["justificacion", "observaciones", "recomendacion", "detalle"],
                "Aplicación sincronizada con demanda fenológica",
            )

            normalizadas.append(
                {
                    "etapa": etapa,
                    "dds": dds_str,
                    "dia_estimado": dia_est,
                    "n_kg_ha": round(n_val, 2),
                    "p2o5_kg_ha": round(p_val, 2),
                    "k2o5_kg_ha": round(k_val, 2),
                    "_pct_n": pct_n,
                    "_pct_p": pct_p,
                    "_pct_k": pct_k,
                    "fuente_sugerida": fuente,
                    "justificacion": justif,
                }
            )

        sum_n = sum(x["n_kg_ha"] for x in normalizadas)
        sum_p = sum(x["p2o5_kg_ha"] for x in normalizadas)
        sum_k = sum(x["k2o5_kg_ha"] for x in normalizadas)

        pesos_def = [
            (0.25, 0.50, 0.25),
            (0.45, 0.35, 0.35),
            (0.30, 0.15, 0.40),
        ]

        for idx, item in enumerate(normalizadas):
            w_def = pesos_def[idx % len(pesos_def)]

            if req_n > 0 and sum_n == 0:
                if item["_pct_n"] > 0:
                    tot_pn = sum(x["_pct_n"] for x in normalizadas) or 100.0
                    item["n_kg_ha"] = round(req_n * (item["_pct_n"] / tot_pn), 2)
                else:
                    tot_wn = sum(pesos_def[i % len(pesos_def)][0] for i in range(len(normalizadas))) or 1.0
                    item["n_kg_ha"] = round(req_n * (w_def[0] / tot_wn), 2)

            if req_p > 0 and sum_p == 0:
                if item["_pct_p"] > 0:
                    tot_pp = sum(x["_pct_p"] for x in normalizadas) or 100.0
                    item["p2o5_kg_ha"] = round(req_p * (item["_pct_p"] / tot_pp), 2)
                else:
                    tot_wp = sum(pesos_def[i % len(pesos_def)][1] for i in range(len(normalizadas))) or 1.0
                    item["p2o5_kg_ha"] = round(req_p * (w_def[1] / tot_wp), 2)

            if req_k > 0 and sum_k == 0:
                if item["_pct_k"] > 0:
                    tot_pk = sum(x["_pct_k"] for x in normalizadas) or 100.0
                    item["k2o5_kg_ha"] = round(req_k * (item["_pct_k"] / tot_pk), 2)
                else:
                    tot_wk = sum(pesos_def[i % len(pesos_def)][2] for i in range(len(normalizadas))) or 1.0
                    item["k2o5_kg_ha"] = round(req_k * (w_def[2] / tot_wk), 2)

            item.pop("_pct_n", None)
            item.pop("_pct_p", None)
            item.pop("_pct_k", None)

        return normalizadas

    n_fracc = max(2, int(num_fraccionamientos or 2))
    etapas_base = [
        ("Establecimiento", 0.25, 0.50, 0.25),
        ("Desarrollo vegetativo", 0.45, 0.35, 0.35),
        ("Reproducción / Llenado", 0.30, 0.15, 0.40),
    ][:n_fracc]

    total_p_n = sum(x[1] for x in etapas_base)
    total_p_p = sum(x[2] for x in etapas_base)
    total_p_k = sum(x[3] for x in etapas_base)

    crono = []
    for idx, (nombre_etapa, pn, pp, pk) in enumerate(etapas_base):
        frac_pos = (idx + 0.15) / len(etapas_base)
        dia_est = max(1, int(round(duracion_ciclo_dias * frac_pos)))
        crono.append(
            {
                "etapa": nombre_etapa,
                "dds": f"{dia_est} DDS",
                "dia_estimado": dia_est,
                "n_kg_ha": round(req_n * (pn / total_p_n), 2),
                "p2o5_kg_ha": round(req_p * (pp / total_p_p), 2),
                "k2o5_kg_ha": round(req_k * (pk / total_p_k), 2),
                "fuente_sugerida": f"Fraccionamiento {idx + 1} ({sistema_manejo})",
                "justificacion": "Sincronización con demanda fenológica y reducción de pérdidas",
            }
        )
    return crono



                

            # Este return va al nivel de `generar_escenarios_fertilizacion` (fuera del `for cfg`, dentro de `with conn.cursor() as cur:`)
            