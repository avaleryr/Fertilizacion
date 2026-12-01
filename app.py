import json
import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from agronomy_engine import generar_escenarios_fertilizacion, generar_y_guardar_plan

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

app = FastAPI(title="Motor Agronómico de Fertilización — Interfaz Interactiva")

FACTORES_A_PPM_DEFAULT = {
    ("N", "ppm"): 1.0,
    ("N", "pct"): 10000.0,
    ("P", "ppm"): 1.0,
    ("P", "pct"): 10000.0,
    ("K", "ppm"): 1.0,
    ("K", "cmol_kg"): 39.1,
    ("K", "pct"): 10000.0,
    ("Ca", "ppm"): 1.0,
    ("Ca", "cmol_kg"): 200.4,
    ("Ca", "pct"): 10000.0,
    ("Mg", "ppm"): 1.0,
    ("Mg", "cmol_kg"): 121.55,
    ("Mg", "pct"): 10000.0,
    ("S", "ppm"): 1.0,
    ("S", "pct"): 10000.0,
    ("Cu", "ppm"): 1.0,
    ("Cu", "pct"): 10000.0,
    ("Mn", "ppm"): 1.0,
    ("Mn", "pct"): 10000.0,
    ("Fe", "ppm"): 1.0,
    ("Fe", "pct"): 10000.0,
    ("Zn", "ppm"): 1.0,
    ("Zn", "pct"): 10000.0,
}

METODOS_DEFAULT = {
    ("N", "disponible"): "N_Mineral_NO3_NH4",
    ("N", "total"): "Kjeldahl_Total",
    ("P", "disponible"): "Olsen",
    ("P", "extractable"): "Mehlich_3",
    ("P", "total"): "Digestion_Total",
    ("K", "intercambiable"): "AmAcetato_1M",
    ("K", "disponible"): "AmAcetato_1M",
    ("K", "total"): "Digestion_Total",
    ("Ca", "intercambiable"): "AmAcetato_1M",
    ("Ca", "disponible"): "AmAcetato_1M",
    ("Ca", "total"): "Digestion_Total",
    ("Mg", "intercambiable"): "AmAcetato_1M",
    ("Mg", "disponible"): "AmAcetato_1M",
    ("Mg", "total"): "Digestion_Total",
    ("S", "disponible"): "Fosfato_Monocalcico",
    ("S", "total"): "Digestion_Total",
    ("Cu", "disponible"): "DTPA",
    ("Cu", "total"): "Digestion_Total",
    ("Mn", "disponible"): "DTPA",
    ("Mn", "total"): "Digestion_Total",
    ("Fe", "disponible"): "DTPA",
    ("Fe", "total"): "Digestion_Total",
    ("Zn", "disponible"): "DTPA",
    ("Zn", "total"): "Digestion_Total",
}


class PlanRequest(BaseModel):
    analisis_suelo_id: str
    cultivo_id: str
    rendimiento_objetivo_t_ha: float = Field(gt=0)
    duracion_ciclo_dias: int = Field(default=120, gt=0)
    num_fraccionamientos: int = Field(default=3, ge=1)
    es_fertirriego: bool = False
    sistema_manejo: str = "CONVENCIONAL"
    enmienda_kg_ha: float = Field(default=0.0, ge=0)
    enmienda_n_pct: float = Field(default=0.0, ge=0)
    enmienda_p2o5_pct: float = Field(default=0.0, ge=0)
    enmienda_k2o_pct: float = Field(default=0.0, ge=0)
    enmienda_cn: float | None = None
    producto_ids_disponibles: list[str] | None = None


class EscenariosRequest(BaseModel):
    analisis_suelo_id: str
    cultivo_id: str
    rendimiento_objetivo_t_ha: float = Field(gt=0)
    duracion_ciclo_dias: int = Field(default=120, gt=0)
    num_fraccionamientos: int = Field(default=3, ge=1)
    es_fertirriego: bool = False
    enmienda_kg_ha: float = Field(default=0.0, ge=0)
    enmienda_n_pct: float = Field(default=0.0, ge=0)
    enmienda_p2o5_pct: float = Field(default=0.0, ge=0)
    enmienda_k2o_pct: float = Field(default=0.0, ge=0)
    enmienda_cn: float | None = None
    producto_ids_disponibles: list[str] | None = None


class NutrienteInput(BaseModel):
    valor: float | None = Field(default=None, ge=0)
    unidad: str = "ppm"
    tipo_fraccion: str = "disponible"
    metodo: str | None = None


class SueloCreateRequest(BaseModel):
    nombre_lote: str
    nombre_productor: str | None = None
    zona: str | None = None
    parroquia: str | None = None
    municipio: str | None = None
    estado: str | None = None
    utm_este: float | None = None
    utm_norte: float | None = None
    utm_huso: str | None = "18N"

    profundidad_cm: float = Field(default=20.0, gt=0)
    arena_pct: float = Field(ge=0, le=100)
    limo_pct: float = Field(ge=0, le=100)
    arcilla_pct: float = Field(ge=0, le=100)
    mo_actual_pct: float = Field(ge=0)
    mo_meta_pct: float = Field(default=3.0, ge=0)
    ph_agua: float = Field(default=6.5, gt=0, lt=14)
    cic_meq_100g: float = Field(default=15.0, ge=0)

    nutrientes: dict[str, NutrienteInput] = Field(default_factory=dict)


def get_conn():
    if not DATABASE_URL:
        raise HTTPException(status_code=500, detail="Falta DATABASE_URL en .env")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def _normalizar_nutriente(elemento: str, item: NutrienteInput) -> dict | None:
    if item.valor is None:
        return None
    unidad = (item.unidad or "ppm").strip()
    if unidad in ("cmol(+)/kg", "meq_100g", "meq/100g"):
        unidad = "cmol_kg"
    fraccion = (item.tipo_fraccion or "disponible").strip().lower()
    factor = FACTORES_A_PPM_DEFAULT.get((elemento, unidad), 10000.0 if unidad == "pct" else 1.0)
    valor_ppm = round(float(item.valor) * factor, 2)
    metodo = item.metodo or METODOS_DEFAULT.get((elemento, fraccion), "Estandar")

    return {
        "valor": valor_ppm,
        "unidad": "ppm",
        "tipo_fraccion": fraccion,
        "metodo": metodo,
        "valor_original": round(float(item.valor), 4),
        "unidad_original": unidad,
    }


@app.get("/api/fertilizantes")
def listar_fertilizantes():
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT id, nombre_comercial, tipo_fuente, estado_fisico,
                   riqueza_n_pct, riqueza_p2o5_pct, riqueza_k2o_pct
            FROM public.ref_catalogo_fertilizantes
            ORDER BY tipo_fuente ASC, nombre_comercial ASC;
            """
        ).fetchall()


@app.get("/api/reglas-conversion")
def obtener_reglas_conversion():
    fallback_reglas = [
        {"elemento": "N", "grupo_textural": "TODOS", "metodo_analitico": "N_Mineral_NO3_NH4", "unidad_entrada": "ppm", "tipo_fraccion": "disponible", "factor_a_ppm": 1.0, "factor_disponibilidad": 1.0, "observaciones": "N mineral asimilable"},
        {"elemento": "N", "grupo_textural": "TODOS", "metodo_analitico": "Kjeldahl_Total", "unidad_entrada": "pct", "tipo_fraccion": "total", "factor_a_ppm": 10000.0, "factor_disponibilidad": 0.03, "observaciones": "N total; fracción mineralizable en ciclo ~3%"},
        {"elemento": "N", "grupo_textural": "TODOS", "metodo_analitico": "Kjeldahl_Total", "unidad_entrada": "ppm", "tipo_fraccion": "total", "factor_a_ppm": 1.0, "factor_disponibilidad": 0.03, "observaciones": "N total en ppm; fracción mineralizable ~3%"},
        {"elemento": "P", "grupo_textural": "TODOS", "metodo_analitico": "Olsen", "unidad_entrada": "ppm", "tipo_fraccion": "disponible", "factor_a_ppm": 1.0, "factor_disponibilidad": 1.0, "observaciones": "P disponible"},
        {"elemento": "P", "grupo_textural": "TODOS", "metodo_analitico": "Digestion_Total", "unidad_entrada": "ppm", "tipo_fraccion": "total", "factor_a_ppm": 1.0, "factor_disponibilidad": 0.05, "observaciones": "P total; fracción lábil inmediata ~5%"},
        {"elemento": "P", "grupo_textural": "TODOS", "metodo_analitico": "Digestion_Total", "unidad_entrada": "pct", "tipo_fraccion": "total", "factor_a_ppm": 10000.0, "factor_disponibilidad": 0.05, "observaciones": "P total (%); fracción lábil ~5%"},
        {"elemento": "K", "grupo_textural": "TODOS", "metodo_analitico": "AmAcetato_1M", "unidad_entrada": "cmol_kg", "tipo_fraccion": "intercambiable", "factor_a_ppm": 39.1, "factor_disponibilidad": 1.0, "observaciones": "K intercambiable (cmol/kg)"},
        {"elemento": "K", "grupo_textural": "TODOS", "metodo_analitico": "AmAcetato_1M", "unidad_entrada": "ppm", "tipo_fraccion": "disponible", "factor_a_ppm": 1.0, "factor_disponibilidad": 1.0, "observaciones": "K disponible (ppm)"},
        {"elemento": "K", "grupo_textural": "TODOS", "metodo_analitico": "Digestion_Total", "unidad_entrada": "pct", "tipo_fraccion": "total", "factor_a_ppm": 10000.0, "factor_disponibilidad": 0.02, "observaciones": "K total; reserva estructural (~2% disponible)"},
        {"elemento": "Ca", "grupo_textural": "TODOS", "metodo_analitico": "AmAcetato_1M", "unidad_entrada": "cmol_kg", "tipo_fraccion": "intercambiable", "factor_a_ppm": 200.4, "factor_disponibilidad": 0.9, "observaciones": "1 cmol(+)/kg Ca = 200.4 ppm"},
        {"elemento": "Mg", "grupo_textural": "TODOS", "metodo_analitico": "AmAcetato_1M", "unidad_entrada": "cmol_kg", "tipo_fraccion": "intercambiable", "factor_a_ppm": 121.55, "factor_disponibilidad": 0.9, "observaciones": "1 cmol(+)/kg Mg = 121.55 ppm"},
    ]
    try:
        with get_conn() as conn:
            filas = conn.execute(
                """
                SELECT elemento, grupo_textural, metodo_analitico, unidad_entrada,
                       tipo_fraccion, factor_a_ppm, factor_disponibilidad, observaciones
                FROM public.ref_relacion_disponibilidad_nutrientes;
                """
            ).fetchall()
            return filas or fallback_reglas
    except psycopg.Error:
        return fallback_reglas


@app.get("/api/suelos")
def listar_suelos():
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT id, nombre_lote, nombre_productor, zona, parroquia, municipio, estado,
                   utm_este, utm_norte, utm_huso,
                   clase_textural_calculada, grupo_textural_calculado,
                   mo_actual_pct, ph_agua, nutrientes_json, created_at
            FROM public.analisis_suelos
            ORDER BY created_at DESC
            LIMIT 50;
            """
        ).fetchall()


@app.post("/api/suelos")
def crear_suelo(data: SueloCreateRequest):
    if abs((data.arena_pct + data.limo_pct + data.arcilla_pct) - 100.0) > 0.5:
        raise HTTPException(
            status_code=400,
            detail="La suma de arena, limo y arcilla debe ser 100%.",
        )

    nutrientes_db: dict = {}
    for elemento, item in data.nutrientes.items():
        norm = _normalizar_nutriente(elemento, item)
        if norm is not None:
            clave_db = "N_mineral" if elemento == "N" else elemento
            nutrientes_db[clave_db] = norm

    with get_conn() as conn:
        row = conn.execute(
            """
            INSERT INTO public.analisis_suelos (
                nombre_lote, nombre_productor, zona, parroquia, municipio, estado,
                utm_este, utm_norte, utm_huso,
                profundidad_cm, arena_pct, limo_pct, arcilla_pct,
                mo_actual_pct, mo_meta_pct, ph_agua, cic_meq_100g, nutrientes_json
            )
            VALUES (
                %s::varchar, %s::varchar, %s::varchar, %s::varchar, %s::varchar, %s::varchar,
                %s::numeric, %s::numeric, %s::varchar,
                %s::numeric, %s::numeric, %s::numeric, %s::numeric,
                %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::jsonb
            )
            RETURNING id, nombre_lote, nombre_productor, municipio, estado,
                      clase_textural_calculada, grupo_textural_calculado, mo_actual_pct, ph_agua, nutrientes_json;
            """,
            (
                data.nombre_lote,
                data.nombre_productor,
                data.zona,
                data.parroquia,
                data.municipio,
                data.estado,
                data.utm_este,
                data.utm_norte,
                data.utm_huso or "18N",
                data.profundidad_cm,
                data.arena_pct,
                data.limo_pct,
                data.arcilla_pct,
                data.mo_actual_pct,
                data.mo_meta_pct,
                data.ph_agua,
                data.cic_meq_100g,
                json.dumps(nutrientes_db),
            ),
        ).fetchone()
        conn.commit()

    return row


@app.get("/api/cultivos")
def listar_cultivos():
    with get_conn() as conn:
        try:
            filas = conn.execute(
                """
                SELECT id, especie, variedad, rendimiento_referencia_t_ha,
                       tipo_ciclo, duracion_ciclo_dias, frecuencia_cosecha, etiqueta_rendimiento
                FROM public.ref_cultivos_necesidades
                ORDER BY especie ASC;
                """
            ).fetchall()
        except psycopg.Error:
            filas = conn.execute(
                """
                SELECT id, especie, variedad, rendimiento_referencia_t_ha
                FROM public.ref_cultivos_necesidades
                ORDER BY especie ASC;
                """
            ).fetchall()

        for f in filas:
            tipo = (f.get("tipo_ciclo") or "CORTO").strip().upper()
            f["tipo_ciclo"] = tipo if tipo in ("CORTO", "LARGO") else "CORTO"
            f["duracion_ciclo_dias"] = int(f.get("duracion_ciclo_dias") or (365 if f["tipo_ciclo"] == "LARGO" else 120))
            f["frecuencia_cosecha"] = f.get("frecuencia_cosecha") or ("ANUAL" if f["tipo_ciclo"] == "LARGO" else "AL_CIERRE")
            f["etiqueta_rendimiento"] = f.get("etiqueta_rendimiento") or ("t/ha/año" if f["tipo_ciclo"] == "LARGO" else "t/ha (a cosecha)")
            f["rendimiento_referencia_t_ha"] = float(f.get("rendimiento_referencia_t_ha") or 8.0)
        return filas


@app.get("/api/planes")
def listar_planes():
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT id, sistema_manejo, rendimiento_objetivo_t_ha,
                   num_fraccionamientos, estado, created_at, resultado_json
            FROM public.planes_fertilizacion
            ORDER BY created_at DESC
            LIMIT 15;
            """
        ).fetchall()


@app.post("/api/planes")
def crear_plan(payload: PlanRequest):
    try:
        return generar_y_guardar_plan(
            analisis_suelo_id=payload.analisis_suelo_id,
            cultivo_id=payload.cultivo_id,
            rendimiento_objetivo_t_ha=payload.rendimiento_objetivo_t_ha,
            duracion_ciclo_dias=payload.duracion_ciclo_dias,
            num_fraccionamientos=payload.num_fraccionamientos,
            es_fertirriego=payload.es_fertirriego,
            sistema_manejo=payload.sistema_manejo,
            enmienda_kg_ha=payload.enmienda_kg_ha,
            enmienda_n_pct=payload.enmienda_n_pct,
            enmienda_p2o5_pct=payload.enmienda_p2o5_pct,
            enmienda_k2o_pct=payload.enmienda_k2o_pct,
            enmienda_cn=payload.enmienda_cn,
            producto_ids_disponibles=payload.producto_ids_disponibles,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except psycopg.Error as exc:
        raise HTTPException(status_code=500, detail=f"Error de base de datos: {exc}")


@app.post("/api/escenarios")
def crear_escenarios(payload: EscenariosRequest):
    try:
        return generar_escenarios_fertilizacion(
            analisis_suelo_id=payload.analisis_suelo_id,
            cultivo_id=payload.cultivo_id,
            rendimiento_objetivo_t_ha=payload.rendimiento_objetivo_t_ha,
            duracion_ciclo_dias=payload.duracion_ciclo_dias,
            num_fraccionamientos=payload.num_fraccionamientos,
            es_fertirriego=payload.es_fertirriego,
            enmienda_kg_ha=payload.enmienda_kg_ha,
            enmienda_n_pct=payload.enmienda_n_pct,
            enmienda_p2o5_pct=payload.enmienda_p2o5_pct,
            enmienda_k2o_pct=payload.enmienda_k2o_pct,
            enmienda_cn=payload.enmienda_cn,
            producto_ids_disponibles=payload.producto_ids_disponibles,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except psycopg.Error as exc:
        raise HTTPException(status_code=500, detail=f"Error de base de datos: {exc}")


@app.get("/", response_class=HTMLResponse)
def interfaz_interactiva():
    return """
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <title>Asistente de Fertilización Agronómica</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: 'Segoe UI', Arial, sans-serif; max-width: 1280px; margin: 24px auto; padding: 0 16px; background: #f3f6f4; color: #1e293b; }
    header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 18px; }
    h1 { margin: 0; font-size: 24px; color: #14532d; }
    h3.sec { margin: 18px 0 10px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.04em; color: #166534; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }
    .sub { margin: 4px 0 0; color: #475569; font-size: 14px; }
    .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px; margin-bottom: 18px; box-shadow: 0 1px 2px rgba(0,0,0,0.04); }
    .card h2 { margin: 0 0 12px; font-size: 17px; color: #0f172a; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; }
    .nut-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 12px; }
    .nut-box { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px; }
    .nut-head { display: flex; justify-content: space-between; align-items: center; font-size: 13px; font-weight: 700; color: #1e293b; margin-bottom: 6px; }
    .row-inline { display: flex; gap: 6px; }
    .row-inline input { flex: 1; min-width: 75px; }
    .row-inline select { width: auto; max-width: 125px; font-size: 12px; padding: 7px 6px; }
    label { display: flex; flex-direction: column; font-size: 13px; font-weight: 600; gap: 5px; color: #334155; }
    input, select { padding: 8px 10px; border: 1px solid #cbd5e1; border-radius: 7px; font-size: 14px; background: #fff; }
    .btn { background: #15803d; color: #fff; border: none; padding: 10px 16px; border-radius: 7px; font-size: 14px; font-weight: 600; cursor: pointer; }
    .btn:hover { background: #166534; }
    .btn-secondary { background: #334155; color: #fff; border: none; padding: 10px 14px; border-radius: 7px; font-size: 14px; font-weight: 600; cursor: pointer; }
    .btn-secondary:hover { background: #1e293b; }
    .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-bottom: 14px; }
    .kpi { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; }
    .kpi .lbl { font-size: 12px; color: #64748b; }
    .kpi .val { font-size: 18px; font-weight: 700; color: #0f172a; margin-top: 2px; }
    table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 13px; }
    th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
    th { background: #f1f5f9; font-weight: 700; color: #1e293b; }
    .badge { display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; background: #dcfce7; color: #166534; }
    .badge-warn { background: #fef3c7; color: #92400e; }
    .badge-info { background: #e0f2fe; color: #075985; }
    .prod-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; margin-top: 10px; }
    .prod-card { border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; background: #fafafa; }
    .prod-card .title { font-weight: 700; font-size: 14px; color: #0f172a; }
    .prod-card .dose { font-size: 18px; font-weight: 800; color: #15803d; margin: 6px 0; }
    details summary { cursor: pointer; font-weight: 600; color: #475569; font-size: 13px; margin-top: 12px; }
    pre { background: #0f172a; color: #e2e8f0; padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 12px; }
    .hidden { display: none; }
    .msg { font-size: 13px; margin-top: 8px; color: #15803d; font-weight: 600; }
    .hint { font-size: 11px; color: #475569; font-weight: 500; margin-top: 2px; display: inline; }
    .hint-total { color: #b45309; font-weight: 700; }
    .box-mo { background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 8px; padding: 12px; margin-top: 12px; font-size: 13px; }
    .box-fen { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; margin-top: 12px; font-size: 13px; }
    .fert-box { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; margin-top: 6px; }
    .fert-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 8px; margin-top: 8px; max-height: 190px; overflow-y: auto; }
    .fert-item { display: flex; align-items: flex-start; gap: 8px; font-size: 12px; font-weight: 500; background: #fff; border: 1px solid #e2e8f0; border-radius: 6px; padding: 7px 9px; cursor: pointer; }
    .fert-item input { margin-top: 2px; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Planificador Agronómico de Fertilización</h1>
      <p class="sub">Fracciones de suelo, ciclo corto/largo, fertilizantes disponibles, escenarios progresivos y etapas fenológicas</p>
    </div>
    <button class="btn-secondary" type="button" onclick="toggleNuevoSuelo()">+ Nuevo análisis de suelo</button>
  </header>

  <div id="nuevoSueloCard" class="card hidden">
    <h2>Registrar nuevo análisis de suelo</h2>
    <form id="sueloForm">
      <h3 class="sec">1. Identificación, ubicación y coordenadas UTM</h3>
      <div class="grid">
        <label>Nombre del lote <input type="text" id="sNombre" value="Lote Sur" required /></label>
        <label>Nombre del productor <input type="text" id="sProductor" placeholder="Ej. Juan Pérez" /></label>
        <label>Zona / Sector <input type="text" id="sZona" placeholder="Ej. Valle Alto" /></label>
        <label>Parroquia <input type="text" id="sParroquia" placeholder="Ej. Matriz" /></label>
        <label>Municipio <input type="text" id="sMunicipio" placeholder="Ej. Libertador" /></label>
        <label>Estado / Provincia <input type="text" id="sEstado" placeholder="Ej. Mérida" /></label>
        <label>UTM Este (X) <input type="number" step="0.01" id="sUtmEste" placeholder="Ej. 274500.00" /></label>
        <label>UTM Norte (Y) <input type="number" step="0.01" id="sUtmNorte" placeholder="Ej. 948200.00" /></label>
        <label>Huso UTM <input type="text" id="sUtmHuso" value="18N" placeholder="Ej. 18N / 19N" /></label>
      </div>

      <h3 class="sec">2. Propiedades físicas y químicas básicas</h3>
      <div class="grid">
        <label>Profundidad (cm) <input type="number" step="1" id="sProf" value="20" oninput="actualizarTodosHints()" required /></label>
        <label>Arena (%) <input type="number" step="0.1" id="sArena" value="25" required /></label>
        <label>Limo (%) <input type="number" step="0.1" id="sLimo" value="40" required /></label>
        <label>Arcilla (%) <input type="number" step="0.1" id="sArcilla" value="35" required /></label>
        <label>MO actual (%) <input type="number" step="0.1" id="sMo" value="2.0" required /></label>
        <label>pH agua <input type="number" step="0.1" id="sPh" value="6.0" required /></label>
        <label>CIC (meq/100g) <input type="number" step="0.1" id="sCic" value="10.0" required /></label>
      </div>

      <h3 class="sec">3. Macronutrientes y bases (elige Fracción: Disponible / Intercambiable / Total)</h3>
      <div class="nut-grid" id="macroNutGrid"></div>

      <h3 class="sec">4. Azufre y micronutrientes (opcionales)</h3>
      <div class="nut-grid" id="microNutGrid"></div>

      <div style="margin-top: 14px; display:flex; align-items:center; gap:12px; flex-wrap:wrap;">
        <button class="btn" type="submit">Guardar lote</button>
        <div id="sueloMsg" class="msg"></div>
      </div>
    </form>
  </div>

  <div class="card">
    <h2>1. Configurar plan de fertilización</h2>
    <form id="planForm" class="grid">
      <label>
        Lote / Análisis de suelo
        <select id="sueloSelect" required onchange="mostrarResumenNutrientesLote()"></select>
      </label>
      <label>
        Cultivo
        <select id="cultivoSelect" required></select>
      </label>

      <label>
        Rendimiento objetivo <span id="lblRendUnidad" class="hint">(t/ha · editable)</span>
        <input type="number" step="0.1" id="rendimiento" value="8.0" required />
      </label>
      <label>
        Duración del ciclo (días) <span id="lblCicloTipo" class="hint">(teórica · editable)</span>
        <input type="number" id="ciclo" value="120" required />
      </label>
      <div id="infoCicloCultivo" style="grid-column: 1 / -1; font-size: 12px; color: #334155; display: flex; align-items: center; gap: 10px; flex-wrap: wrap;"></div>

      <label>
        Fraccionamientos
        <input type="number" id="fracc" value="3" min="1" required />
      </label>
      <label>
        Sistema de manejo (plan individual)
        <select id="manejo">
          <option value="CONVENCIONAL">CONVENCIONAL</option>
          <option value="TRANSICION_AGROECOLOGICA" selected>TRANSICION_AGROECOLOGICA</option>
          <option value="REGENERATIVO">REGENERATIVO</option>
        </select>
      </label>
      <label>
        Enmienda orgánica (kg/ha)
        <input type="number" step="10" id="enmKg" value="0" />
      </label>
      <label style="flex-direction: row; align-items: center; gap: 8px; margin-top: 20px;">
        <input type="checkbox" id="fertirriego" />
        Es fertirriego
      </label>

      <div style="grid-column: 1 / -1;" class="fert-box">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
          <div>
            <strong>Fertilizantes disponibles para las sugerencias</strong>
            <span class="hint">(si no marcas ninguno, se evalúa todo el catálogo)</span>
          </div>
          <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
            <span id="fertResumenCount" class="badge">Todos disponibles</span>
            <button type="button" class="btn-secondary" style="padding:4px 10px; font-size:12px;" onclick="marcarTodosFertilizantes(true)">Marcar todos</button>
            <button type="button" class="btn-secondary" style="padding:4px 10px; font-size:12px;" onclick="marcarTodosFertilizantes(false)">Limpiar selección</button>
          </div>
        </div>
        <div id="fertilizantesChecklist" class="fert-grid"></div>
      </div>

      <div id="loteNutrientesResumen" style="grid-column: 1 / -1; font-size: 12px; color: #334155;"></div>

      <div style="grid-column: 1 / -1; display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
        <button class="btn" type="submit">Calcular y guardar plan</button>
        <button class="btn-secondary" type="button" onclick="generarComparativaEscenarios()">Comparar escenarios con el productor</button>
        <select id="planesPrevios" style="max-width: 340px;" onchange="cargarPlanPrevio()">
          <option value="">-- Ver plan guardado anterior --</option>
        </select>
      </div>
    </form>
  </div>

  <div id="escenariosPanel" class="card hidden">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
      <h2 style="margin:0;">Comparativa de escenarios para el productor</h2>
      <span id="escenariosMeta" class="badge"></span>
    </div>
    <div id="escenariosAvisoCiclo" style="margin-top: 8px; font-size: 12px; color: #475569;"></div>
    <div style="overflow-x:auto; margin-top:10px;">
      <table>
        <thead>
          <tr id="escenariosHead"></tr>
        </thead>
        <tbody id="escenariosBody"></tbody>
      </table>
    </div>

    <div id="detalleFenologicoBox" class="box-fen hidden">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <strong>Etapas fenológicas sugeridas de aplicación (Escenarios 3, 4 y 5)</strong>
        <div style="display:flex; align-items:center; gap:8px;">
          <label style="flex-direction:row; align-items:center; gap:6px; font-size:12px; margin:0;">
            Ver escenario:
            <select id="escFenSelect" style="padding:5px 8px; font-size:12px;" onchange="renderEtapasEscenarioSeleccionado()"></select>
          </label>
        </div>
      </div>
      <div style="overflow-x:auto; margin-top:8px;">
        <table>
          <thead>
            <tr>
              <th>Etapa fenológica</th>
              <th>DDS</th>
              <th>Día est.</th>
              <th>N (kg/ha)</th>
              <th>P₂O₅ (kg/ha)</th>
              <th>K₂O (kg/ha)</th>
              <th>Fuente sugerida</th>
            </tr>
          </thead>
          <tbody id="escFenBody"></tbody>
        </table>
      </div>
      <div id="escMoEtapasExtra" style="margin-top:10px;"></div>
    </div>

    <div id="detalleMoBiolesBox" class="box-mo hidden"></div>
    <div id="escenarioGuardadoMsg" class="msg"></div>
  </div>

  <div id="resultadoPanel" class="card hidden">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
      <h2 style="margin:0;">2. Resultados del plan</h2>
      <span id="planBadge" class="badge"></span>
    </div>

    <div class="kpis" id="kpisBox"></div>

    <h3>Balance nutricional (kg/ha)</h3>
    <div style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>Nutriente</th>
            <th>Demanda cultivo</th>
            <th>Aporte suelo</th>
            <th>MO / Enmienda</th>
            <th>ERF ajustado</th>
            <th>Dosis fertilizante</th>
          </tr>
        </thead>
        <tbody id="balanceBody"></tbody>
      </table>
    </div>

    <h3 style="margin-top:18px;">Productos recomendados</h3>
    <div class="prod-list" id="productosBox"></div>

    <h3 style="margin-top:18px;">Cronograma fenológico</h3>
    <div style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>Etapa</th>
            <th>DDS</th>
            <th>Día est.</th>
            <th>N (kg/ha)</th>
            <th>P2O5 (kg/ha)</th>
            <th>K2O (kg/ha)</th>
            <th>Fuente sugerida</th>
            <th>Justificación</th>
          </tr>
        </thead>
        <tbody id="cronogramaBody"></tbody>
      </table>
    </div>

    <details>
      <summary>Ver JSON técnico completo</summary>
      <pre id="jsonRaw"></pre>
    </details>
  </div>

  <script>
    class SoilNutrientConverter {
      constructor(reglas = []) {
        this.reglas = Array.isArray(reglas) ? reglas : [];
      }

      convert({
        elemento,
        valorEntrada,
        unidadEntrada = 'ppm',
        tipoFraccion = 'disponible',
        metodoAnalitico = null,
        grupoTextural = 'Franco',
        profundidadCm = 20,
        densidadAparente = 1.3
      }) {
        if (valorEntrada === '' || valorEntrada === null || valorEntrada === undefined) return null;
        const val = Number(valorEntrada);
        if (Number.isNaN(val)) return null;

        const el = (elemento || '').toUpperCase();
        const regla = this.reglas.find(r =>
          (r.elemento || '').toUpperCase() === el &&
          r.unidad_entrada === unidadEntrada &&
          r.tipo_fraccion === tipoFraccion &&
          (!metodoAnalitico || r.metodo_analitico === metodoAnalitico) &&
          (r.grupo_textural === grupoTextural || r.grupo_textural === 'TODOS')
        );

        const factorPpm = regla ? Number(regla.factor_a_ppm) : (
          unidadEntrada === 'pct' ? 10000 :
          unidadEntrada === 'cmol_kg' ? ({ K: 39.1, Ca: 200.4, Mg: 121.55, Na: 230 }[el] || 1) : 1
        );
        const factorDisp = regla ? Number(regla.factor_disponibilidad) : (tipoFraccion === 'total' ? 0.05 : 1.0);

        const valorPpm = val * factorPpm;
        const msTonHa = (Number(profundidadCm || 20) / 100) * 10000 * Number(densidadAparente || 1.3);
        const kgHaBruto = valorPpm * msTonHa * 0.001;
        const kgHaDisponible = kgHaBruto * factorDisp;

        return {
          elemento: el,
          tipoFraccion,
          valorPpm: Number(valorPpm.toFixed(2)),
          kgHaBruto: Number(kgHaBruto.toFixed(2)),
          factorDisp,
          kgHaDisponible: Number(kgHaDisponible.toFixed(2)),
          esTotal: tipoFraccion === 'total'
        };
      }
    }

    const NUTRIENTES_CONFIG = [
      { grupo: 'macro', key: 'N', nombre: 'Nitrógeno (N)', defaultVal: '18.0', unidades: ['ppm', 'pct'], fracciones: ['disponible', 'total'], defaultFraccion: 'disponible' },
      { grupo: 'macro', key: 'P', nombre: 'Fósforo (P)', defaultVal: '4.0', unidades: ['ppm', 'pct'], fracciones: ['disponible', 'extractable', 'total'], defaultFraccion: 'disponible' },
      { grupo: 'macro', key: 'K', nombre: 'Potasio (K)', defaultVal: '0.35', unidades: ['cmol_kg', 'ppm', 'pct'], fracciones: ['intercambiable', 'disponible', 'total'], defaultFraccion: 'intercambiable' },
      { grupo: 'macro', key: 'Ca', nombre: 'Calcio (Ca)', defaultVal: '', unidades: ['ppm', 'cmol_kg', 'pct'], fracciones: ['intercambiable', 'disponible', 'total'], defaultFraccion: 'disponible' },
      { grupo: 'macro', key: 'Mg', nombre: 'Magnesio (Mg)', defaultVal: '', unidades: ['ppm', 'cmol_kg', 'pct'], fracciones: ['intercambiable', 'disponible', 'total'], defaultFraccion: 'disponible' },
      { grupo: 'micro', key: 'S', nombre: 'Azufre (S)', defaultVal: '', unidades: ['ppm', 'pct'], fracciones: ['disponible', 'total'], defaultFraccion: 'disponible' },
      { grupo: 'micro', key: 'Cu', nombre: 'Cobre (Cu)', defaultVal: '', unidades: ['ppm', 'pct'], fracciones: ['disponible', 'extractable', 'total'], defaultFraccion: 'disponible' },
      { grupo: 'micro', key: 'Mn', nombre: 'Manganeso (Mn)', defaultVal: '', unidades: ['ppm', 'pct'], fracciones: ['disponible', 'extractable', 'total'], defaultFraccion: 'disponible' },
      { grupo: 'micro', key: 'Fe', nombre: 'Hierro (Fe)', defaultVal: '', unidades: ['ppm', 'pct'], fracciones: ['disponible', 'extractable', 'total'], defaultFraccion: 'disponible' },
      { grupo: 'micro', key: 'Zn', nombre: 'Zinc (Zn)', defaultVal: '', unidades: ['ppm', 'pct'], fracciones: ['disponible', 'extractable', 'total'], defaultFraccion: 'disponible' },
    ];

    const ETIQUETAS_FRACCION = {
      disponible: 'Disponible',
      intercambiable: 'Intercambiable',
      extractable: 'Extractable',
      total: 'Total (Reserva)'
    };

    const ETIQUETAS_UNIDAD = {
      ppm: 'ppm',
      cmol_kg: 'cmol/kg',
      pct: '%'
    };

    let soilConverter = new SoilNutrientConverter([]);
    let suelosCache = [];
    let cultivosCache = [];
    let planesCache = [];
    let fertilizantesCache = [];
    let ultimoEscenariosData = null;

    function aplicarValoresTeoricosCultivo(cultivo) {
      if (!cultivo) return;
      const rendTeorico = cultivo.rendimiento_referencia_t_ha ?? 8.0;
      const diasTeoricos = cultivo.duracion_ciclo_dias ?? 120;
      const tipoCiclo = cultivo.tipo_ciclo || 'CORTO';
      const freq = cultivo.frecuencia_cosecha || 'AL_CIERRE';
      const etiqRend = cultivo.etiqueta_rendimiento || 't/ha';

      document.getElementById('rendimiento').value = rendTeorico;
      document.getElementById('ciclo').value = diasTeoricos;
      document.getElementById('lblRendUnidad').textContent = `(${etiqRend} · editable)`;
      document.getElementById('lblCicloTipo').textContent = `(${tipoCiclo === 'LARGO' ? 'ciclo largo' : 'ciclo corto'} · editable)`;

      const badgeClass = tipoCiclo === 'LARGO' ? 'badge badge-warn' : 'badge';
      const tipoTexto = tipoCiclo === 'LARGO'
        ? `Ciclo largo · Cosecha: ${freq} (sin escenarios 1 y 2)`
        : `Ciclo corto · Cosecha: ${freq}`;

      document.getElementById('infoCicloCultivo').innerHTML = `
        <span class="${badgeClass}">${tipoTexto}</span>
        <span>Referencia teórica: <strong>${rendTeorico}</strong> ${etiqRend} · <strong>${diasTeoricos} días</strong> (editable).</span>
        <button type="button" class="btn-secondary" style="padding: 4px 10px; font-size: 12px;" onclick="restaurarTeoricosCultivoActual()">Restaurar teóricos</button>
      `;
    }

    function restaurarTeoricosCultivoActual() {
      const id = document.getElementById('cultivoSelect').value;
      const c = cultivosCache.find(item => String(item.id) === String(id));
      aplicarValoresTeoricosCultivo(c);
    }

    function renderFertilizantesChecklist() {
      const box = document.getElementById('fertilizantesChecklist');
      if (!fertilizantesCache.length) {
        box.innerHTML = '<span style="font-size:12px; color:#64748b;">No hay fertilizantes cargados en ref_catalogo_fertilizantes.</span>';
        actualizarResumenFertilizantes();
        return;
      }
      box.innerHTML = fertilizantesCache.map(f => {
        const npk = `N:${f.riqueza_n_pct ?? 0}% · P:${f.riqueza_p2o5_pct ?? 0}% · K:${f.riqueza_k2o_pct ?? 0}%`;
        return `
          <label class="fert-item">
            <input type="checkbox" class="fert-chk" value="${f.id}" onchange="actualizarResumenFertilizantes()" />
            <span>
              <strong>${f.nombre_comercial}</strong> <span class="badge">${f.tipo_fuente}</span><br/>
              <span style="color:#64748b; font-size:11px;">${npk}</span>
            </span>
          </label>
        `;
      }).join('');
      actualizarResumenFertilizantes();
    }

    function marcarTodosFertilizantes(estado) {
      document.querySelectorAll('.fert-chk').forEach(chk => {
        chk.checked = estado;
      });
      actualizarResumenFertilizantes();
    }

    function obtenerFertilizantesSeleccionados() {
      const ids = Array.from(document.querySelectorAll('.fert-chk:checked')).map(chk => chk.value);
      return ids.length ? ids : null;
    }

    function actualizarResumenFertilizantes() {
      const ids = obtenerFertilizantesSeleccionados();
      const badge = document.getElementById('fertResumenCount');
      if (!ids) {
        badge.textContent = 'Todos disponibles';
        badge.className = 'badge';
      } else {
        badge.textContent = `${ids.length} seleccionado(s)`;
        badge.className = 'badge badge-info';
      }
    }

    function renderCamposNutrientes() {
      const macroBox = document.getElementById('macroNutGrid');
      const microBox = document.getElementById('microNutGrid');

      NUTRIENTES_CONFIG.forEach(cfg => {
        const card = document.createElement('div');
        card.className = 'nut-box';

        const optsFraccion = cfg.fracciones.map(f =>
          `<option value="${f}" ${f === cfg.defaultFraccion ? 'selected' : ''}>${ETIQUETAS_FRACCION[f]}</option>`
        ).join('');

        const optsUnidad = cfg.unidades.map(u =>
          `<option value="${u}">${ETIQUETAS_UNIDAD[u]}</option>`
        ).join('');

        card.innerHTML = `
          <div class="nut-head">
            <span>${cfg.nombre}</span>
            <span id="badge_${cfg.key}" class="badge">Disponible</span>
          </div>
          <div class="row-inline">
            <input type="number" step="0.01" id="val_${cfg.key}" value="${cfg.defaultVal}" placeholder="Opcional" oninput="actualizarHintElemento('${cfg.key}')" />
            <select id="frac_${cfg.key}" onchange="actualizarHintElemento('${cfg.key}')">${optsFraccion}</select>
            <select id="unit_${cfg.key}" onchange="actualizarHintElemento('${cfg.key}')">${optsUnidad}</select>
          </div>
          <span id="hint_${cfg.key}" class="hint">Sin dato ingresado</span>
        `;

        if (cfg.grupo === 'macro') macroBox.appendChild(card);
        else microBox.appendChild(card);
      });
    }

    function actualizarHintElemento(key) {
      const rawVal = document.getElementById(`val_${key}`)?.value;
      const fraccion = document.getElementById(`frac_${key}`)?.value || 'disponible';
      const unidad = document.getElementById(`unit_${key}`)?.value || 'ppm';
      const prof = document.getElementById('sProf')?.value || 20;
      const hintEl = document.getElementById(`hint_${key}`);
      const badgeEl = document.getElementById(`badge_${key}`);

      if (badgeEl) {
        badgeEl.textContent = ETIQUETAS_FRACCION[fraccion] || fraccion;
        badgeEl.className = fraccion === 'total' ? 'badge badge-warn' : 'badge';
      }

      const conv = soilConverter.convert({
        elemento: key,
        valorEntrada: rawVal,
        unidadEntrada: unidad,
        tipoFraccion: fraccion,
        profundidadCm: prof
      });

      if (!conv) {
        hintEl.textContent = 'Opcional · Se estandariza a ppm';
        hintEl.className = 'hint';
        return;
      }

      if (conv.esTotal) {
        hintEl.textContent = `≈ ${conv.valorPpm} ppm totales · ~${conv.kgHaDisponible} kg/ha disp. estimados (${Math.round(conv.factorDisp * 100)}%)`;
        hintEl.className = 'hint hint-total';
      } else {
        hintEl.textContent = `≈ ${conv.valorPpm} ppm · ~${conv.kgHaDisponible} kg/ha disponibles`;
        hintEl.className = 'hint';
      }
    }

    function actualizarTodosHints() {
      NUTRIENTES_CONFIG.forEach(c => actualizarHintElemento(c.key));
    }

    async function inicializarConversorSuelo() {
      try {
        const res = await fetch('/api/reglas-conversion');
        if (res.ok) {
          const reglas = await res.json();
          soilConverter = new SoilNutrientConverter(reglas);
        }
      } catch (_) {}
    }

    function toggleNuevoSuelo() {
      document.getElementById('nuevoSueloCard').classList.toggle('hidden');
    }

    function numOrNull(id) {
      const el = document.getElementById(id);
      if (!el) return null;
      const raw = el.value.trim();
      if (raw === '') return null;
      const parsed = parseFloat(raw);
      return isNaN(parsed) ? null : parsed;
    }

    function strOrNull(id) {
      const el = document.getElementById(id);
      if (!el) return null;
      const raw = el.value.trim();
      return raw === '' ? null : raw;
    }

    function mostrarResumenNutrientesLote() {
      const id = document.getElementById('sueloSelect').value;
      const lote = suelosCache.find(s => String(s.id) === String(id));
      const box = document.getElementById('loteNutrientesResumen');
      if (!lote || !lote.nutrientes_json) {
        box.innerHTML = '';
        return;
      }
      const entries = Object.entries(lote.nutrientes_json);
      if (!entries.length) {
        box.innerHTML = '';
        return;
      }
      box.innerHTML = '<strong>Nutrientes registrados en el lote:</strong> ' + entries.map(([k, v]) => {
        const frac = v.tipo_fraccion || 'disponible';
        const cls = frac === 'total' ? 'badge badge-warn' : 'badge';
        return `<span class="${cls}" style="margin-right:6px; margin-top:4px;">${k}: ${v.valor} ppm (${frac})</span>`;
      }).join('');
    }

    function leerParametrosPlanActual(sistemaManejoOverride = null) {
      return {
        analisis_suelo_id: document.getElementById('sueloSelect').value,
        cultivo_id: document.getElementById('cultivoSelect').value,
        rendimiento_objetivo_t_ha: parseFloat(document.getElementById('rendimiento').value),
        duracion_ciclo_dias: parseInt(document.getElementById('ciclo').value, 10),
        num_fraccionamientos: parseInt(document.getElementById('fracc').value, 10),
        sistema_manejo: sistemaManejoOverride || document.getElementById('manejo').value,
        enmienda_kg_ha: parseFloat(document.getElementById('enmKg').value || '0'),
        es_fertirriego: document.getElementById('fertirriego').checked,
        producto_ids_disponibles: obtenerFertilizantesSeleccionados()
      };
    }

    async function cargarCatalogos() {
      const [suelosRes, cultivosRes, planesRes, fertRes] = await Promise.all([
        fetch('/api/suelos'),
        fetch('/api/cultivos'),
        fetch('/api/planes'),
        fetch('/api/fertilizantes')
      ]);
      suelosCache = await suelosRes.json();
      cultivosCache = await cultivosRes.json();
      planesCache = await planesRes.json();
      fertilizantesCache = fertRes.ok ? await fertRes.json() : [];

      renderFertilizantesChecklist();

      const sueloSel = document.getElementById('sueloSelect');
      sueloSel.innerHTML = suelosCache.map(s => {
        const ubic = [s.municipio, s.estado].filter(Boolean).join(', ');
        const prod = s.nombre_productor ? ` · ${s.nombre_productor}` : '';
        return `<option value="${s.id}">${s.nombre_lote}${prod} (${s.clase_textural_calculada || 'Sin textura'}${ubic ? ' · ' + ubic : ''})</option>`;
      }).join('');
      mostrarResumenNutrientesLote();

      const cultSel = document.getElementById('cultivoSelect');
      const prevCultId = cultSel.value;
      cultSel.innerHTML = cultivosCache.map(c =>
        `<option value="${c.id}">${c.especie}${c.variedad ? ' (' + c.variedad + ')' : ''} [${c.tipo_ciclo || 'CORTO'}]</option>`
      ).join('');

      cultSel.onchange = () => {
        const c = cultivosCache.find(item => String(item.id) === String(cultSel.value));
        aplicarValoresTeoricosCultivo(c);
      };

      if (cultivosCache.length > 0) {
        const seleccionado = cultivosCache.find(item => String(item.id) === String(prevCultId)) || cultivosCache[0];
        cultSel.value = seleccionado.id;
        aplicarValoresTeoricosCultivo(seleccionado);
      }

      const planesSel = document.getElementById('planesPrevios');
      planesSel.innerHTML = '<option value="">-- Ver plan guardado anterior --</option>' +
        planesCache.map((p, idx) =>
          `<option value="${idx}">${p.resultado_json?.lote || 'Lote'} · ${p.resultado_json?.cultivo || 'Cultivo'} · ${p.sistema_manejo}</option>`
        ).join('');
    }

    async function generarComparativaEscenarios() {
      document.getElementById('escenarioGuardadoMsg').textContent = '';
      const body = leerParametrosPlanActual();
      delete body.sistema_manejo;

      const res = await fetch('/api/escenarios', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      });
      const data = await res.json();
      if (!res.ok) {
        alert(data.detail || 'Error al generar escenarios');
        return;
      }
      ultimoEscenariosData = data;
      renderEscenarios(data);
    }

    function renderEtapasEscenarioSeleccionado() {
      if (!ultimoEscenariosData?.escenarios) return;
      const numSel = parseInt(document.getElementById('escFenSelect').value, 10);
      const esc = ultimoEscenariosData.escenarios.find(e => e.numero === numSel);
      const bodyEl = document.getElementById('escFenBody');
      const moExtraEl = document.getElementById('escMoEtapasExtra');

      if (!esc) {
        bodyEl.innerHTML = '';
        moExtraEl.innerHTML = '';
        return;
      }

      const etapas = esc.etapas_fenologicas || [];
      bodyEl.innerHTML = etapas.length
        ? etapas.map(et => `
            <tr>
              <td><strong>${et.etapa}</strong></td>
              <td>${et.dds ?? '-'}</td>
              <td>${et.dia_estimado ?? '-'}</td>
              <td>${et.n_kg_ha ?? 0}</td>
              <td>${et.p2o5_kg_ha ?? 0}</td>
              <td>${et.k2o5_kg_ha ?? 0}</td>
              <td>${et.fuente_sugerida ?? '-'}</td>
            </tr>
          `).join('')
        : '<tr><td colspan="7" style="color:#64748b;">Este escenario no tiene fraccionamiento fenológico.</td></tr>';

      const etapasMo = esc.manejo_mo_bioles?.etapas_mo_bioles || [];
      if (etapasMo.length) {
        moExtraEl.innerHTML = `
          <div style="font-weight:700; color:#166534; margin-bottom:6px;">Momentos sugeridos para MO y Biol en Escenario 5:</div>
          ${etapasMo.map(m => `
            <div style="margin-bottom:5px; font-size:12px;">
              • <strong>${m.insumo}</strong> (${m.dosis_sugerida}) — <em>${m.etapa_fenologica}</em>: ${m.rol}
            </div>
          `).join('')}
        `;
      } else {
        moExtraEl.innerHTML = '';
      }
    }

    function renderEscenarios(data) {
      const panel = document.getElementById('escenariosPanel');
      panel.classList.remove('hidden');

      const ciclo = data.tipo_ciclo || 'CORTO';
      document.getElementById('escenariosMeta').textContent =
        `${data.lote} · ${data.cultivo} · Ciclo ${ciclo} · ${data.rendimiento_objetivo_t_ha} t/ha`;

      const avisoEl = document.getElementById('escenariosAvisoCiclo');
      if (ciclo === 'LARGO') {
        avisoEl.innerHTML = `<span class="badge badge-warn">Regla ciclo largo</span> En cultivos de ciclo largo no aplican los escenarios 1 y 2 (siempre hay fraccionamiento). Se muestran los escenarios 3, 4 y 5.`;
      } else {
        avisoEl.innerHTML = `<span class="badge">Ciclo corto</span> Se muestran los 5 escenarios progresivos: sin fraccionamiento (1–2), con fraccionamiento y reducción de pérdidas (3–4), y con MO + bioles (5).`;
      }

      const escList = data.escenarios || [];
      document.getElementById('escenariosHead').innerHTML =
        '<th>Concepto</th>' +
        escList.map(e => `<th>${e.titulo}</th>`).join('');

      const filaSuelo = '<tr><td><strong>Suelo y fraccionamiento</strong></td>' +
        escList.map(e => `<td>Suelo: ${e.toma_en_cuenta_suelo ? 'Sí' : 'No'}<br/>Fracc: ${e.tiene_fraccionamiento ? (e.num_fraccionamientos_aplicado + ' apl.') : 'No (1 apl.)'}</td>`).join('') + '</tr>';

      const filaN = '<tr><td><strong>Dosis neta N (kg/ha)</strong></td>' +
        escList.map(e => `<td><strong>${e.dosis_neta_kg_ha?.N ?? 0}</strong></td>`).join('') + '</tr>';

      const filaP = '<tr><td><strong>Dosis neta P₂O₅ (kg/ha)</strong></td>' +
        escList.map(e => `<td><strong>${e.dosis_neta_kg_ha?.P2O5 ?? 0}</strong></td>`).join('') + '</tr>';

      const filaK = '<tr><td><strong>Dosis neta K₂O (kg/ha)</strong></td>' +
        escList.map(e => `<td><strong>${e.dosis_neta_kg_ha?.K2O ?? 0}</strong></td>`).join('') + '</tr>';

      const filaAhorro = '<tr><td><strong>Reducción vs. referencia</strong></td>' +
        escList.map(e => {
          const ah = e.ahorros || {};
          const keys = Object.keys(ah);
          if (!keys.length) return '<td style="color:#64748b;">Base de referencia</td>';
          return '<td>' + keys.map(k => {
            const pct = ah[k] || {};
            return `<div><span class="badge badge-info">${k}</span> N -${pct.N ?? 0}% · P -${pct.P2O5 ?? 0}% · K -${pct.K2O ?? 0}%</div>`;
          }).join('') + '</td>';
        }).join('') + '</tr>';

      const filaEtapas = '<tr><td><strong>Etapas fenológicas</strong></td>' +
        escList.map(e => {
          const etapas = e.etapas_fenologicas || [];
          if (!etapas.length) return '<td style="color:#64748b;">Sin fraccionamiento</td>';
          return '<td>' + etapas.map(et =>
          `<div style="margin-bottom:3px;">• <strong>${et.etapa}</strong> (${et.dds || (et.dia_estimado ? ('Día ' + et.dia_estimado) : 'Programado')})</div>`
          ).join('') + '</td>';
        }).join('') + '</tr>';

      const filaProds = '<tr><td><strong>Productos sugeridos</strong></td>' +
        escList.map(e => {
          const planP = e.plan_productos || {};
          const prods = planP.productos_recomendados || [];
          const def = planP.deficit_no_cubierto_kg_ha || {};
          const faltantes = ['N', 'P2O5', 'K2O'].filter(n => Number(def[n] || 0) > 0.5);
          const alerta = faltantes.length
            ? `<div style="color:#b45309; font-size:11px; margin-top:4px;">Sin cubrir con selección: ${faltantes.map(n => n + ' ' + def[n] + ' kg').join(', ')}</div>`
            : '';
          if (!prods.length) return `<td style="color:#64748b;">Sin productos mapeados${alerta}</td>`;
          return '<td>' + prods.map(p =>
            `<div style="margin-bottom:4px;">• <strong>${p.nombre_comercial}</strong>: ${p.dosis_producto_kg_ha} kg/ha</div>`
          ).join('') + alerta + '</td>';
        }).join('') + '</tr>';

      const filaAccion = '<tr><td><strong>Elegir opción</strong></td>' +
        escList.map((e, idx) =>
          `<td><button class="btn" type="button" onclick="seleccionarYGuardarEscenario(${idx})">Seleccionar y guardar</button></td>`
        ).join('') + '</tr>';

      document.getElementById('escenariosBody').innerHTML =
        filaSuelo + filaN + filaP + filaK + filaAhorro + filaEtapas + filaProds + filaAccion;

      const escConFen = escList.filter(e => e.tiene_fraccionamiento && (e.etapas_fenologicas || []).length > 0);
      const fenBox = document.getElementById('detalleFenologicoBox');
      const fenSel = document.getElementById('escFenSelect');
      if (escConFen.length) {
        fenBox.classList.remove('hidden');
        fenSel.innerHTML = escConFen.map(e => `<option value="${e.numero}">${e.titulo}</option>`).join('');
        renderEtapasEscenarioSeleccionado();
      } else {
        fenBox.classList.add('hidden');
      }

      const esc5 = escList.find(e => e.numero === 5 && e.manejo_mo_bioles);
      const moBox = document.getElementById('detalleMoBiolesBox');
      if (esc5) {
        const m = esc5.manejo_mo_bioles;
        moBox.classList.remove('hidden');
        moBox.innerHTML = `
          <strong>Escenario 5 — Manejo integrado con MO y bioles (acotado por textura, MO actual y ciclo):</strong><br/>
          • <strong>Materia orgánica sugerida:</strong> ${m.mo_sugerida_t_ha} t/ha (máx. acotado: ${m.mo_maxima_t_ha} t/ha) · <strong>Biol sugerido:</strong> ${m.biol_sugerido_l_ha} L/ha.<br/>
          • <strong>Reducción adicional sobre Escenario 4:</strong> ${m.reduccion_adicional_vs_esc4_pct}% · <strong>Proyección mediano/largo plazo:</strong> ~${m.reduccion_mediano_plazo_orientativa_pct}% (sosteniendo MO y bioles).<br/>
          <span style="color:#065f46;">${m.nota_horizonte || ''}</span>
        `;
      } else {
        moBox.classList.add('hidden');
      }
    }

    async function seleccionarYGuardarEscenario(idx) {
      if (!ultimoEscenariosData?.escenarios?.[idx]) return;
      const esc = ultimoEscenariosData.escenarios[idx];
      const payload = leerParametrosPlanActual(esc.sistema_manejo);

      const res = await fetch('/api/planes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const guardado = await res.json();
      if (!res.ok) {
        alert(guardado.detail || 'Error al guardar el escenario seleccionado');
        return;
      }
      document.getElementById('escenarioGuardadoMsg').textContent =
        `Guardado en planes_fertilizacion: "${esc.titulo}" (ID ${String(guardado.plan_id).slice(0, 8)}).`;
      renderPlan(guardado);
      cargarCatalogos();
    }

    function renderPlan(data) {
      const res = data.resultado || data;
      document.getElementById('resultadoPanel').classList.remove('hidden');
      document.getElementById('planBadge').textContent = data.estado ? `${data.estado} · ID ${String(data.plan_id || '').slice(0,8)}` : 'PLAN GUARDADO';

      document.getElementById('kpisBox').innerHTML = `
        <div class="kpi"><div class="lbl">Lote</div><div class="val">${res.lote || '-'}</div></div>
        <div class="kpi"><div class="lbl">Textura USDA</div><div class="val">${res.textura_usda || '-'}</div></div>
        <div class="kpi"><div class="lbl">Grupo textural</div><div class="val">${res.grupo_textural || '-'}</div></div>
        <div class="kpi"><div class="lbl">Cultivo (${res.tipo_ciclo || 'CORTO'})</div><div class="val">${res.cultivo || '-'}</div></div>
      `;

      const balance = res.balance || [];
      document.getElementById('balanceBody').innerHTML = balance.map(b => `
        <tr>
          <td><strong>${b.nutriente ?? '-'}</strong></td>
          <td>${b.demanda_cultivo_kg_ha ?? b.demanda_kg_ha ?? '-'}</td>
          <td>${b.aporte_suelo_kg_ha ?? '-'}</td>
          <td>${b.aporte_mo_enmienda_kg_ha ?? b.aporte_mo_kg_ha ?? '-'}</td>
          <td>${b.erf_ajustado ?? '-'}</td>
          <td><strong>${b.dosis_fertilizante_kg_ha ?? '-'}</strong></td>
        </tr>
      `).join('');

      const prods = res.plan_productos?.productos_recomendados || [];
      document.getElementById('productosBox').innerHTML = prods.length
        ? prods.map(p => `
            <div class="prod-card">
              <div class="title">${p.nombre_comercial} <span class="badge">${p.tipo_fuente}</span></div>
              <div class="dose">${p.dosis_producto_kg_ha} kg/ha</div>
              <div style="font-size:12px; color:#475569;">Objetivo: ${p.objetivo} · Aportes: N ${p.aportes_estimados_kg_ha?.N ?? 0}, P2O5 ${p.aportes_estimados_kg_ha?.P2O5 ?? 0}, K2O ${p.aportes_estimados_kg_ha?.K2O ?? 0} kg/ha</div>
            </div>
          `).join('')
        : '<p style="color:#64748b; font-size:13px;">No se generaron productos para este requerimiento/manejo.</p>';

      const crono = res.cronograma || [];
      document.getElementById('cronogramaBody').innerHTML = crono.length
        ? crono.map(c => `
            <tr>
              <td><strong>${c.etapa}</strong></td>
              <td>${c.dds}</td>
              <td>${c.dia_estimado}</td>
              <td>${c.n_kg_ha}</td>
              <td>${c.p2o5_kg_ha}</td>
              <td>${c.k2o5_kg_ha}</td>
              <td>${c.fuente_sugerida}</td>
              <td>${c.justificacion}</td>
            </tr>
          `).join('')
        : '<tr><td colspan="8" style="color:#64748b;">Sin cronograma disponible.</td></tr>';

      document.getElementById('jsonRaw').textContent = JSON.stringify(data, null, 2);
    }

    function cargarPlanPrevio() {
      const idx = document.getElementById('planesPrevios').value;
      if (idx === '') return;
      const item = planesCache[Number(idx)];
      if (item?.resultado_json) {
        renderPlan({ plan_id: item.id, estado: item.estado, resultado: item.resultado_json });
      }
    }

    document.getElementById('planForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = leerParametrosPlanActual();
      const res = await fetch('/api/planes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      });
      const data = await res.json();
      if (!res.ok) {
        alert(data.detail || 'Error al generar plan');
        return;
      }
      renderPlan(data);
      cargarCatalogos();
    });

    document.getElementById('sueloForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const nutrientesPayload = {};
      NUTRIENTES_CONFIG.forEach(cfg => {
        const val = numOrNull(`val_${cfg.key}`);
        if (val !== null) {
          nutrientesPayload[cfg.key] = {
            valor: val,
            unidad: document.getElementById(`unit_${cfg.key}`).value,
            tipo_fraccion: document.getElementById(`frac_${cfg.key}`).value
          };
        }
      });

      const body = {
        nombre_lote: document.getElementById('sNombre').value,
        nombre_productor: strOrNull('sProductor'),
        zona: strOrNull('sZona'),
        parroquia: strOrNull('sParroquia'),
        municipio: strOrNull('sMunicipio'),
        estado: strOrNull('sEstado'),
        utm_este: numOrNull('sUtmEste'),
        utm_norte: numOrNull('sUtmNorte'),
        utm_huso: strOrNull('sUtmHuso') || '18N',
        profundidad_cm: parseFloat(document.getElementById('sProf').value),
        arena_pct: parseFloat(document.getElementById('sArena').value),
        limo_pct: parseFloat(document.getElementById('sLimo').value),
        arcilla_pct: parseFloat(document.getElementById('sArcilla').value),
        mo_actual_pct: parseFloat(document.getElementById('sMo').value),
        ph_agua: parseFloat(document.getElementById('sPh').value),
        cic_meq_100g: parseFloat(document.getElementById('sCic').value),
        nutrientes: nutrientesPayload
      };

      const res = await fetch('/api/suelos', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      });
      const data = await res.json();
      if (!res.ok) {
        document.getElementById('sueloMsg').textContent = data.detail || 'Error al guardar lote';
        return;
      }
      document.getElementById('sueloMsg').textContent = `Lote "${data.nombre_lote}" guardado (${data.clase_textural_calculada || 'textura calculada'}).`;
      await cargarCatalogos();
      document.getElementById('sueloSelect').value = data.id;
      mostrarResumenNutrientesLote();
    });

    (async () => {
      renderCamposNutrientes();
      await inicializarConversorSuelo();
      actualizarTodosHints();
      await cargarCatalogos();
    })();
  </script>
</body>
</html>
    """