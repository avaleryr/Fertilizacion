import os
from typing import Any
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")


def _get_conn():
    if not DATABASE_URL:
        raise ValueError("Falta DATABASE_URL en el archivo .env")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def clasificar_nivel_mo(mo_pct: float) -> str:
    val = float(mo_pct or 0.0)
    if val < 1.5:
        return "BAJO"
    if val <= 3.0:
        return "MEDIO"
    return "ALTO"


def normalizar_grupo_textural_mo(grupo_textural: str | None) -> str:
    g = (grupo_textural or "MEDIO").strip().upper()
    if g in ("GRUESO", "ARENOSO", "FRANCO_ARENOSO"):
        return "GRUESO"
    if g in ("FINO", "ARCILLOSO", "FRANCO_ARCILLOSO"):
        return "FINO"
    return "MEDIO"


def obtener_regla_mo_bioles(conn, tipo_ciclo: str, grupo_mo: str, nivel_mo: str) -> dict[str, Any]:
    fallback = {
        "tipo_ciclo": tipo_ciclo,
        "grupo_textural": grupo_mo,
        "nivel_mo": nivel_mo,
        "mo_sugerida_t_ha": 3.0 if tipo_ciclo == "LARGO" else 2.5,
        "mo_maxima_t_ha": 5.0 if tipo_ciclo == "LARGO" else 4.0,
        "biol_sugerido_l_ha": 45.0 if tipo_ciclo == "LARGO" else 30.0,
        "reduccion_adicional_pct": 18.0,
        "reduccion_mediano_plazo_pct": 30.0,
        "observaciones": "Regla por defecto de MO y bioles",
    }
    try:
        row = conn.execute(
            """
            SELECT tipo_ciclo, grupo_textural, nivel_mo,
                   mo_sugerida_t_ha, mo_maxima_t_ha, biol_sugerido_l_ha,
                   reduccion_adicional_pct, reduccion_mediano_plazo_pct, observaciones
            FROM public.ref_manejo_mo_bioles
            WHERE tipo_ciclo = %s AND grupo_textural = %s AND nivel_mo = %s
            LIMIT 1;
            """,
            (tipo_ciclo, grupo_mo, nivel_mo),
        ).fetchone()
        return dict(row) if row else fallback
    except psycopg.Error:
        return fallback


def _calcular_dosis_nutrientes(
    demanda_base: dict[str, float],
    aporte_suelo: dict[str, float],
    erf_base: dict[str, float],
    usa_suelo: bool,
    usa_fraccionamiento: bool,
    num_fraccionamientos: int,
    es_fertirriego: bool,
    bono_fracc: float = 0.15,
    factor_reduccion_extra: float = 0.0,
) -> dict[str, float]:
    if not usa_fraccionamiento:
        bono = 0.0
    elif es_fertirriego:
        bono = max(bono_fracc, 0.22)
    elif num_fraccionamientos <= 1:
        bono = 0.0
    elif num_fraccionamientos == 2:
        bono = bono_fracc * 0.85
    elif num_fraccionamientos == 3:
        bono = bono_fracc
    else:
        bono = min(0.25, bono_fracc + (num_fraccionamientos - 3) * 0.02)

    dosis_final: dict[str, float] = {}
    for nut in ("N", "P2O5", "K2O"):
        dem = max(0.0, float(demanda_base.get(nut, 0.0)))
        suelo = max(0.0, float(aporte_suelo.get(nut, 0.0))) if usa_suelo else 0.0
        deficit = max(0.0, dem - suelo)
        erf = min(0.88, max(0.15, float(erf_base.get(nut, 0.50)) + bono))
        dosis = (deficit / erf) * (1.0 - max(0.0, min(0.50, factor_reduccion_extra)))
        dosis_final[nut] = round(max(0.0, dosis), 2)
    return dosis_final


def _ahorro_porcentual(dosis_actual: dict[str, float], dosis_referencia: dict[str, float]) -> dict[str, float]:
    ahorro = {}
    for nut in ("N", "P2O5", "K2O"):
        ref = float(dosis_referencia.get(nut, 0.0))
        act = float(dosis_actual.get(nut, 0.0))
        if ref <= 0:
            ahorro[nut] = 0.0
        else:
            ahorro[nut] = round(max(0.0, ((ref - act) / ref) * 100.0), 1)
    return ahorro


def generar_5_escenarios_desde_datos(
    tipo_ciclo: str,
    grupo_textural: str | None,
    mo_actual_pct: float,
    demanda_cultivo: dict[str, float],
    aporte_suelo: dict[str, float],
    erf_base: dict[str, float],
    num_fraccionamientos: int = 3,
    es_fertirriego: bool = False,
) -> dict[str, Any]:
    ciclo_norm = (tipo_ciclo or "CORTO").strip().upper()
    if ciclo_norm not in ("CORTO", "LARGO"):
        ciclo_norm = "CORTO"

    fracc_efectivo = max(2, int(num_fraccionamientos or 2)) if ciclo_norm == "LARGO" else max(1, int(num_fraccionamientos or 1))
    nivel_mo = clasificar_nivel_mo(mo_actual_pct)
    grupo_mo = normalizar_grupo_textural_mo(grupo_textural)

    with _get_conn() as conn:
        regla_mo = obtener_regla_mo_bioles(conn, ciclo_norm, grupo_mo, nivel_mo)

    escenarios: list[dict[str, Any]] = []

    # Escenarios 1 y 2 solo aplican en cultivos de ciclo corto
    if ciclo_norm == "CORTO":
        esc1_dosis = _calcular_dosis_nutrientes(
            demanda_base=demanda_cultivo,
            aporte_suelo=aporte_suelo,
            erf_base=erf_base,
            usa_suelo=False,
            usa_fraccionamiento=False,
            num_fraccionamientos=1,
            es_fertirriego=False,
        )
        escenarios.append({
            "numero": 1,
            "codigo": "ESC_1_DEMANDA_SIN_FRACC",
            "titulo": "1. Demanda cultivo sin fraccionamiento",
            "aplica": True,
            "usa_suelo": False,
            "usa_fraccionamiento": False,
            "usa_mo_bioles": False,
            "dosis_neta_kg_ha": esc1_dosis,
            "ahorro_vs_anterior_pct": {"N": 0.0, "P2O5": 0.0, "K2O": 0.0},
        })

        esc2_dosis = _calcular_dosis_nutrientes(
            demanda_base=demanda_cultivo,
            aporte_suelo=aporte_suelo,
            erf_base=erf_base,
            usa_suelo=True,
            usa_fraccionamiento=False,
            num_fraccionamientos=1,
            es_fertirriego=False,
        )
        escenarios.append({
            "numero": 2,
            "codigo": "ESC_2_SUELO_SIN_FRACC",
            "titulo": "2. Demanda + suelo sin fraccionamiento",
            "aplica": True,
            "usa_suelo": True,
            "usa_fraccionamiento": False,
            "usa_mo_bioles": False,
            "dosis_neta_kg_ha": esc2_dosis,
            "ahorro_vs_esc1_pct": _ahorro_porcentual(esc2_dosis, esc1_dosis),
        })

    # Escenario 3: Demanda del cultivo con fraccionamiento (sin descontar suelo)
    esc3_dosis = _calcular_dosis_nutrientes(
        demanda_base=demanda_cultivo,
        aporte_suelo=aporte_suelo,
        erf_base=erf_base,
        usa_suelo=False,
        usa_fraccionamiento=True,
        num_fraccionamientos=fracc_efectivo,
        es_fertirriego=es_fertirriego,
        bono_fracc=0.15,
    )
    esc3_item: dict[str, Any] = {
        "numero": 3,
        "codigo": "ESC_3_DEMANDA_CON_FRACC",
        "titulo": "3. Demanda cultivo con fraccionamiento",
        "aplica": True,
        "usa_suelo": False,
        "usa_fraccionamiento": True,
        "usa_mo_bioles": False,
        "num_fraccionamientos_aplicado": fracc_efectivo,
        "dosis_neta_kg_ha": esc3_dosis,
    }
    if ciclo_norm == "CORTO":
        esc3_item["ahorro_vs_esc1_pct"] = _ahorro_porcentual(esc3_dosis, esc1_dosis)
    escenarios.append(esc3_item)

    # Escenario 4: Demanda + aportes del suelo con fraccionamiento
    esc4_dosis = _calcular_dosis_nutrientes(
        demanda_base=demanda_cultivo,
        aporte_suelo=aporte_suelo,
        erf_base=erf_base,
        usa_suelo=True,
        usa_fraccionamiento=True,
        num_fraccionamientos=fracc_efectivo,
        es_fertirriego=es_fertirriego,
        bono_fracc=0.18,
    )
    esc4_item: dict[str, Any] = {
        "numero": 4,
        "codigo": "ESC_4_SUELO_CON_FRACC",
        "titulo": "4. Demanda + suelo con fraccionamiento",
        "aplica": True,
        "usa_suelo": True,
        "usa_fraccionamiento": True,
        "usa_mo_bioles": False,
        "num_fraccionamientos_aplicado": fracc_efectivo,
        "dosis_neta_kg_ha": esc4_dosis,
        "ahorro_vs_esc3_pct": _ahorro_porcentual(esc4_dosis, esc3_dosis),
    }
    if ciclo_norm == "CORTO":
        esc4_item["ahorro_vs_esc2_pct"] = _ahorro_porcentual(esc4_dosis, esc2_dosis)
    escenarios.append(esc4_item)

    # Escenario 5: Suelo + fraccionamiento + MO (t/ha acotada) y bioles (L/ha)
    red_extra_frac = float(regla_mo.get("reduccion_adicional_pct", 18.0)) / 100.0
    esc5_dosis = _calcular_dosis_nutrientes(
        demanda_base=demanda_cultivo,
        aporte_suelo=aporte_suelo,
        erf_base=erf_base,
        usa_suelo=True,
        usa_fraccionamiento=True,
        num_fraccionamientos=fracc_efectivo,
        es_fertirriego=es_fertirriego,
        bono_fracc=0.22,
        factor_reduccion_extra=red_extra_frac,
    )
    escenarios.append({
        "numero": 5,
        "codigo": "ESC_5_SUELO_FRACC_MO_BIOLES",
        "titulo": "5. Suelo + fraccionamiento + MO y bioles",
        "aplica": True,
        "usa_suelo": True,
        "usa_fraccionamiento": True,
        "usa_mo_bioles": True,
        "num_fraccionamientos_aplicado": fracc_efectivo,
        "manejo_mo_bioles": {
            "mo_sugerida_t_ha": float(regla_mo["mo_sugerida_t_ha"]),
            "mo_maxima_t_ha": float(regla_mo["mo_maxima_t_ha"]),
            "biol_sugerido_l_ha": float(regla_mo["biol_sugerido_l_ha"]),
            "reduccion_adicional_vs_esc4_pct": float(regla_mo["reduccion_adicional_pct"]),
            "reduccion_mediano_plazo_orientativa_pct": float(regla_mo["reduccion_mediano_plazo_pct"]),
            "nota_horizonte": (
                "A mediano/largo plazo el sostenimiento de MO y bioles mejora retención y mineralización "
                "activada por la microbiota, pero requiere mantener el aporte orgánico/biológico y vigilar "
                "el balance de extracción para no descapitalizar el suelo."
            ),
        },
        "dosis_neta_kg_ha": esc5_dosis,
        "ahorro_vs_esc4_pct": _ahorro_porcentual(esc5_dosis, esc4_dosis),
    })

    return {
        "tipo_ciclo": ciclo_norm,
        "escenarios_omitidos_por_ciclo_largo": [1, 2] if ciclo_norm == "LARGO" else [],
        "perfil_mo_suelo": {
            "mo_actual_pct": float(mo_actual_pct),
            "nivel_mo": nivel_mo,
            "grupo_textural_mo": grupo_mo,
        },
        "escenarios": escenarios,
    }