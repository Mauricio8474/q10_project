import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

RUTA_POR_DEFECTO = "data/raw/matricula_observaciones.parquet"

COLUMNAS_OBSERVACION = [
    "Fecha_observacion", "Numero_identificacion", "Periodo_label", "Consecutivo_periodo",
    "Codigo_matricula", "Codigo_programa", "Condicion_matricula", "Fecha_matricula",
    "Fecha_renovacion", "Nombre_nivel",
]

CLAVE_DEDUP = ["Fecha_observacion", "Numero_identificacion", "Periodo_label", "Codigo_programa"]


def registrar_observaciones(df_historico, fecha_observacion=None, ruta=RUTA_POR_DEFECTO):
    """Agrega (nunca sobreescribe) una fila por estudiante/periodo observado en esta
    corrida al registro append-only de matrícula_observaciones. Es la única forma de
    construir, hacia adelante, evidencia real de presencia por periodo — GET /estudiantes
    no la conserva (ver asignar_cohorte en reporte_permanencia.py)."""

    if fecha_observacion is None:
        fecha_observacion = pd.Timestamp.today().normalize()
    else:
        fecha_observacion = pd.Timestamp(fecha_observacion).normalize()

    nuevo = df_historico.copy()
    nuevo["Fecha_observacion"] = fecha_observacion
    cols_presentes = [c for c in COLUMNAS_OBSERVACION if c in nuevo.columns]
    nuevo = nuevo[cols_presentes]

    ruta_path = Path(ruta)
    if ruta_path.exists():
        previo = pd.read_parquet(ruta_path)
    else:
        logger.info("Creando registro de observaciones de matrícula: %s", ruta)
        previo = pd.DataFrame(columns=cols_presentes)

    combinado = pd.concat([previo, nuevo], ignore_index=True)
    clave_presente = [c for c in CLAVE_DEDUP if c in combinado.columns]
    combinado = combinado.drop_duplicates(subset=clave_presente, keep="first").reset_index(drop=True)

    if len(combinado) < len(previo):
        raise RuntimeError(
            "El registro de observaciones se reduciría al escribir (%s -> %s filas) — "
            "abortando para no perder historia irrecuperable" % (len(previo), len(combinado))
        )

    nuevas_filas = len(combinado) - len(previo)
    logger.info(
        "Registro de observaciones de matrícula: %s filas nuevas, %s filas totales (corrida %s)",
        nuevas_filas, len(combinado), fecha_observacion.date()
    )

    try:
        ruta_path.parent.mkdir(parents=True, exist_ok=True)
        combinado.to_parquet(ruta_path, index=False)
        combinado.to_csv(str(ruta_path).replace(".parquet", ".csv"), index=False, encoding="utf-8-sig")
    except PermissionError:
        logger.warning(
            "No se pudo guardar %s (archivo abierto en otro programa) — "
            "las observaciones de esta corrida NO quedaron registradas", ruta_path
        )
        return previo

    return combinado


def cargar_observaciones(ruta=RUTA_POR_DEFECTO, excluir_programas=None):
    ruta_path = Path(ruta)
    if not ruta_path.exists():
        return pd.DataFrame(columns=COLUMNAS_OBSERVACION)

    obs = pd.read_parquet(ruta_path)
    if excluir_programas and "Codigo_programa" in obs.columns:
        obs = obs[~obs["Codigo_programa"].isin(excluir_programas)]
    return obs


def presencia_observada(obs):
    """Pares únicos (Numero_identificacion, Periodo_label) con evidencia directa."""
    if obs is None or obs.empty:
        return pd.DataFrame(columns=["Numero_identificacion", "Periodo_label"])

    return obs[["Numero_identificacion", "Periodo_label"]].drop_duplicates().reset_index(drop=True)


def cobertura_por_periodo(obs, lookup, cola_dias=60, hoy=None):
    """Para cada periodo del lookup, evalúa si el registro de observaciones tiene
    evidencia suficiente para tratar la AUSENCIA en ese periodo como comprobada
    ("confiable") en vez de supuesta por progresión monotónica.

    Un periodo solo puede ser "confiable" si hubo al menos una corrida dentro de su
    ventana viva (Fecha_inicio..Fecha_fin+cola_dias) y una corrida posterior que ya no
    agregó pares nuevos (señal de saturación). Si la ventana+cola ya cerró sin ninguna
    corrida adentro, Puede_ser_confiable queda en False para siempre — no hay forma de
    recuperar esa evidencia retroactivamente.
    """
    if hoy is None:
        hoy = pd.Timestamp.today().normalize()

    if obs is None:
        obs = pd.DataFrame(columns=COLUMNAS_OBSERVACION)
    elif not obs.empty:
        obs = obs.copy()
        obs["Fecha_observacion"] = pd.to_datetime(obs["Fecha_observacion"])

    filas = []
    for _, periodo in lookup.iterrows():
        label = periodo["Label"]
        sub = obs[obs["Periodo_label"] == label] if not obs.empty else obs

        corridas = sub["Fecha_observacion"].drop_duplicates().sort_values() if len(sub) else pd.Series(dtype="datetime64[ns]")
        n_corridas = len(corridas)
        primera_obs = corridas.min() if n_corridas else pd.NaT
        ultima_obs = corridas.max() if n_corridas else pd.NaT

        tiene_fechas = pd.notna(periodo["Fecha_inicio"]) and pd.notna(periodo["Fecha_fin"])
        if tiene_fechas:
            ventana_fin_cola = periodo["Fecha_fin"] + pd.Timedelta(days=cola_dias)
            obs_en_ventana_viva = bool(n_corridas) and bool(
                ((corridas >= periodo["Fecha_inicio"]) & (corridas <= ventana_fin_cola)).any()
            )
            ya_cerro = hoy > ventana_fin_cola
            puede_ser_confiable = obs_en_ventana_viva or not ya_cerro
        else:
            obs_en_ventana_viva = False
            puede_ser_confiable = False

        if n_corridas:
            primera_obs_por_id = sub.groupby("Numero_identificacion")["Fecha_observacion"].min()
            nuevos_en_ultima = int((primera_obs_por_id == ultima_obs).sum())
        else:
            nuevos_en_ultima = 0

        if n_corridas == 0:
            cobertura = "sin_observacion"
        elif obs_en_ventana_viva and n_corridas >= 2 and nuevos_en_ultima == 0:
            cobertura = "confiable"
        else:
            cobertura = "parcial"

        filas.append({
            "Label": label,
            "N_corridas": n_corridas,
            "Primera_obs": primera_obs,
            "Ultima_obs": ultima_obs,
            "Obs_en_ventana_viva": obs_en_ventana_viva,
            "Nuevos_en_ultima_corrida": nuevos_en_ultima,
            "Cobertura": cobertura,
            "Puede_ser_confiable": puede_ser_confiable,
        })

    return pd.DataFrame(filas)
