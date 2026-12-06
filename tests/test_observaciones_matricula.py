import pandas as pd

from src.observaciones_matricula import (
    COLUMNAS_OBSERVACION,
    cargar_observaciones,
    cobertura_por_periodo,
    registrar_observaciones,
)


def _lookup_un_periodo(fecha_inicio="2026-01-01", fecha_fin="2026-03-31"):
    return pd.DataFrame({
        "Label": ["2026-1"],
        "Fecha_inicio": pd.to_datetime([fecha_inicio]),
        "Fecha_fin": pd.to_datetime([fecha_fin]),
        "Ordenamiento": [1],
        "Orden_label": [1],
        "Ids": [[6]],
        "Iniciado": [True],
    })


def test_periodo_cerrado_antes_del_log_nunca_es_confiable():
    # La ventana viva de 2026-1 (+60 días de cola) termina el 2026-05-30.
    # Las dos únicas corridas del registro ocurren DESPUÉS de esa fecha.
    lookup = _lookup_un_periodo()
    obs = pd.DataFrame({
        "Periodo_label": ["2026-1", "2026-1"],
        "Fecha_observacion": pd.to_datetime(["2026-06-15", "2026-07-01"]),
        "Numero_identificacion": ["1", "1"],
    })

    cobertura = cobertura_por_periodo(obs, lookup, cola_dias=60, hoy=pd.Timestamp("2026-08-01"))
    fila = cobertura.iloc[0]

    assert fila["N_corridas"] == 2
    assert fila["Nuevos_en_ultima_corrida"] == 0
    assert fila["Obs_en_ventana_viva"] == False  # noqa: E712
    assert fila["Cobertura"] == "parcial"
    assert fila["Puede_ser_confiable"] == False  # noqa: E712


def test_cobertura_confiable_requiere_saturacion():
    lookup = _lookup_un_periodo()

    # Corrida 1 (dentro de la ventana viva) + corrida 2 que agrega un estudiante nuevo -> parcial
    obs_parcial = pd.DataFrame({
        "Periodo_label": ["2026-1", "2026-1"],
        "Fecha_observacion": pd.to_datetime(["2026-02-01", "2026-03-15"]),
        "Numero_identificacion": ["1", "2"],
    })
    cobertura = cobertura_por_periodo(obs_parcial, lookup, hoy=pd.Timestamp("2026-04-01"))
    assert cobertura.iloc[0]["Cobertura"] == "parcial"
    assert cobertura.iloc[0]["Puede_ser_confiable"] == True  # noqa: E712 (ventana sigue abierta)

    # Corrida 3, mismos estudiantes, no agrega a nadie nuevo -> confiable (saturó)
    obs_confiable = pd.concat([obs_parcial, pd.DataFrame({
        "Periodo_label": ["2026-1", "2026-1"],
        "Fecha_observacion": pd.to_datetime(["2026-05-01", "2026-05-01"]),
        "Numero_identificacion": ["1", "2"],
    })], ignore_index=True)
    cobertura2 = cobertura_por_periodo(obs_confiable, lookup, hoy=pd.Timestamp("2026-06-01"))
    assert cobertura2.iloc[0]["Cobertura"] == "confiable"
    assert cobertura2.iloc[0]["Puede_ser_confiable"] == True  # noqa: E712


def test_append_idempotente_misma_fecha(tmp_path):
    ruta = tmp_path / "obs.parquet"
    df = pd.DataFrame({
        "Numero_identificacion": ["1", "2"],
        "Periodo_label": ["2026-2", "2026-2"],
        "Codigo_programa": ["P1", "P1"],
        "Condicion_matricula": ["Nuevo", "Nuevo"],
    })

    r1 = registrar_observaciones(df, fecha_observacion="2026-08-15", ruta=str(ruta))
    r2 = registrar_observaciones(df, fecha_observacion="2026-08-15", ruta=str(ruta))

    assert len(r1) == 2
    assert len(r2) == 2  # la segunda corrida el mismo día no duplica nada


def test_append_no_sobreescribe_filas_previas(tmp_path):
    ruta = tmp_path / "obs.parquet"

    df1 = pd.DataFrame({
        "Numero_identificacion": ["1"],
        "Periodo_label": ["2026-1"],
        "Codigo_programa": ["P1"],
        "Nombre_nivel": ["Semestre 01"],
    })
    registrar_observaciones(df1, fecha_observacion="2026-02-01", ruta=str(ruta))

    # Segunda corrida, fecha distinta, el mismo estudiante ya avanzó de nivel
    df2 = pd.DataFrame({
        "Numero_identificacion": ["1"],
        "Periodo_label": ["2026-1"],
        "Codigo_programa": ["P1"],
        "Nombre_nivel": ["Semestre 02"],
    })
    resultado = registrar_observaciones(df2, fecha_observacion="2026-03-01", ruta=str(ruta))

    assert len(resultado) == 2  # la fila del día 02-01 sobrevive, no se pisa
    assert sorted(resultado["Nombre_nivel"].tolist()) == ["Semestre 01", "Semestre 02"]


def test_cargar_observaciones_sin_archivo(tmp_path):
    ruta = tmp_path / "no_existe.parquet"
    obs = cargar_observaciones(ruta=str(ruta))

    assert obs.empty
    assert list(obs.columns) == COLUMNAS_OBSERVACION
