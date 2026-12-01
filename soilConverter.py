export class SoilNutrientConverter {
  constructor(reglas = []) {
    this.reglas = reglas;
  }

  /**
   * Carga las reglas directamente desde Supabase
   */
  static async fromSupabase(supabaseClient) {
    const { data, error } = await supabaseClient
      .from('ref_relacion_disponibilidad_nutrientes')
      .select(
        'elemento, grupo_textural, metodo_analitico, unidad_entrada, tipo_fraccion, factor_a_ppm, factor_disponibilidad, etiqueta_ui, observaciones'
      );

    if (error) throw new Error(`Error cargando reglas de suelo: ${error.message}`);
    return new SoilNutrientConverter(data || []);
  }

  /**
   * Busca la regla más específica (prioriza grupo_textural exacto sobre 'TODOS')
   */
  findRule({ elemento, grupoTextural = 'Franco', tipoFraccion = 'disponible', metodoAnalitico, unidadEntrada }) {
    const el = elemento.toUpperCase();
    const candidatos = this.reglas.filter(
      (r) =>
        r.elemento.toUpperCase() === el &&
        r.tipo_fraccion === tipoFraccion &&
        r.unidad_entrada === unidadEntrada &&
        (!metodoAnalitico || r.metodo_analitico === metodoAnalitico) &&
        (r.grupo_textural === grupoTextural || r.grupo_textural === 'TODOS')
    );

    if (!candidatos.length) return null;

    // Priorizar textura específica antes que 'TODOS'
    candidatos.sort((a, b) => (a.grupo_textural === grupoTextural ? -1 : 1));
    return candidatos[0];
  }

  /**
   * Convierte el valor de laboratorio a ppm y kg/ha disponible
   */
  convert({
    elemento,
    valorEntrada,
    unidadEntrada = 'ppm',
    tipoFraccion = 'disponible',
    metodoAnalitico = null,
    grupoTextural = 'Franco',
    profundidadCm = 20,
    densidadAparente = 1.3,
  }) {
    const numVal = Number(valorEntrada) || 0;
    const msTonHa = (profundidadCm / 100) * 10000 * densidadAparente;

    const regla = this.findRule({
      elemento,
      grupoTextural,
      tipoFraccion,
      metodoAnalitico,
      unidadEntrada,
    });

    // Fallbacks estándar si no hay regla exacta en BD
    const fallbackFactorPpm =
      unidadEntrada === 'pct' ? 10000 :
      unidadEntrada === 'cmol_kg' || unidadEntrada === 'meq_100g'
        ? ({ K: 391, Ca: 200.4, Mg: 121.55, Na: 230 }[elemento] || 1)
        : 1;

    const fallbackFactorDisp = tipoFraccion === 'total' ? 0.05 : 1.0;

    const factorPpm = regla ? Number(regla.factor_a_ppm) : fallbackFactorPpm;
    const factorDisp = regla ? Number(regla.factor_disponibilidad) : fallbackFactorDisp;

    const valorPpm = numVal * factorPpm;
    const kgHaBruto = valorPpm * msTonHa * 0.001;
    const kgHaDisponible = kgHaBruto * factorDisp;

    return {
      elemento,
      tipo_fraccion: tipoFraccion,
      metodo_analitico: regla?.metodo_analitico || metodoAnalitico,
      valor_original: numVal,
      unidad_original: unidadEntrada,
      valor_ppm: Number(valorPpm.toFixed(4)),
      kg_ha_bruto: Number(kgHaBruto.toFixed(2)),
      factor_disponibilidad: factorDisp,
      kg_ha_disponible: Number(kgHaDisponible.toFixed(2)),
      es_total: tipoFraccion === 'total',
      observaciones: regla?.observaciones || null,
    };
  }
}