import logging
from pathlib import Path

import numpy as np
import pandas as pd

from .extract_periodos import construir_lookup_periodos, lookup_desde_config
from .observaciones_matricula import cargar_observaciones, cobertura_por_periodo, presencia_observada

logger = logging.getLogger(__name__)


def _detectar_columna_nombre(df):
    for candidata in ("Nombre_completo_estudiante", "Primer_nombre"):
        if candidata in df.columns:
            return candidata
    return None


# ---------------------------------------------------
# ASIGNACIÓN DE COHORTE (a partir de Fecha_matricula, inmutable)
# ---------------------------------------------------

def asignar_cohorte(df, lookup):
    """Agrega Cohorte (entrada real, por Fecha_matricula) y Ord_actual/Orden_actual
    (estado más avanzado confirmado, por Periodo_label) a cada fila.

    Importante: GET /estudiantes?Periodo=X no es una foto histórica inmutable —
    Q10 reescribe el Consecutivo_periodo de un estudiante al periodo donde
    renovó por última vez. Por eso la Cohorte (entrada real) se calcula con
    Fecha_matricula —que sí es estable— y no con Periodo_label.
    """
    df = df.copy()
    lk = lookup.sort_values("Orden_label").reset_index(drop=True)

    df["Fecha_matricula_dt"] = pd.to_datetime(df.get("Fecha_matricula"), errors="coerce")

    sin_fechas = lk["Fecha_inicio"].isna().all()
    if sin_fechas:
        logger.warning(
            "Lookup de periodos sin fechas reales (respaldo de semestre.json) — "
            "no se puede asignar Cohorte por Fecha_matricula"
        )
        df["Cohorte"] = None
        df["Ord_cohorte"] = np.nan
        df["Orden_cohorte"] = np.nan
        df["Cohorte_en_ventana"] = False
    else:
        inicios = lk["Fecha_inicio"].to_numpy()
        fechas = df["Fecha_matricula_dt"].to_numpy()

        con_fecha = df["Fecha_matricula_dt"].notna()
        idx = np.searchsorted(inicios, fechas, side="right") - 1
        idx_series = pd.Series(idx, index=df.index)

        valido = con_fecha & (idx_series >= 0) & (idx_series < len(lk))
        idx_clip = idx_series.clip(0, len(lk) - 1).to_numpy().astype(int)

        df["Cohorte"] = np.where(valido, lk["Label"].to_numpy()[idx_clip], None)
        df["Ord_cohorte"] = np.where(valido, lk["Ordenamiento"].to_numpy()[idx_clip], np.nan)
        df["Orden_cohorte"] = np.where(valido, lk["Orden_label"].to_numpy()[idx_clip], np.nan)

        ventana_inicio = pd.Series(lk["Fecha_inicio"].to_numpy()[idx_clip], index=df.index)
        ventana_fin = pd.Series(lk["Fecha_fin"].to_numpy()[idx_clip], index=df.index)
        df["Cohorte_en_ventana"] = (
            valido
            & (df["Fecha_matricula_dt"] >= ventana_inicio)
            & (df["Fecha_matricula_dt"] <= ventana_fin)
        )

        sin_cohorte = (~valido).sum()
        if sin_cohorte:
            logger.warning(
                "%s registros sin Cohorte asignable (Fecha_matricula ausente o anterior al primer periodo conocido)",
                sin_cohorte
            )
        fuera_ventana = (valido & ~df["Cohorte_en_ventana"]).sum()
        if fuera_ventana:
            logger.info(
                "%s registros con Fecha_matricula fuera de la ventana oficial de su Cohorte (se asignan al periodo vigente más cercano)",
                fuera_ventana
            )

    df["Condicion_matricula_entrada"] = df.get("Condicion_matricula")

    actual = df[["Periodo_label"]].merge(
        lk[["Label", "Ordenamiento", "Orden_label"]].rename(columns={
            "Label": "Periodo_label", "Ordenamiento": "Ord_actual", "Orden_label": "Orden_actual"
        }),
        on="Periodo_label", how="left"
    )
    df["Ord_actual"] = actual["Ord_actual"].values
    df["Orden_actual"] = actual["Orden_actual"].values

    return df


# ---------------------------------------------------
# UN ESTUDIANTE = UNA FILA (agrega entrada real + estado más avanzado)
# ---------------------------------------------------

def estado_por_estudiante(df_coh):
    df = df_coh.sort_values("Fecha_matricula_dt")

    nombre_col = _detectar_columna_nombre(df)

    entrada_cols = ["Cohorte", "Ord_cohorte", "Orden_cohorte", "Fecha_matricula_dt",
                    "Cohorte_en_ventana", "Condicion_matricula_entrada"]
    entrada_cols = [c for c in entrada_cols if c in df.columns]
    entrada = df.groupby("Numero_identificacion")[entrada_cols].first()

    idx_max = df.groupby("Numero_identificacion")["Ord_actual"].idxmax()
    actual_cols = ["Ord_actual", "Orden_actual", "Periodo_label", "Nombre_nivel", "Condicion_matricula",
                   "Sede", "Nombre_programa_limpio"]
    actual_cols = [c for c in actual_cols if c in df.columns]
    if nombre_col:
        actual_cols.append(nombre_col)

    actual = df.loc[idx_max, ["Numero_identificacion"] + actual_cols].set_index("Numero_identificacion")
    actual = actual.rename(columns={"Periodo_label": "Ultimo_periodo"})

    n_matriculas = df.groupby("Numero_identificacion").size().rename("N_matriculas")

    resultado = entrada.join(actual, how="left").join(n_matriculas, how="left")

    if "Nombre_programa_limpio" in df.columns:
        n_programas = df.groupby("Numero_identificacion")["Nombre_programa_limpio"].nunique()
        resultado["Cambio_programa"] = (resultado["N_matriculas"] > 1) & (n_programas.reindex(resultado.index) > 1)
    else:
        resultado["Cambio_programa"] = False

    resultado["Semestres_cursados"] = (resultado["Orden_actual"] - resultado["Orden_cohorte"] + 1)

    # Preinscripción a un periodo futuro: Fecha_matricula ya cae en la ventana de un periodo
    # que todavía no se consulta (ej. "2027-1"), por lo que la Cohorte queda por delante del
    # estado actual (Orden_actual < Orden_cohorte). No es un estudiante "atrasado": se fija en 1.
    preinscritos = resultado["Semestres_cursados"] < 1
    n_preinscritos = int(preinscritos.sum())
    if n_preinscritos:
        logger.info(
            "%s estudiantes con Cohorte posterior a su estado actual (preinscripción a periodo futuro) — "
            "Semestres_cursados fijado en 1", n_preinscritos
        )
    resultado.loc[preinscritos, "Semestres_cursados"] = 1

    resultado["Nivel_esperado"] = resultado["Semestres_cursados"].apply(
        lambda n: f"Semestre {int(n):02d}" if pd.notna(n) else None
    )

    return resultado.reset_index()


# ---------------------------------------------------
# VALIDEZ: ¿qué cohortes tienen todos los periodos posteriores extraídos?
# ---------------------------------------------------

def cohortes_reportables(df_est, lookup, labels_extraidos):
    orden_extraidos = lookup[lookup["Label"].isin(labels_extraidos)].sort_values("Orden_label")
    ordenes = sorted(orden_extraidos["Orden_label"].tolist())

    contiguos = []
    if ordenes:
        esperado = ordenes[-1]
        for orden in reversed(ordenes):
            if orden == esperado:
                contiguos.append(orden)
                esperado -= 1
            else:
                break

    labels_reportables = orden_extraidos[orden_extraidos["Orden_label"].isin(contiguos)]["Label"].tolist()

    faltantes = sorted(set(ordenes) - set(contiguos))
    if faltantes:
        labels_faltantes = orden_extraidos[orden_extraidos["Orden_label"].isin(faltantes)]["Label"].tolist()
        logger.error(
            "Periodos extraídos no forman una racha contigua hasta el más reciente — "
            "se excluyen del análisis de cohortes por incompletos: %s", labels_faltantes
        )

    incompleta = ~df_est["Cohorte"].isin(labels_reportables)
    n_incompletas = int(incompleta.sum())
    if n_incompletas:
        logger.warning(
            "%s estudiantes con Cohorte incompleta (fuera de la racha contigua), excluidos de la matriz de permanencia",
            n_incompletas
        )

    return labels_reportables, incompleta


# ---------------------------------------------------
# TABLAS DE REPORTE
# ---------------------------------------------------

def tabla_resumen_periodo(df, lookup):
    condicion = df["Condicion_matricula"].fillna("Sin_condicion") if "Condicion_matricula" in df.columns \
        else pd.Series("Sin_condicion", index=df.index)

    tabla = pd.crosstab(df["Periodo_label"], condicion)
    total = df.groupby("Periodo_label")["Numero_identificacion"].nunique().rename("Total_matriculados")
    tabla = tabla.join(total).reset_index()

    orden = lookup.set_index("Label")["Orden_label"]
    tabla["_orden"] = tabla["Periodo_label"].map(orden)
    tabla = tabla.sort_values("_orden").drop(columns="_orden").reset_index(drop=True)

    cols = ["Periodo_label", "Total_matriculados"] + [
        c for c in tabla.columns if c not in ("Periodo_label", "Total_matriculados")
    ]
    return tabla[cols]


def tabla_matriculados_sede_programa(df, lookup):
    cols = ["Periodo_label", "Sede", "Nombre_programa_limpio", "Nombre_nivel"]
    cols = [c for c in cols if c in df.columns]

    tabla = df.groupby(cols).agg(Matriculados=("Numero_identificacion", "nunique")).reset_index()

    orden = lookup.set_index("Label")["Orden_label"]
    tabla["_orden"] = tabla["Periodo_label"].map(orden)
    tabla = tabla.sort_values(["_orden"] + cols[1:]).drop(columns="_orden").reset_index(drop=True)
    return tabla


def _resolver_presencia(poblacion, destino, orden_destino, presencia_pares=None, cobertura_destino=None):
    """Decide, por estudiante de `poblacion`, si cuenta como retenido en `destino` y si
    esa decisión está observada (evidencia directa) o inferida (progresión monotónica
    supuesta: "si hoy está más adelante, asumo que pasó por aquí").

    presencia_pares: set de Numero_identificacion con evidencia directa en `destino`
    (del registro append-only de observaciones de matrícula).
    cobertura_destino: "confiable" / "parcial" / "sin_observacion" / None — cuando es
    "confiable", la AUSENCIA de evidencia directa también es una respuesta comprobada
    (no una suposición), porque el registro ya saturó esa ventana.

    Sin registro (presencia_pares/cobertura_destino en None), esto reproduce exactamente
    el comportamiento anterior: retenido = Orden_actual >= Orden_destino.
    """
    presencia_pares = presencia_pares or set()
    ids = poblacion["Numero_identificacion"]
    orden_actual = poblacion["Orden_actual"]

    observado_directo = ids.isin(presencia_pares)
    coincide_tag = orden_actual == orden_destino
    adelante = orden_actual > orden_destino

    if cobertura_destino == "confiable":
        # el registro ya cubrió esta ventana: ausencia de evidencia = ausencia comprobada.
        # coincide_tag también es evidencia directa (su registro actual ES ese periodo),
        # no una suposición — solo lo que queda fuera de ambas es ausencia comprobada.
        retenido = observado_directo | coincide_tag
        fuente = pd.Series("observado", index=poblacion.index)
    else:
        retenido = observado_directo | coincide_tag | adelante
        fuente = pd.Series(
            np.where(observado_directo | coincide_tag, "observado", "inferido"),
            index=poblacion.index
        )

    return retenido, fuente


def matriz_permanencia(df_est, lookup, labels_reportables, presencia=None, cobertura=None):
    orden_lookup = lookup.set_index("Label")
    reportables = sorted(labels_reportables, key=lambda lbl: orden_lookup.loc[lbl, "Orden_label"])

    presencia_por_destino = {}
    if presencia is not None and not presencia.empty:
        for label, grupo in presencia.groupby("Periodo_label"):
            presencia_por_destino[label] = set(grupo["Numero_identificacion"])

    cobertura_por_label = cobertura.set_index("Label")["Cobertura"].to_dict() \
        if cobertura is not None and not cobertura.empty else {}

    filas = []
    for cohorte in reportables:
        poblacion = df_est[df_est["Cohorte"] == cohorte]
        total = len(poblacion)
        if total == 0:
            continue

        orden_cohorte = orden_lookup.loc[cohorte, "Orden_label"]
        n_nuevo = int((poblacion["Condicion_matricula_entrada"] == "Nuevo").sum()) \
            if "Condicion_matricula_entrada" in poblacion.columns else None

        for destino in reportables:
            orden_destino = orden_lookup.loc[destino, "Orden_label"]
            if orden_destino <= orden_cohorte:
                continue

            retenido, fuente = _resolver_presencia(
                poblacion, destino, orden_destino,
                presencia_pares=presencia_por_destino.get(destino),
                cobertura_destino=cobertura_por_label.get(destino),
            )

            permanecen = int(retenido.sum())
            permanecen_obs = int((retenido & (fuente == "observado")).sum())
            permanecen_inf = permanecen - permanecen_obs

            n_reingresantes_inferidos = 0
            if "Condicion_matricula" in poblacion.columns:
                n_reingresantes_inferidos = int((
                    retenido & (fuente == "inferido") & (poblacion["Condicion_matricula"] == "Reingresante")
                ).sum())

            filas.append({
                "Cohorte": cohorte,
                "Periodo_destino": destino,
                "Semestre_destino": int(orden_destino - orden_cohorte + 1),
                "Total_cohorte": total,
                "N_cohorte_nuevo": n_nuevo,
                "Permanecen": permanecen,
                "Permanecen_observados": permanecen_obs,
                "Permanecen_inferidos": permanecen_inf,
                "Base_evidencia": "observada" if permanecen_inf == 0 else "mixta",
                "Cobertura_destino": cobertura_por_label.get(destino, "sin_observacion"),
                "N_reingresantes_inferidos": n_reingresantes_inferidos,
                "Porcentaje_permanencia": round(permanecen / total * 100, 1),
                "Desertan": total - permanecen,
                "Porcentaje_desercion": round((total - permanecen) / total * 100, 1),
            })

    return pd.DataFrame(filas, columns=[
        "Cohorte", "Periodo_destino", "Semestre_destino", "Total_cohorte", "N_cohorte_nuevo",
        "Permanecen", "Permanecen_observados", "Permanecen_inferidos", "Base_evidencia",
        "Cobertura_destino", "N_reingresantes_inferidos",
        "Porcentaje_permanencia", "Desertan", "Porcentaje_desercion"
    ])


def coherencia_cohorte_nivel(df_est):
    datos = df_est.dropna(subset=["Nivel_esperado", "Nombre_nivel"]).copy()
    datos["Coincide"] = datos["Nombre_nivel"] == datos["Nivel_esperado"]

    tabla = datos.groupby(["Cohorte", "Nombre_nivel", "Nivel_esperado", "Coincide"]).size().reset_index(name="N")

    tasa = round(datos["Coincide"].mean() * 100, 1) if len(datos) else float("nan")
    if pd.notna(tasa) and tasa < 90:
        logger.warning("Concordancia Cohorte/Nivel baja: %s%% (<90%%) — revisar ventanas de /periodos", tasa)
    else:
        logger.info("Concordancia Cohorte/Nivel: %s%%", tasa)

    resumen = pd.DataFrame([{
        "Cohorte": "_RESUMEN_", "Nombre_nivel": "", "Nivel_esperado": "", "Coincide": None,
        "N": len(datos), "Tasa_concordancia_pct": tasa,
    }])

    return pd.concat([tabla, resumen], ignore_index=True)


def _trayectoria_estudiante(numero_identificacion, orden_cohorte, orden_actual, reportables_ordenados,
                             orden_por_label, presencia_por_destino, cobertura_por_label):
    """Para un estudiante, recorre los periodos reportables entre su Cohorte y su estado
    actual (los que su trayectoria "reclama" haber transitado) y clasifica cada uno como
    observado (evidencia directa, o cobertura confiable que comprueba ausencia) o
    inferido (progresión monotónica supuesta, sin evidencia)."""

    if pd.isna(orden_cohorte) or pd.isna(orden_actual):
        return "", 0, "sin_datos"

    observados = []
    n_inferidos = 0

    for label in reportables_ordenados:
        orden_label = orden_por_label[label]
        if orden_label <= orden_cohorte or orden_label > orden_actual:
            continue

        pares = presencia_por_destino.get(label, set())
        observado_directo = numero_identificacion in pares
        coincide_tag = orden_actual == orden_label

        if observado_directo or coincide_tag:
            observados.append(label)
        elif cobertura_por_label.get(label) == "confiable":
            # cobertura confiable pero sin evidencia directa: en principio sería una
            # ausencia comprobada en un checkpoint que el estado actual sugiere haber
            # pasado — contradicción real (hueco). Se cuenta como inferido para que
            # Confianza_trayectoria baje a "mixta" y quede visible para revisión manual.
            n_inferidos += 1
        else:
            n_inferidos += 1

    confianza = "observada" if n_inferidos == 0 else "mixta"
    return ";".join(observados), n_inferidos, confianza


def desercion_detalle(df_est, labels_reportables, lookup, incompleta, presencia=None, cobertura=None):
    df = df_est.copy()
    df["Cohorte_incompleta"] = incompleta.reindex(df.index, fill_value=False).values

    orden_lookup = lookup.set_index("Label")["Orden_label"]

    if labels_reportables:
        maximo = max(orden_lookup.loc[lbl] for lbl in labels_reportables)
        df["Activo"] = df["Orden_actual"] == maximo
        reportables_ordenados = sorted(labels_reportables, key=lambda lbl: orden_lookup.loc[lbl])
        orden_por_label = {lbl: orden_lookup.loc[lbl] for lbl in reportables_ordenados}
    else:
        df["Activo"] = False
        reportables_ordenados = []
        orden_por_label = {}

    presencia_por_destino = {}
    if presencia is not None and not presencia.empty:
        for label, grupo in presencia.groupby("Periodo_label"):
            presencia_por_destino[label] = set(grupo["Numero_identificacion"])

    cobertura_por_label = cobertura.set_index("Label")["Cobertura"].to_dict() \
        if cobertura is not None and not cobertura.empty else {}

    trayectorias = df.apply(
        lambda fila: _trayectoria_estudiante(
            fila["Numero_identificacion"], fila.get("Orden_cohorte"), fila.get("Orden_actual"),
            reportables_ordenados, orden_por_label, presencia_por_destino, cobertura_por_label
        ),
        axis=1
    )
    df["Periodos_observados"] = trayectorias.apply(lambda t: t[0])
    df["N_periodos_inferidos"] = trayectorias.apply(lambda t: t[1])
    df["Confianza_trayectoria"] = trayectorias.apply(lambda t: t[2])

    df["Rezagado"] = df["Nombre_nivel"] != df["Nivel_esperado"]

    nombre_col = _detectar_columna_nombre(df)
    cols = ["Numero_identificacion"]
    if nombre_col:
        cols.append(nombre_col)
    cols += ["Cohorte", "Fecha_matricula_dt", "Ultimo_periodo", "Semestres_cursados", "Nivel_esperado",
             "Nombre_nivel", "Rezagado", "Activo", "Condicion_matricula", "Sede", "Nombre_programa_limpio",
             "Cambio_programa", "N_matriculas", "Cohorte_incompleta", "Cohorte_en_ventana",
             "Periodos_observados", "N_periodos_inferidos", "Confianza_trayectoria"]
    cols = [c for c in cols if c in df.columns]

    df = df.sort_values("Activo")
    return df[cols].reset_index(drop=True)


# ---------------------------------------------------
# ORQUESTACIÓN
# ---------------------------------------------------

def generar_reporte_permanencia(lookup=None, observaciones=None):
    logger.info("=== GENERANDO REPORTE DE PERMANENCIA ===")

    try:
        df = pd.read_csv("data/raw/estudiantes_historico.csv")
    except FileNotFoundError as e:
        logger.error("Archivo faltante: %s — ejecute 'python main.py permanencia' primero", e)
        return {}

    if df.empty:
        logger.warning("estudiantes_historico.csv está vacío — nada que reportar")
        return {}

    if lookup is None:
        lookup = construir_lookup_periodos()
    if lookup.empty:
        lookup = lookup_desde_config()
    if lookup.empty:
        logger.error("No hay lookup de periodos disponible — no se puede generar el reporte")
        return {}

    if observaciones is None:
        observaciones = cargar_observaciones()

    tablas = {
        "resumen_periodo": tabla_resumen_periodo(df, lookup),
        "matriculados_periodo": tabla_matriculados_sede_programa(df, lookup),
    }

    if lookup["Fecha_inicio"].notna().any():
        df_coh = asignar_cohorte(df, lookup)
        df_est = estado_por_estudiante(df_coh)

        labels_extraidos = df["Periodo_label"].unique().tolist()
        labels_reportables, incompleta = cohortes_reportables(df_est, lookup, labels_extraidos)

        presencia = presencia_observada(observaciones)
        cobertura = cobertura_por_periodo(observaciones, lookup)
        if observaciones.empty:
            logger.info(
                "Sin registro de observaciones todavía (data/raw/matricula_observaciones.parquet) — "
                "la matriz de permanencia usa el método inferido en todas las celdas, como antes. "
                "Cada corrida desde ahora construye el registro hacia adelante."
            )

        tablas["permanencia_cohorte"] = matriz_permanencia(df_est, lookup, labels_reportables, presencia, cobertura)
        tablas["coherencia_cohorte_nivel"] = coherencia_cohorte_nivel(df_est)
        tablas["desercion_detalle"] = desercion_detalle(
            df_est, labels_reportables, lookup, incompleta, presencia, cobertura
        )
        tablas["cohorte_estudiante"] = df_est
        tablas["cobertura_observacion"] = cobertura
    else:
        logger.warning(
            "Lookup de periodos sin fechas reales — se omiten las hojas de cohortes/permanencia "
            "(solo resumen_periodo y matriculados_periodo)"
        )

    Path("data/reportes").mkdir(parents=True, exist_ok=True)

    for nombre, tabla in tablas.items():
        ruta = f"data/reportes/permanencia_{nombre}.csv"
        try:
            tabla.to_csv(ruta, index=False, encoding="utf-8-sig")
            logger.info("CSV guardado: %s (%s filas)", ruta, len(tabla))
        except PermissionError:
            logger.warning("No se pudo guardar %s (archivo abierto en otro programa)", ruta)

    ruta_excel = "data/reportes/permanencia_estudiantes.xlsx"
    try:
        with pd.ExcelWriter(ruta_excel, engine="openpyxl") as writer:
            for nombre, tabla in tablas.items():
                tabla.to_excel(writer, sheet_name=nombre[:31], index=False)
        logger.info("Excel generado: %s", ruta_excel)
    except PermissionError:
        logger.warning("No se pudo guardar %s (archivo abierto en otro programa)", ruta_excel)

    return tablas
