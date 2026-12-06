import logging

import pandas as pd

from .config import EXCLUIR_PROGRAMAS, PERIODOS_PERMANENCIA
from .extract_estudiantes import obtener_estudiantes, separar_sede_programa
from .extract_periodos import ejecutar_extraccion_periodos, lookup_desde_config
from .observaciones_matricula import registrar_observaciones
from .utils import guardar_csv, guardar_parquet

logger = logging.getLogger(__name__)


def _slug(periodo_label):
    return periodo_label.replace("/", "-").replace(" ", "_")


def _extraer_periodo(label, ids_periodo):
    registros = []
    for periodo_id in ids_periodo:
        logger.info("Periodo %s (id=%s)", label, periodo_id)
        data = obtener_estudiantes(periodo_id)
        registros.extend(data)
        logger.info("  id=%s: %s estudiantes", periodo_id, len(data))

    df = pd.DataFrame(registros)
    if df.empty:
        logger.warning("Periodo %s: sin estudiantes", label)
        return df

    df["Periodo_label"] = label

    if "Nombre_programa" in df.columns:
        df[["Sede", "Nombre_programa_limpio"]] = df["Nombre_programa"].apply(
            lambda x: pd.Series(separar_sede_programa(x))
        )

    dedup_cols = [c for c in ("Numero_identificacion", "Consecutivo_periodo") if c in df.columns]
    df = df.drop_duplicates(subset=dedup_cols, keep="first").reset_index(drop=True)

    return df


def _labels_a_extraer(lookup):
    candidatos = lookup[lookup["Iniciado"]].sort_values("Ordenamiento")

    if PERIODOS_PERMANENCIA:
        etiquetas = set(PERIODOS_PERMANENCIA.keys())
        candidatos = candidatos[candidatos["Label"].isin(etiquetas)]
        logger.info("Usando override de semestre.json: %s", candidatos["Label"].tolist())
    else:
        logger.info("Periodos descubiertos vía /periodos: %s", candidatos["Label"].tolist())

    return candidatos


def ejecutar_extraccion_historico(lookup=None):
    logger.info("=== EXTRAYENDO ESTUDIANTES POR PERIODO (PERMANENCIA) ===")

    if lookup is None:
        lookup = ejecutar_extraccion_periodos()
    if lookup.empty:
        lookup = lookup_desde_config()
    if lookup.empty:
        logger.warning("No hay periodos para extraer (ni /periodos ni semestre.json)")
        return pd.DataFrame(), lookup

    candidatos = _labels_a_extraer(lookup)
    if candidatos.empty:
        logger.warning("Ningún periodo coincide con el filtro — nada que extraer")
        return pd.DataFrame(), lookup

    frames = []
    for _, fila in candidatos.iterrows():
        df_periodo = _extraer_periodo(fila["Label"], fila["Ids"])
        if not df_periodo.empty:
            frames.append(df_periodo)

    if not frames:
        logger.warning("No se extrajo ningún periodo histórico")
        return pd.DataFrame(), lookup

    df_sin_filtrar = pd.concat(frames, ignore_index=True)
    guardar_parquet(df_sin_filtrar, "estudiantes_historico_sin_filtrar.parquet")
    guardar_csv(df_sin_filtrar, "estudiantes_historico_sin_filtrar.csv")

    try:
        registrar_observaciones(df_sin_filtrar)
    except Exception:
        logger.exception(
            "No se pudo actualizar el registro de observaciones de matrícula — "
            "continúa la extracción (el reporte de permanencia seguirá funcionando en modo inferido)"
        )

    df_historico = df_sin_filtrar
    if "Codigo_programa" in df_historico.columns:
        for label, grupo in df_sin_filtrar.groupby("Periodo_label"):
            excluidos = grupo[grupo["Codigo_programa"].isin(EXCLUIR_PROGRAMAS)]["Numero_identificacion"].nunique()
            if excluidos:
                logger.info("Periodo %s: %s estudiantes excluidos (programas no relevantes)", label, excluidos)
        df_historico = df_sin_filtrar[~df_sin_filtrar["Codigo_programa"].isin(EXCLUIR_PROGRAMAS)].copy()

    for label, grupo in df_historico.groupby("Periodo_label"):
        guardar_parquet(grupo, f"estudiantes_{_slug(label)}.parquet")
        guardar_csv(grupo, f"estudiantes_{_slug(label)}.csv")
        logger.info("Periodo %s: %s estudiantes guardados", label, len(grupo))

    guardar_parquet(df_historico, "estudiantes_historico.parquet")
    guardar_csv(df_historico, "estudiantes_historico.csv")
    logger.info(
        "Histórico combinado: %s registros, %s periodos",
        len(df_historico), df_historico["Periodo_label"].nunique()
    )

    return df_historico, lookup
