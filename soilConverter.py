from __future__ import annotations

from typing import Any
import psycopg
from psycopg.rows import dict_row


FACTORES_EQ_A_PPM: dict[str, float] = {
    "K": 391.0,
    "CA": 200.4,
    "MG": 121.55,
    "NA": 230.0,
}


class SoilNutrientConverter:
    """Estandariza valores de laboratorio a ppm y kg/ha disponible."""

    def __init__(self, reglas: list[dict[str, Any]] | None = None) -> None:
        self.reglas: list[dict[str, Any]] = reglas or []

    @classmethod
    def from_postgres(cls, db_url: str) -> "SoilNutrientConverter":
        sql = """
            SELECT
                elemento,
                grupo_textural,
                metodo_analitico,
                unidad_entrada,
                factor_a_ppm,
                factor_disponibilidad,
                observaciones
            FROM public.ref_relacion_disponibilidad_nutrientes
        """
        try:
            with psycopg.connect(db_url, row_factory=dict_row) as conn:
                with conn.cursor() as cur:
                    cur.execute(sql)
                    filas = [dict(r) for r in cur.fetchall()]
            return cls(filas)
        except Exception:
            # Si aún no existe la tabla o falla la consulta, opera con fallbacks estándar
            return cls([])

    def find_rule(
        self,
        *,
        elemento: str,
        grupo_textural: str = "Franco",
        tipo_fraccion: str = "disponible",
        metodo_analitico: str | None = None,
        unidad_entrada: str = "ppm",
    ) -> dict[str, Any] | None:
        el = (elemento or "").strip().upper()
        candidatos = [
            r
            for r in self.reglas
            if str(r.get("elemento", "")).upper() == el
            and str(r.get("unidad_entrada", "")) == unidad_entrada
            and (
                "tipo_fraccion" not in r
                or not r.get("tipo_fraccion")
                or str(r.get("tipo_fraccion")) == tipo_fraccion
            )
            and (not metodo_analitico or str(r.get("metodo_analitico", "")) == metodo_analitico)
            and (
                str(r.get("grupo_textural", "")) == grupo_textural
                or str(r.get("grupo_textural", "")) == "TODOS"
            )
        ]

        if not candidatos:
            return None

        candidatos.sort(
            key=lambda r: 0 if str(r.get("grupo_textural", "")) == grupo_textural else 1
        )
        return candidatos[0]

    def convert(
        self,
        *,
        elemento: str,
        valor_entrada: float | int | str | None,
        unidad_entrada: str = "ppm",
        tipo_fraccion: str = "disponible",
        metodo_analitico: str | None = None,
        grupo_textural: str = "Franco",
        profundidad_cm: float = 20.0,
        densidad_aparente: float = 1.3,
    ) -> dict[str, Any] | None:
        if valor_entrada is None or str(valor_entrada).strip() == "":
            return None

        try:
            num_val = float(valor_entrada)
        except (TypeError, ValueError):
            return None

        el = (elemento or "").strip().upper()
        prof = float(profundidad_cm or 20.0)
        da = float(densidad_aparente or 1.3)
        ms_ton_ha = (prof / 100.0) * 10000.0 * da

        regla = self.find_rule(
            elemento=el,
            grupo_textural=grupo_textural,
            tipo_fraccion=tipo_fraccion,
            metodo_analitico=metodo_analitico,
            unidad_entrada=unidad_entrada,
        )

        if unidad_entrada == "pct":
            fallback_factor_ppm = 10000.0
        elif unidad_entrada in ("cmol_kg", "meq_100g"):
            fallback_factor_ppm = FACTORES_EQ_A_PPM.get(el, 1.0)
        else:
            fallback_factor_ppm = 1.0

        fallback_factor_disp = 0.05 if tipo_fraccion == "total" else 1.0

        factor_ppm = float(regla["factor_a_ppm"]) if regla and regla.get("factor_a_ppm") is not None else fallback_factor_ppm
        factor_disp = (
            float(regla["factor_disponibilidad"])
            if regla and regla.get("factor_disponibilidad") is not None
            else fallback_factor_disp
        )

        valor_ppm = num_val * factor_ppm
        kg_ha_bruto = valor_ppm * ms_ton_ha * 0.001
        kg_ha_disponible = kg_ha_bruto * factor_disp

        return {
            "elemento": el,
            "tipo_fraccion": tipo_fraccion,
            "metodo_analitico": (regla.get("metodo_analitico") if regla else None) or metodo_analitico,
            "valor_original": num_val,
            "unidad_original": unidad_entrada,
            "valor_ppm": round(valor_ppm, 4),
            "kg_ha_bruto": round(kg_ha_bruto, 2),
            "factor_disponibilidad": factor_disp,
            "kg_ha_disponible": round(kg_ha_disponible, 2),
            "es_total": tipo_fraccion == "total",
            "observaciones": regla.get("observaciones") if regla else None,
        }