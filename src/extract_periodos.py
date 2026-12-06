import logging

import pandas as pd
import requests
import time

from .config import BASE_URL, HEADERS, PERIODOS_PERMANENCIA
from .utils import guardar_csv, guardar_parquet, request_with_retry

logger = logging.getLogger(__name__)


def obtener_periodos(limit=50):

    offset = 0
    todos = []

    while True:
        params = {"Limit": limit, "Offset": offset}

        response = request_with_retry(
            requests.get,
            f"{BASE_URL}/periodos",
            headers=HEADERS,
            params=params
        )

        if response is None:
            logger.warning("Periodos | Offset %s | Sin respuesta — abortando", offset)
            break

        if response.status_code != 200:
            logger.warning("Periodos | Offset %s | Status %s — abortando", offset, response.status_code)
            break

        data = response.json()

        if not data:
            break

        todos.extend(data)

        if len(data) < limit:
            break

        offset += limit
        time.sleep(0.2)

    return todos


def construir_lookup_periodos(raw=None):
    """DataFrame con una fila por etiqueta de periodo (colapsando sub-periodos
    como "2025-2.1" en "2025-2"), con ventanas de fecha reales y orden denso."""

    if raw is None:
        raw = obtener_periodos()

    if not raw:
        return pd.DataFrame(columns=[
            "Label", "Fecha_inicio", "Fecha_fin", "Ordenamiento", "Orden_label", "Ids", "Iniciado"
        ])

    df = pd.DataFrame(raw)
    df["Fecha_inicio"] = pd.to_datetime(df["Fecha_inicio"])
    df["Fecha_fin"] = pd.to_datetime(df["Fecha_fin"])
    df["Label"] = df["Nombre"].astype(str).str.split(".").str[0]

    lookup = df.groupby("Label").agg(
        Fecha_inicio=("Fecha_inicio", "min"),
        Fecha_fin=("Fecha_fin", "max"),
        Ordenamiento=("Ordenamiento", "min"),
        Ids=("Consecutivo", list),
    ).sort_values("Ordenamiento").reset_index()

    lookup["Orden_label"] = range(1, len(lookup) + 1)
    lookup["Iniciado"] = lookup["Fecha_inicio"] <= pd.Timestamp.today().normalize()

    return lookup[["Label", "Fecha_inicio", "Fecha_fin", "Ordenamiento", "Orden_label", "Ids", "Iniciado"]]


def lookup_desde_config():
    """Fallback si /periodos no responde: usa semestre.json:periodos_permanencia.
    Sin fechas reales, la asignación de Cohorte por Fecha_matricula no es posible."""

    if not PERIODOS_PERMANENCIA:
        return pd.DataFrame(columns=[
            "Label", "Fecha_inicio", "Fecha_fin", "Ordenamiento", "Orden_label", "Ids", "Iniciado"
        ])

    logger.warning(
        "Usando periodos_permanencia de semestre.json como respaldo — "
        "sin fechas reales, la Cohorte por Fecha_matricula no se puede calcular"
    )

    filas = []
    for i, (label, ids) in enumerate(PERIODOS_PERMANENCIA.items(), start=1):
        filas.append({
            "Label": label,
            "Fecha_inicio": pd.NaT,
            "Fecha_fin": pd.NaT,
            "Ordenamiento": i,
            "Orden_label": i,
            "Ids": list(ids),
            "Iniciado": True,
        })

    return pd.DataFrame(filas)


def ejecutar_extraccion_periodos():
    logger.info("=== EXTRAYENDO PERIODOS (/periodos) ===")

    raw = obtener_periodos()
    lookup = construir_lookup_periodos(raw)

    if lookup.empty:
        logger.warning("/periodos no devolvió datos — se usará respaldo de semestre.json")
        return lookup_desde_config()

    for _, fila in lookup.iterrows():
        logger.info(
            "  %s | ids=%s | %s -> %s | iniciado=%s",
            fila["Label"], fila["Ids"], fila["Fecha_inicio"].date(), fila["Fecha_fin"].date(), fila["Iniciado"]
        )

    guardar_parquet(lookup, "periodos.parquet")
    guardar_csv(lookup.assign(Ids=lookup["Ids"].apply(str)), "periodos.csv")

    return lookup
