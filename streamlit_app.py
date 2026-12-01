import json
import os
import pandas as pd
import psycopg
from psycopg.rows import dict_row
import streamlit as st
from dotenv import load_dotenv

# 1. Cargar DATABASE_URL desde .env (local) o st.secrets (Streamlit Cloud) antes de importar motores
load_dotenv()
if not os.getenv("DATABASE_URL"):
    try:
        if "DATABASE_URL" in st.secrets and st.secrets["DATABASE_URL"]:
            os.environ["DATABASE_URL"] = str(st.secrets["DATABASE_URL"])
    except Exception:
        pass

from agronomy_engine import generar_escenarios_fertilizacion, generar_y_guardar_plan

st.set_page_config(
    page_title="Planificador Agronómico de Fertilización",
    page_icon="🌱",
    layout="wide",
)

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
}


def get_conn():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        st.error("Falta configurar `DATABASE_URL` en `.env` o en `Secrets` de Streamlit Cloud.")
        st.stop()
    return psycopg.connect(db_url, row_factory=dict_row)


@st.cache_data(ttl=60)
def cargar_suelos() -> list[dict]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT id, nombre_lote, nombre_productor, zona, parroquia, municipio, estado,
                   clase_textural_calculada, grupo_textural_calculado,
                   mo_actual_pct, ph_agua, nutrientes_json, created_at
            FROM public.analisis_suelos
            ORDER BY created_at DESC
            LIMIT 50;
            """
        ).fetchall()


@st.cache_data(ttl=60)
def cargar_cultivos() -> list[dict]:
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
            f["duracion_ciclo_dias"] = int(
                f.get("duracion_ciclo_dias") or (365 if f["tipo_ciclo"] == "LARGO" else 120)
            )
            f["frecuencia_cosecha"] = f.get("frecuencia_cosecha") or (
                "ANUAL" if f["tipo_ciclo"] == "LARGO" else "AL_CIERRE"
            )
            f["etiqueta_rendimiento"] = f.get("etiqueta_rendimiento") or (
                "t/ha/año" if f["tipo_ciclo"] == "LARGO" else "t/ha (a cosecha)"
            )
            f["rendimiento_referencia_t_ha"] = float(f.get("rendimiento_referencia_t_ha") or 8.0)
        return filas


@st.cache_data(ttl=60)
def cargar_fertilizantes() -> list[dict]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT id, nombre_comercial, tipo_fuente, estado_fisico,
                   riqueza_n_pct, riqueza_p2o5_pct, riqueza_k2o_pct
            FROM public.ref_catalogo_fertilizantes
            ORDER BY tipo_fuente ASC, nombre_comercial ASC;
            """
        ).fetchall()


def cargar_planes_recientes() -> list[dict]:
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


def limpiar_caches():
    cargar_suelos.clear()
    cargar_cultivos.clear()
    cargar_fertilizantes.clear()


def render_plan_detalle(resultado_wrapper: dict):
    res = resultado_wrapper.get("resultado", resultado_wrapper)
    plan_id = resultado_wrapper.get("plan_id")
    estado = resultado_wrapper.get("estado", "GUARDADO")

    if plan_id:
        st.success(f"Plan **{estado}** · ID `{str(plan_id)[:8]}`")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Lote", res.get("lote") or "-")
    c2.metric("Textura USDA", res.get("textura_usda") or "-")
    c3.metric("Grupo textural", res.get("grupo_textural") or "-")
    c4.metric(f"Cultivo ({res.get('tipo_ciclo', 'CORTO')})", res.get("cultivo") or "-")

    st.subheader("Balance nutricional (kg/ha)")
    balance = res.get("balance") or []
    if balance:
        df_bal = pd.DataFrame(balance)
        st.dataframe(df_bal, use_container_width=True, hide_index=True)

    st.subheader("Productos recomendados")
    plan_p = res.get("plan_productos") or {}
    prods = plan_p.get("productos_recomendados") or []
    deficit = plan_p.get("deficit_no_cubierto_kg_ha") or {}

    if prods:
        cols = st.columns(min(3, len(prods)))
        for idx, p in enumerate(prods):
            ap = p.get("aportes_estimados_kg_ha") or {}
            with cols[idx % len(cols)]:
                st.info(
                    f"**{p['nombre_comercial']}** (`{p['tipo_fuente']}`)\n\n"
                    f"### {p['dosis_producto_kg_ha']} kg/ha\n"
                    f"Objetivo: **{p['objetivo']}** · Aportes: N `{ap.get('N', 0)}`, "
                    f"P₂O₅ `{ap.get('P2O5', 0)}`, K₂O `{ap.get('K2O', 0)}` kg/ha"
                )
    else:
        st.warning("No se generaron productos para los fertilizantes seleccionados / sistema de manejo.")

    faltantes = [n for n in ("N", "P2O5", "K2O") if float(deficit.get(n) or 0) > 0.5]
    if faltantes:
        detalle_def = ", ".join(f"{n}: {deficit[n]} kg/ha" for n in faltantes)
        st.warning(f"Déficit no cubierto con los fertilizantes seleccionados: **{detalle_def}**")

    st.subheader("Cronograma fenológico")
    crono = res.get("cronograma") or []
    if crono:
        df_crono = pd.DataFrame(crono)
        cols_orden = [
            c
            for c in [
                "etapa",
                "dds",
                "dia_estimado",
                "n_kg_ha",
                "p2o5_kg_ha",
                "k2o5_kg_ha",
                "fuente_sugerida",
                "justificacion",
            ]
            if c in df_crono.columns
        ]
        st.dataframe(df_crono[cols_orden] if cols_orden else df_crono, use_container_width=True, hide_index=True)
    else:
        st.caption("Sin cronograma fenológico disponible.")


# ==========================================
# INTERFAZ PRINCIPAL
# ==========================================
st.title("🌱 Planificador Agronómico de Fertilización")
st.caption(
    "Diagnóstico de suelo (disponible vs. total), ciclo corto/largo, filtro de fertilizantes disponibles, "
    "escenarios progresivos con MO + bioles y cronograma fenológico."
)

suelos = cargar_suelos()
cultivos = cargar_cultivos()
fertilizantes = cargar_fertilizantes()

if not suelos or not cultivos:
    st.warning("Asegúrate de tener al menos un análisis de suelo y un cultivo registrado en Supabase.")

tab_escenarios, tab_individual, tab_suelo = st.tabs(
    [
        "📊 1. Comparar Escenarios (Productor)",
        "📋 2. Plan Individual e Historial",
        "🧪 3. Registrar Análisis de Suelo",
    ]
)

# ------------------------------------------
# TAB 1: COMPARATIVA DE ESCENARIOS
# ------------------------------------------
with tab_escenarios:
    if suelos and cultivos:
        col_a, col_b = st.columns(2)

        with col_a:
            opciones_suelo = {
                f"{s['nombre_lote']}"
                f"{(' · ' + s['nombre_productor']) if s.get('nombre_productor') else ''}"
                f" ({s.get('clase_textural_calculada') or 'Sin textura'})": s
                for s in suelos
            }
            suelo_label = st.selectbox("Lote / Análisis de suelo", list(opciones_suelo.keys()))
            suelo_sel = opciones_suelo[suelo_label]

            nut_json = suelo_sel.get("nutrientes_json") or {}
            if nut_json:
                resumen_nut = " · ".join(
                    f"**{k}**: {v.get('valor')} ppm ({v.get('tipo_fraccion', 'disponible')})"
                    for k, v in nut_json.items()
                )
                st.caption(f"Nutrientes en lote: {resumen_nut}")

        with col_b:
            opciones_cultivo = {
                f"{c['especie']}{(' (' + c['variedad'] + ')') if c.get('variedad') else ''} [{c['tipo_ciclo']}]": c
                for c in cultivos
            }
            cult_label = st.selectbox("Cultivo", list(opciones_cultivo.keys()))
            cult_sel = opciones_cultivo[cult_label]

            # Actualizar valores teóricos cuando cambia el cultivo
            if st.session_state.get("ultimo_cultivo_id") != str(cult_sel["id"]):
                st.session_state["ultimo_cultivo_id"] = str(cult_sel["id"])
                st.session_state["input_rendimiento"] = float(cult_sel["rendimiento_referencia_t_ha"])
                st.session_state["input_ciclo"] = int(cult_sel["duracion_ciclo_dias"])

            tipo_c = cult_sel["tipo_ciclo"]
            if tipo_c == "LARGO":
                st.info(
                    f"**Ciclo largo / perenne** · Cosecha: `{cult_sel['frecuencia_cosecha']}` · "
                    f"Ref. teórica: **{cult_sel['rendimiento_referencia_t_ha']} {cult_sel['etiqueta_rendimiento']}** "
                    f"en **{cult_sel['duracion_ciclo_dias']} días** (se omiten escenarios 1 y 2)."
                )
            else:
                st.success(
                    f"**Ciclo corto** · Cosecha: `{cult_sel['frecuencia_cosecha']}` · "
                    f"Ref. teórica: **{cult_sel['rendimiento_referencia_t_ha']} {cult_sel['etiqueta_rendimiento']}** "
                    f"en **{cult_sel['duracion_ciclo_dias']} días**."
                )

        c1, c2, c3, c4, c5 = st.columns([1.2, 1.2, 1, 1.2, 1])
        with c1:
            rendimiento_obj = st.number_input(
                f"Rendimiento objetivo ({cult_sel['etiqueta_rendimiento']})",
                min_value=0.1,
                step=0.5,
                key="input_rendimiento",
            )
        with c2:
            duracion_dias = st.number_input(
                "Duración del ciclo (días)",
                min_value=15,
                step=5,
                key="input_ciclo",
            )
        with c3:
            num_fracc = st.number_input("Fraccionamientos", min_value=1, max_value=12, value=3, step=1)
        with c4:
            enm_kg = st.number_input("Enmienda base (kg/ha)", min_value=0.0, value=0.0, step=50.0)
        with c5:
            st.write("")
            st.write("")
            es_fertirriego = st.checkbox("Es fertirriego", value=False)

        # Filtro de fertilizantes disponibles
        opciones_fert = {
            f"{f['nombre_comercial']} [{f['tipo_fuente']}] "
            f"(N:{f.get('riqueza_n_pct') or 0}% · P:{f.get('riqueza_p2o5_pct') or 0}% · K:{f.get('riqueza_k2o_pct') or 0}%)": str(
                f["id"]
            )
            for f in fertilizantes
        }
        fert_sel_labels = st.multiselect(
            "Fertilizantes disponibles en finca/agrotienda (opcional — si lo dejas vacío, evalúa todo el catálogo)",
            options=list(opciones_fert.keys()),
        )
        producto_ids_disponibles = [opciones_fert[lbl] for lbl in fert_sel_labels] or None

        if st.button("🚀 Comparar escenarios con el productor", type="primary"):
            try:
                data_esc = generar_escenarios_fertilizacion(
                    analisis_suelo_id=str(suelo_sel["id"]),
                    cultivo_id=str(cult_sel["id"]),
                    rendimiento_objetivo_t_ha=float(rendimiento_obj),
                    duracion_ciclo_dias=int(duracion_dias),
                    num_fraccionamientos=int(num_fracc),
                    es_fertirriego=bool(es_fertirriego),
                    enmienda_kg_ha=float(enm_kg),
                    producto_ids_disponibles=producto_ids_disponibles,
                )
                st.session_state["escenarios_actuales"] = data_esc
                st.session_state["params_escenarios_actuales"] = {
                    "analisis_suelo_id": str(suelo_sel["id"]),
                    "cultivo_id": str(cult_sel["id"]),
                    "rendimiento_objetivo_t_ha": float(rendimiento_obj),
                    "duracion_ciclo_dias": int(duracion_dias),
                    "num_fraccionamientos": int(num_fracc),
                    "es_fertirriego": bool(es_fertirriego),
                    "enmienda_kg_ha": float(enm_kg),
                    "producto_ids_disponibles": producto_ids_disponibles,
                }
            except Exception as exc:
                st.error(f"Error al calcular escenarios: {exc}")

        data_esc = st.session_state.get("escenarios_actuales")
        if data_esc:
            st.divider()
            esc_list = data_esc.get("escenarios") or []
            st.subheader(
                f"Comparativa: {data_esc['lote']} · {data_esc['cultivo']} "
                f"(Ciclo {data_esc['tipo_ciclo']} · {data_esc['rendimiento_objetivo_t_ha']} t/ha)"
            )

            # Construir tabla comparativa transpuesta (Concepto x Escenario)
            filas_tabla = []

            fila_suelo = {"Concepto": "Suelo y fraccionamiento"}
            fila_n = {"Concepto": "Dosis neta N (kg/ha)"}
            fila_p = {"Concepto": "Dosis neta P₂O₅ (kg/ha)"}
            fila_k = {"Concepto": "Dosis neta K₂O (kg/ha)"}
            fila_ahorro = {"Concepto": "Ahorro vs. referencia"}
            fila_etapas = {"Concepto": "Etapas fenológicas"}
            fila_prods = {"Concepto": "Productos sugeridos"}

            for e in esc_list:
                col_name = e["titulo"]
                dosis = e.get("dosis_neta_kg_ha") or {}
                fila_suelo[col_name] = (
                    f"Suelo: {'Sí' if e['toma_en_cuenta_suelo'] else 'No'} | "
                    f"Fracc: {str(e['num_fraccionamientos_aplicado']) + ' apl.' if e['tiene_fraccionamiento'] else 'No (1 apl.)'}"
                )
                fila_n[col_name] = f"{dosis.get('N', 0)} kg/ha"
                fila_p[col_name] = f"{dosis.get('P2O5', 0)} kg/ha"
                fila_k[col_name] = f"{dosis.get('K2O', 0)} kg/ha"

                ah = e.get("ahorros") or {}
                if not ah:
                    fila_ahorro[col_name] = "Base de referencia"
                else:
                    fila_ahorro[col_name] = " | ".join(
                        f"{k}: N -{v.get('N', 0)}%, P -{v.get('P2O5', 0)}%, K -{v.get('K2O', 0)}%"
                        for k, v in ah.items()
                    )

                etapas = e.get("etapas_fenologicas") or []
                if not etapas:
                    fila_etapas[col_name] = "Sin fraccionamiento"
                else:
                    fila_etapas[col_name] = " • ".join(
                        f"{et['etapa']} ({et.get('dds') or ('Día ' + str(et.get('dia_estimado', '')))})"
                        for et in etapas
                    )

                plan_p = e.get("plan_productos") or {}
                prods = plan_p.get("productos_recomendados") or []
                deficit = plan_p.get("deficit_no_cubierto_kg_ha") or {}
                txt_prods = (
                    " + ".join(f"{p['nombre_comercial']}: {p['dosis_producto_kg_ha']} kg/ha" for p in prods)
                    if prods
                    else "Sin productos mapeados"
                )
                falt = [n for n in ("N", "P2O5", "K2O") if float(deficit.get(n) or 0) > 0.5]
                if falt:
                    txt_prods += f" [Falta cubrir: {', '.join(falt)}]"
                fila_prods[col_name] = txt_prods

            filas_tabla.extend([fila_suelo, fila_n, fila_p, fila_k, fila_ahorro, fila_etapas, fila_prods])
            st.dataframe(pd.DataFrame(filas_tabla), use_container_width=True, hide_index=True)

            # Detalle Escenario 5 (MO + bioles)
            esc5 = next((e for e in esc_list if e["numero"] == 5 and e.get("manejo_mo_bioles")), None)
            if esc5:
                m = esc5["manejo_mo_bioles"]
                st.success(
                    f"**Escenario 5 — Manejo integrado con MO y bioles (acotado por textura, MO actual y ciclo):**\n\n"
                    f"- **Materia orgánica sugerida:** `{m['mo_sugerida_t_ha']} t/ha` (máx. acotado: `{m['mo_maxima_t_ha']} t/ha`) · "
                    f"**Biol sugerido:** `{m['biol_sugerido_l_ha']} L/ha`\n"
                    f"- **Reducción adicional sobre Escenario 4:** `{m['reduccion_adicional_vs_esc4_pct']}%` · "
                    f"**Proyección mediano/largo plazo:** `~{m['reduccion_mediano_plazo_orientativa_pct']}%`\n"
                    f"- _{m.get('nota_horizonte', '')}_"
                )

            # Detalle de etapas fenológicas para Escenarios 3, 4 y 5
            esc_con_fen = [e for e in esc_list if e.get("tiene_fraccionamiento") and e.get("etapas_fenologicas")]
            if esc_con_fen:
                st.subheader("📅 Etapas fenológicas de aplicación (Escenarios 3, 4 y 5)")
                mapa_fen = {e["titulo"]: e for e in esc_con_fen}
                titulo_fen_sel = st.selectbox(
                    "Selecciona el escenario fraccionado para ver el desglose por etapa:",
                    list(mapa_fen.keys()),
                )
                esc_fen_obj = mapa_fen[titulo_fen_sel]
                df_fen = pd.DataFrame(esc_fen_obj["etapas_fenologicas"])
                cols_fen = [
                    c
                    for c in ["etapa", "dds", "dia_estimado", "n_kg_ha", "p2o5_kg_ha", "k2o5_kg_ha", "fuente_sugerida"]
                    if c in df_fen.columns
                ]
                st.dataframe(df_fen[cols_fen] if cols_fen else df_fen, use_container_width=True, hide_index=True)

                etapas_mo = (esc_fen_obj.get("manejo_mo_bioles") or {}).get("etapas_mo_bioles") or []
                if etapas_mo:
                    st.markdown("**Momentos sugeridos de aplicación de MO y Biol (Escenario 5):**")
                    st.dataframe(pd.DataFrame(etapas_mo), use_container_width=True, hide_index=True)

            # Guardar escenario elegido en planes_fertilizacion
            st.subheader("💾 Guardar escenario acordado con el productor")
            mapa_guardar = {e["titulo"]: e for e in esc_list}
            col_g1, col_g2 = st.columns([3, 1])
            with col_g1:
                esc_elegido_titulo = st.selectbox("Escenario a guardar en base de datos:", list(mapa_guardar.keys()))
            with col_g2:
                st.write("")
                st.write("")
                if st.button("Guardar plan seleccionado"):
                    esc_obj = mapa_guardar[esc_elegido_titulo]
                    params_base = st.session_state["params_escenarios_actuales"]
                    try:
                        guardado = generar_y_guardar_plan(
                            analisis_suelo_id=params_base["analisis_suelo_id"],
                            cultivo_id=params_base["cultivo_id"],
                            rendimiento_objetivo_t_ha=params_base["rendimiento_objetivo_t_ha"],
                            duracion_ciclo_dias=params_base["duracion_ciclo_dias"],
                            num_fraccionamientos=params_base["num_fraccionamientos"],
                            es_fertirriego=params_base["es_fertirriego"],
                            sistema_manejo=esc_obj["sistema_manejo"],
                            enmienda_kg_ha=params_base["enmienda_kg_ha"],
                            producto_ids_disponibles=params_base["producto_ids_disponibles"],
                        )
                        st.session_state["ultimo_plan_guardado"] = guardado
                        render_plan_detalle(guardado)
                    except Exception as exc:
                        st.error(f"Error al guardar plan: {exc}")

# ------------------------------------------
# TAB 2: PLAN INDIVIDUAL E HISTORIAL
# ------------------------------------------
with tab_individual:
    if suelos and cultivos:
        st.subheader("Calcular plan individual")
        col_i1, col_i2, col_i3 = st.columns(3)
        with col_i1:
            suelo_ind_lbl = st.selectbox("Lote", list(opciones_suelo.keys()), key="ind_suelo")
            cult_ind_lbl = st.selectbox("Cultivo", list(opciones_cultivo.keys()), key="ind_cult")
        with col_i2:
            c_ind = opciones_cultivo[cult_ind_lbl]
            rend_ind = st.number_input(
                "Rendimiento objetivo (t/ha)",
                min_value=0.1,
                value=float(c_ind["rendimiento_referencia_t_ha"]),
                step=0.5,
                key="ind_rend",
            )
            dias_ind = st.number_input(
                "Duración ciclo (días)",
                min_value=15,
                value=int(c_ind["duracion_ciclo_dias"]),
                step=5,
                key="ind_dias",
            )
        with col_i3:
            manejo_ind = st.selectbox(
                "Sistema de manejo",
                ["CONVENCIONAL", "TRANSICION_AGROECOLOGICA", "REGENERATIVO"],
                index=1,
            )
            fracc_ind = st.number_input("Fraccionamientos", min_value=1, value=3, step=1, key="ind_fracc")
            fert_ind = st.checkbox("Es fertirriego", key="ind_fert")

        fert_ind_labels = st.multiselect(
            "Fertilizantes disponibles (opcional)",
            options=list(opciones_fert.keys()),
            key="ind_ferts",
        )
        prods_ind_ids = [opciones_fert[lbl] for lbl in fert_ind_labels] or None

        if st.button("Calcular y guardar plan individual"):
            try:
                res_ind = generar_y_guardar_plan(
                    analisis_suelo_id=str(opciones_suelo[suelo_ind_lbl]["id"]),
                    cultivo_id=str(c_ind["id"]),
                    rendimiento_objetivo_t_ha=float(rend_ind),
                    duracion_ciclo_dias=int(dias_ind),
                    num_fraccionamientos=int(fracc_ind),
                    es_fertirriego=bool(fert_ind),
                    sistema_manejo=manejo_ind,
                    producto_ids_disponibles=prods_ind_ids,
                )
                st.session_state["ultimo_plan_guardado"] = res_ind
            except Exception as exc:
                st.error(f"Error al generar plan: {exc}")

    if st.session_state.get("ultimo_plan_guardado"):
        st.divider()
        render_plan_detalle(st.session_state["ultimo_plan_guardado"])

    st.divider()
    st.subheader("Planes guardados recientemente en Supabase")
    planes_previos = cargar_planes_recientes()
    if planes_previos:
        opciones_prev = {
            f"{(p.get('resultado_json') or {}).get('lote', 'Lote')} · "
            f"{(p.get('resultado_json') or {}).get('cultivo', 'Cultivo')} · "
            f"{p['sistema_manejo']} ({str(p['id'])[:8]})": p
            for p in planes_previos
        }
        prev_lbl = st.selectbox("Seleccionar plan guardado para inspeccionar:", list(opciones_prev.keys()))
        prev_obj = opciones_prev[prev_lbl]
        if prev_obj.get("resultado_json"):
            render_plan_detalle(
                {"plan_id": prev_obj["id"], "estado": prev_obj["estado"], "resultado": prev_obj["resultado_json"]}
            )

# ------------------------------------------
# TAB 3: REGISTRAR NUEVO ANÁLISIS DE SUELO
# ------------------------------------------
with tab_suelo:
    st.subheader("Registrar nuevo análisis de suelo en Supabase")
    with st.form("form_nuevo_suelo"):
        st.markdown("**1. Identificación y ubicación**")
        u1, u2, u3 = st.columns(3)
        nombre_lote = u1.text_input("Nombre del lote *", value="Lote Nuevo")
        nombre_productor = u2.text_input("Productor", placeholder="Ej. Juan Pérez")
        zona = u3.text_input("Zona / Sector", placeholder="Ej. Valle Alto")

        u4, u5, u6 = st.columns(3)
        parroquia = u4.text_input("Parroquia")
        municipio = u5.text_input("Municipio")
        estado = u6.text_input("Estado / Provincia")

        st.markdown("**2. Propiedades físicas y químicas**")
        f1, f2, f3, f4 = st.columns(4)
        profundidad_cm = f1.number_input("Profundidad (cm)", min_value=5.0, value=20.0, step=1.0)
        arena_pct = f2.number_input("Arena (%)", min_value=0.0, max_value=100.0, value=30.0, step=1.0)
        limo_pct = f3.number_input("Limo (%)", min_value=0.0, max_value=100.0, value=40.0, step=1.0)
        arcilla_pct = f4.number_input("Arcilla (%)", min_value=0.0, max_value=100.0, value=30.0, step=1.0)

        q1, q2, q3 = st.columns(3)
        mo_actual_pct = q1.number_input("MO actual (%)", min_value=0.0, value=2.2, step=0.1)
        ph_agua = q2.number_input("pH agua", min_value=3.0, max_value=11.0, value=6.2, step=0.1)
        cic_meq = q3.number_input("CIC (meq/100g)", min_value=0.0, value=12.0, step=0.5)

        st.markdown("**3. Nutrientes (disponible / intercambiable / total)**")
        n1, n2, n3 = st.columns(3)
        with n1:
            n_val = st.number_input("N (valor)", min_value=0.0, value=18.0, step=0.5)
            n_frac = st.selectbox("N fracción", ["disponible", "total"], index=0)
            n_unit = st.selectbox("N unidad", ["ppm", "pct"], index=0)
        with n2:
            p_val = st.number_input("P (valor)", min_value=0.0, value=6.0, step=0.5)
            p_frac = st.selectbox("P fracción", ["disponible", "extractable", "total"], index=0)
            p_unit = st.selectbox("P unidad", ["ppm", "pct"], index=0)
        with n3:
            k_val = st.number_input("K (valor)", min_value=0.0, value=0.35, step=0.05)
            k_frac = st.selectbox("K fracción", ["intercambiable", "disponible", "total"], index=0)
            k_unit = st.selectbox("K unidad", ["cmol_kg", "ppm", "pct"], index=0)

        submitted = st.form_submit_button("Guardar análisis de suelo", type="primary")
        if submitted:
            if abs((arena_pct + limo_pct + arcilla_pct) - 100.0) > 0.5:
                st.error("La suma de Arena, Limo y Arcilla debe ser 100%.")
            else:
                nutrientes_db = {}
                for el, clave_db, val, frac, unit in [
                    ("N", "N_mineral", n_val, n_frac, n_unit),
                    ("P", "P", p_val, p_frac, p_unit),
                    ("K", "K", k_val, k_frac, k_unit),
                ]:
                    factor = FACTORES_A_PPM_DEFAULT.get((el, unit), 1.0)
                    nutrientes_db[clave_db] = {
                        "valor": round(float(val) * factor, 2),
                        "unidad": "ppm",
                        "tipo_fraccion": frac,
                        "metodo": METODOS_DEFAULT.get((el, frac), "Estandar"),
                        "valor_original": round(float(val), 4),
                        "unidad_original": unit,
                    }

                try:
                    with get_conn() as conn:
                        row = conn.execute(
                            """
                            INSERT INTO public.analisis_suelos (
                                nombre_lote, nombre_productor, zona, parroquia, municipio, estado,
                                profundidad_cm, arena_pct, limo_pct, arcilla_pct,
                                mo_actual_pct, ph_agua, cic_meq_100g, nutrientes_json
                            )
                            VALUES (
                                %s::varchar, %s::varchar, %s::varchar, %s::varchar, %s::varchar, %s::varchar,
                                %s::numeric, %s::numeric, %s::numeric, %s::numeric,
                                %s::numeric, %s::numeric, %s::numeric, %s::jsonb
                            )
                            RETURNING id, nombre_lote, clase_textural_calculada;
                            """,
                            (
                                nombre_lote,
                                nombre_productor or None,
                                zona or None,
                                parroquia or None,
                                municipio or None,
                                estado or None,
                                profundidad_cm,
                                arena_pct,
                                limo_pct,
                                arcilla_pct,
                                mo_actual_pct,
                                ph_agua,
                                cic_meq,
                                json.dumps(nutrientes_db),
                            ),
                        ).fetchone()
                        conn.commit()
                    limpiar_caches()
                    st.success(
                        f"Lote **{row['nombre_lote']}** guardado correctamente "
                        f"(Textura: `{row.get('clase_textural_calculada') or 'calculada'}`). Recarga o cambia de pestaña para usarlo."
                    )
                except Exception as exc:
                    st.error(f"Error al guardar análisis de suelo: {exc}")