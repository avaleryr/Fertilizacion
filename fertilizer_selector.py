import json
import os
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")


def _tipos_permitidos(sistema_manejo: str) -> list[str]:
    manejo = (sistema_manejo or "CONVENCIONAL").upper()
    if manejo == "CONVENCIONAL":
        return ["MINERAL"]
    if manejo == "TRANSICION_AGROECOLOGICA":
        return ["ORGANO_MINERAL", "ORGANICA", "MINERAL"]
    return ["ORGANICA", "ORGANO_MINERAL", "BIOFERTILIZANTE"]


def _buscar_mejor_fuente(
    catalogo: list[dict],
    columna_riqueza: str,
    tipos_permitidos: list[str],
) -> dict | None:
    for tipo in tipos_permitidos:
        candidatos = [
            item
            for item in catalogo
            if (item.get("tipo_fuente") or "").upper() == tipo
            and float(item.get(columna_riqueza) or 0.0) > 0
        ]
        if candidatos:
            candidatos.sort(
                key=lambda x: float(x.get(columna_riqueza) or 0.0),
                reverse=True,
            )
            return candidatos[0]
    return None


def recomendar_productos(
    dosis_neta_kg_ha: dict[str, float],
    sistema_manejo: str = "CONVENCIONAL",
    producto_ids_disponibles: list[str] | None = None,
) -> dict:
    """
    Convierte las dosis requeridas de N, P2O5 y K2O (kg/ha) en dosis de productos
    de ref_catalogo_fertilizantes según el sistema de manejo y, opcionalmente,
    restringiendo al subconjunto de productos disponibles seleccionado.
    """
    if not DATABASE_URL:
        raise ValueError("Falta DATABASE_URL en el archivo .env")

    tipos_permitidos = _tipos_permitidos(sistema_manejo)
    ids_filtrados = {str(x).strip() for x in (producto_ids_disponibles or []) if str(x).strip()}

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        catalogo = conn.execute(
            """
            SELECT
                id, nombre_comercial, tipo_fuente, estado_fisico,
                riqueza_n_pct, riqueza_p2o5_pct, riqueza_k2o_pct,
                riqueza_s_pct, riqueza_cao_pct, riqueza_mgo_pct,
                relacion_cn, observaciones_agronomicas
            FROM public.ref_catalogo_fertilizantes;
            """
        ).fetchall()

    if ids_filtrados:
        catalogo = [item for item in catalogo if str(item.get("id")) in ids_filtrados]

    req_n = max(0.0, float(dosis_neta_kg_ha.get("N", 0.0)))
    req_p = max(0.0, float(dosis_neta_kg_ha.get("P2O5", 0.0)))
    req_k = max(0.0, float(dosis_neta_kg_ha.get("K2O", 0.0)))

    recomendaciones = []
    aporte_n_cubierto = 0.0
    aporte_p_cubierto = 0.0
    aporte_k_cubierto = 0.0

    # 1. Fuente para P2O5
    fuente_p = _buscar_mejor_fuente(catalogo, "riqueza_p2o5_pct", tipos_permitidos) if req_p > 0 else None
    if fuente_p:
        liq_p = float(fuente_p["riqueza_p2o5_pct"]) / 100.0
        kg_prod_p = req_p / liq_p
        n_extra = kg_prod_p * (float(fuente_p.get("riqueza_n_pct") or 0.0) / 100.0)
        k_extra = kg_prod_p * (float(fuente_p.get("riqueza_k2o_pct") or 0.0) / 100.0)

        aporte_p_cubierto += req_p
        aporte_n_cubierto += n_extra
        aporte_k_cubierto += k_extra

        recomendaciones.append(
            {
                "objetivo": "P2O5",
                "producto_id": str(fuente_p["id"]),
                "nombre_comercial": fuente_p["nombre_comercial"],
                "tipo_fuente": fuente_p["tipo_fuente"],
                "dosis_producto_kg_ha": round(kg_prod_p, 2),
                "aportes_estimados_kg_ha": {
                    "N": round(n_extra, 2),
                    "P2O5": round(req_p, 2),
                    "K2O": round(k_extra, 2),
                },
                "observaciones": fuente_p.get("observaciones_agronomicas"),
            }
        )

    # 2. Fuente para K2O
    restante_k = max(0.0, req_k - aporte_k_cubierto)
    fuente_k = _buscar_mejor_fuente(catalogo, "riqueza_k2o_pct", tipos_permitidos) if restante_k > 0 else None
    if fuente_k:
        liq_k = float(fuente_k["riqueza_k2o_pct"]) / 100.0
        kg_prod_k = restante_k / liq_k
        n_extra_k = kg_prod_k * (float(fuente_k.get("riqueza_n_pct") or 0.0) / 100.0)
        p_extra_k = kg_prod_k * (float(fuente_k.get("riqueza_p2o5_pct") or 0.0) / 100.0)

        aporte_k_cubierto += restante_k
        aporte_n_cubierto += n_extra_k
        aporte_p_cubierto += p_extra_k

        recomendaciones.append(
            {
                "objetivo": "K2O",
                "producto_id": str(fuente_k["id"]),
                "nombre_comercial": fuente_k["nombre_comercial"],
                "tipo_fuente": fuente_k["tipo_fuente"],
                "dosis_producto_kg_ha": round(kg_prod_k, 2),
                "aportes_estimados_kg_ha": {
                    "N": round(n_extra_k, 2),
                    "P2O5": round(p_extra_k, 2),
                    "K2O": round(restante_k, 2),
                },
                "observaciones": fuente_k.get("observaciones_agronomicas"),
            }
        )

    # 3. Fuente para N
    restante_n = max(0.0, req_n - aporte_n_cubierto)
    fuente_n = _buscar_mejor_fuente(catalogo, "riqueza_n_pct", tipos_permitidos) if restante_n > 0 else None
    if fuente_n:
        liq_n = float(fuente_n["riqueza_n_pct"]) / 100.0
        kg_prod_n = restante_n / liq_n
        p_extra_n = kg_prod_n * (float(fuente_n.get("riqueza_p2o5_pct") or 0.0) / 100.0)
        k_extra_n = kg_prod_n * (float(fuente_n.get("riqueza_k2o_pct") or 0.0) / 100.0)

        aporte_n_cubierto += restante_n
        aporte_p_cubierto += p_extra_n
        aporte_k_cubierto += k_extra_n

        recomendaciones.append(
            {
                "objetivo": "N",
                "producto_id": str(fuente_n["id"]),
                "nombre_comercial": fuente_n["nombre_comercial"],
                "tipo_fuente": fuente_n["tipo_fuente"],
                "dosis_producto_kg_ha": round(kg_prod_n, 2),
                "aportes_estimados_kg_ha": {
                    "N": round(restante_n, 2),
                    "P2O5": round(p_extra_n, 2),
                    "K2O": round(k_extra_n, 2),
                },
                "observaciones": fuente_n.get("observaciones_agronomicas"),
            }
        )

    deficit_no_cubierto = {
        "N": round(max(0.0, req_n - aporte_n_cubierto), 2),
        "P2O5": round(max(0.0, req_p - aporte_p_cubierto), 2),
        "K2O": round(max(0.0, req_k - aporte_k_cubierto), 2),
    }

    return {
        "sistema_manejo": sistema_manejo,
        "filtro_productos_activo": bool(ids_filtrados),
        "requerimiento_neto_kg_ha": {"N": req_n, "P2O5": req_p, "K2O": req_k},
        "productos_recomendados": recomendaciones,
        "balance_cubierto_kg_ha": {
            "N": round(aporte_n_cubierto, 2),
            "P2O5": round(aporte_p_cubierto, 2),
            "K2O": round(aporte_k_cubierto, 2),
        },
        "deficit_no_cubierto_kg_ha": deficit_no_cubierto,
    }


if __name__ == "__main__":
    ejemplo_dosis = {"N": 140.0, "P2O5": 65.0, "K2O": 120.0}
    for manejo in ["CONVENCIONAL", "TRANSICION_AGROECOLOGICA", "REGENERATIVO"]:
        res = recomendar_productos(ejemplo_dosis, sistema_manejo=manejo)
        print(json.dumps(res, indent=2, ensure_ascii=False))