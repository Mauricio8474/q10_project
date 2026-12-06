import numpy as np
import pandas as pd
import pytest

from src.reporte_permanencia import (
    asignar_cohorte,
    coherencia_cohorte_nivel,
    cohortes_reportables,
    desercion_detalle,
    estado_por_estudiante,
    matriz_permanencia,
    tabla_matriculados_sede_programa,
    tabla_resumen_periodo,
)


@pytest.fixture
def lookup_muestra():
    # Ordenamiento NO es denso a propósito (2025-2.1 consume el valor 3):
    # Orden_label (denso) es lo que debe usarse para aritmética de semestres.
    return pd.DataFrame({
        "Label": ["2025-1", "2025-2", "2026-1", "2026-2", "2027-1"],
        "Fecha_inicio": pd.to_datetime(["2025-01-01", "2025-07-01", "2026-01-01", "2026-06-01", "2027-01-01"]),
        "Fecha_fin": pd.to_datetime(["2025-06-30", "2025-10-05", "2026-03-31", "2026-10-06", "2027-06-30"]),
        "Ordenamiento": [1, 2, 4, 5, 6],
        "Orden_label": [1, 2, 3, 4, 5],
        "Ids": [[3], [5, 4], [6], [7], [8]],
        "Iniciado": [True, True, True, True, False],
    })


@pytest.fixture
def df_historico_muestra():
    filas = [
        # id1: cohorte 2025-2, llega hasta 2026-2 (retenido 2 semestres)
        dict(Numero_identificacion="1", Periodo_label="2026-2", Fecha_matricula="2025-07-21",
             Condicion_matricula="Antiguo", Nombre_nivel="Semestre 03",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Ana"),
        # id2: cohorte 2025-2, se queda en 2026-1 (no renueva a 2026-2)
        dict(Numero_identificacion="2", Periodo_label="2026-1", Fecha_matricula="2025-08-15",
             Condicion_matricula="Antiguo", Nombre_nivel="Semestre 02",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Luis"),
        # id3: cohorte 2025-2, deserta inmediatamente (solo aparece en 2025-2)
        dict(Numero_identificacion="3", Periodo_label="2025-2", Fecha_matricula="2025-09-10",
             Condicion_matricula="Nuevo", Nombre_nivel="Semestre 01",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Eva"),
        # id4: cohorte 2026-1, retenido a 2026-2
        dict(Numero_identificacion="4", Periodo_label="2026-2", Fecha_matricula="2026-02-07",
             Condicion_matricula="Antiguo", Nombre_nivel="Semestre 02",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Mario"),
        # id5: Fecha_matricula cae en el hueco entre 2026-1 y 2026-2 (fuera de ventana)
        dict(Numero_identificacion="5", Periodo_label="2026-1", Fecha_matricula="2026-04-21",
             Condicion_matricula="Nuevo", Nombre_nivel="Semestre 01",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Carla"),
        # id6: Condicion_matricula ausente (NaN)
        dict(Numero_identificacion="6", Periodo_label="2026-2", Fecha_matricula="2026-07-09",
             Condicion_matricula=np.nan, Nombre_nivel="Semestre 01",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Dario"),
        # id7: Reingresante — nivel actual no coincide con el esperado de su cohorte
        dict(Numero_identificacion="7", Periodo_label="2026-2", Fecha_matricula="2026-07-10",
             Condicion_matricula="Reingresante", Nombre_nivel="Semestre 03",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Felipe"),
        # id8: dos matrículas — cambia de programa y de sede entre 2025-2 y 2026-2
        dict(Numero_identificacion="8", Periodo_label="2025-2", Fecha_matricula="2025-07-21",
             Condicion_matricula="Nuevo", Nombre_nivel="Semestre 01",
             Nombre_programa_limpio="PA", Sede="S1", Primer_nombre="Gina"),
        dict(Numero_identificacion="8", Periodo_label="2026-2", Fecha_matricula="2026-07-09",
             Condicion_matricula="Nuevo", Nombre_nivel="Semestre 01",
             Nombre_programa_limpio="PB", Sede="S2", Primer_nombre="Gina"),
        # id9: cohorte 2025-1, NO extraído -> cohorte incompleta
        dict(Numero_identificacion="9", Periodo_label="2026-2", Fecha_matricula="2025-03-01",
             Condicion_matricula="Antiguo", Nombre_nivel="Semestre 05",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Hugo"),
        # id10: preinscripción a 2027-1 (no iniciado) mientras su fila sigue en 2026-2
        # -> Cohorte queda por delante del estado actual (Orden_actual < Orden_cohorte)
        dict(Numero_identificacion="10", Periodo_label="2026-2", Fecha_matricula="2027-02-01",
             Condicion_matricula="Nuevo", Nombre_nivel="Semestre 01",
             Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Iris"),
    ]
    return pd.DataFrame(filas)


LABELS_EXTRAIDOS = ["2025-2", "2026-1", "2026-2"]


@pytest.fixture
def df_historico_con_hueco(df_historico_muestra):
    # id11: cohorte 2025-2 (igual que 1/2/3/8), salta 2026-1 por completo
    # (Reingresante) y reaparece en 2026-2.
    extra = pd.DataFrame([dict(
        Numero_identificacion="11", Periodo_label="2026-2", Fecha_matricula="2025-07-25",
        Condicion_matricula="Reingresante", Nombre_nivel="Semestre 02",
        Nombre_programa_limpio="P1", Sede="S1", Primer_nombre="Karen",
    )])
    return pd.concat([df_historico_muestra, extra], ignore_index=True)


@pytest.fixture
def presencia_con_hueco():
    # Evidencia directa del registro: id1 e id8 SÍ fueron vistos con tag 2026-1.
    # id11 NO tiene par aquí -> es precisamente el hueco que el registro expone.
    return pd.DataFrame({
        "Numero_identificacion": ["1", "8"],
        "Periodo_label": ["2026-1", "2026-1"],
    })


@pytest.fixture
def cobertura_confiable_2026_1(lookup_muestra):
    cobertura = lookup_muestra[["Label"]].copy()
    cobertura["Cobertura"] = cobertura["Label"].apply(
        lambda lbl: "confiable" if lbl == "2026-1" else "sin_observacion"
    )
    return cobertura


@pytest.fixture
def cobertura_parcial(lookup_muestra):
    cobertura = lookup_muestra[["Label"]].copy()
    cobertura["Cobertura"] = "parcial"
    return cobertura


def test_asignar_cohorte_usa_ventanas_reales(df_historico_muestra, lookup_muestra):
    df = asignar_cohorte(df_historico_muestra, lookup_muestra)
    cohorte = df.set_index("Numero_identificacion")["Cohorte"]

    assert cohorte["1"] == "2025-2"
    assert cohorte["2"] == "2025-2"
    assert cohorte["3"] == "2025-2"
    assert cohorte["4"] == "2026-1"
    assert cohorte["6"] == "2026-2"
    assert cohorte["7"] == "2026-2"


def test_asignar_cohorte_fecha_fuera_de_ventana(df_historico_muestra, lookup_muestra):
    df = asignar_cohorte(df_historico_muestra, lookup_muestra)
    fila = df.set_index("Numero_identificacion").loc["5"]

    assert fila["Cohorte"] == "2026-1"
    assert fila["Cohorte_en_ventana"] == False  # noqa: E712


def test_estado_por_estudiante_agrega_por_estudiante(df_historico_muestra, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh).set_index("Numero_identificacion")

    fila = df_est.loc["8"]
    assert fila["Cohorte"] == "2025-2"
    assert fila["Ord_actual"] == 5
    assert fila["Cambio_programa"] == True  # noqa: E712
    assert fila["N_matriculas"] == 2


def test_semestres_cursados_usa_rank_denso(df_historico_muestra, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh).set_index("Numero_identificacion")

    fila = df_est.loc["1"]
    assert fila["Semestres_cursados"] == 3
    assert fila["Nivel_esperado"] == "Semestre 03"


def test_semestres_cursados_no_baja_de_uno_con_preinscripcion_futura(df_historico_muestra, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh).set_index("Numero_identificacion")

    fila = df_est.loc["10"]
    assert fila["Cohorte"] == "2027-1"
    assert fila["Orden_actual"] < fila["Orden_cohorte"]  # el estado actual aún no llega a su cohorte
    assert fila["Semestres_cursados"] == 1
    assert fila["Nivel_esperado"] == "Semestre 01"


def test_matriz_permanencia_cohortes(df_historico_muestra, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, _ = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    matriz = matriz_permanencia(df_est, lookup_muestra, labels_reportables).set_index(
        ["Cohorte", "Periodo_destino"]
    )

    fila = matriz.loc[("2025-2", "2026-1")]
    assert fila["Total_cohorte"] == 4
    assert fila["Permanecen"] == 3


def test_matriz_excluye_periodos_futuros(df_historico_muestra, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, _ = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    matriz = matriz_permanencia(df_est, lookup_muestra, labels_reportables)
    assert "2027-1" not in matriz["Periodo_destino"].values
    assert "2027-1" not in matriz["Cohorte"].values


def test_cohorte_incompleta_excluida_y_marcada(df_historico_muestra, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, incompleta = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    matriz = matriz_permanencia(df_est, lookup_muestra, labels_reportables)
    assert "2025-1" not in matriz["Cohorte"].values

    detalle = desercion_detalle(df_est, labels_reportables, lookup_muestra, incompleta).set_index(
        "Numero_identificacion"
    )
    assert detalle.loc["9", "Cohorte_incompleta"] == True  # noqa: E712
    assert detalle.loc["1", "Cohorte_incompleta"] == False  # noqa: E712


def test_tabla_resumen_periodo_cuenta_todas_las_condiciones(df_historico_muestra, lookup_muestra):
    tabla = tabla_resumen_periodo(df_historico_muestra, lookup_muestra).set_index("Periodo_label")

    assert "Reingresante" in tabla.columns
    assert "Sin_condicion" in tabla.columns

    condiciones = ["Antiguo", "Nuevo", "Reingresante", "Sin_condicion"]
    conteo_por_periodo = df_historico_muestra.groupby("Periodo_label").size()
    for periodo, total in conteo_por_periodo.items():
        assert tabla.loc[periodo, condiciones].sum() == total


def test_coherencia_cohorte_nivel_detecta_rezago(df_historico_muestra, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)

    tabla = coherencia_cohorte_nivel(df_est)
    resumen = tabla[tabla["Cohorte"] == "_RESUMEN_"].iloc[0]
    assert resumen["Tasa_concordancia_pct"] < 100

    discordantes = tabla[(tabla["Cohorte"] == "2026-2") & (tabla["Coincide"] == False)]  # noqa: E712
    assert len(discordantes) > 0


def test_tabla_matriculados_sede_programa(df_historico_muestra, lookup_muestra):
    tabla = tabla_matriculados_sede_programa(df_historico_muestra, lookup_muestra)

    fila = tabla[
        (tabla["Periodo_label"] == "2025-2")
        & (tabla["Sede"] == "S1")
        & (tabla["Nombre_programa_limpio"] == "P1")
        & (tabla["Nombre_nivel"] == "Semestre 01")
    ]
    assert fila["Matriculados"].iloc[0] == 1  # solo id3 (id8 ese periodo está en PA, no P1)


# ---------------------------------------------------
# REGISTRO DE OBSERVACIONES: el reingresante con hueco NO debe contar en el
# checkpoint que saltó cuando el registro ya cubre ese periodo.
# ---------------------------------------------------

def test_reingresante_con_hueco_no_cuenta_en_checkpoint_saltado(
    df_historico_con_hueco, lookup_muestra, presencia_con_hueco, cobertura_confiable_2026_1
):
    df_coh = asignar_cohorte(df_historico_con_hueco, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, _ = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    matriz = matriz_permanencia(
        df_est, lookup_muestra, labels_reportables, presencia_con_hueco, cobertura_confiable_2026_1
    ).set_index(["Cohorte", "Periodo_destino"])

    fila = matriz.loc[("2025-2", "2026-1")]
    assert fila["Total_cohorte"] == 5
    assert fila["Permanecen"] == 3  # id1, id2, id8 — id11 ya NO cuenta (ausencia comprobada)
    assert fila["Cobertura_destino"] == "confiable"

    # en (2025-2 -> 2026-2) sí cuenta: su tag actual ES 2026-2, evidencia directa
    fila_2026_2 = matriz.loc[("2025-2", "2026-2")]
    assert fila_2026_2["Permanecen"] >= fila["Permanecen"]


def test_fallback_inferido_cuando_cobertura_parcial(df_historico_con_hueco, lookup_muestra, cobertura_parcial):
    df_coh = asignar_cohorte(df_historico_con_hueco, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, _ = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    matriz = matriz_permanencia(
        df_est, lookup_muestra, labels_reportables, presencia=None, cobertura=cobertura_parcial
    ).set_index(["Cohorte", "Periodo_destino"])

    fila = matriz.loc[("2025-2", "2026-1")]
    assert fila["Permanecen"] == 4  # sin cobertura confiable, id11 cuenta por inferencia (igual que antes)


def test_columnas_confianza_por_celda(df_historico_con_hueco, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_con_hueco, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, _ = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    matriz = matriz_permanencia(df_est, lookup_muestra, labels_reportables).set_index(
        ["Cohorte", "Periodo_destino"]
    )

    fila = matriz.loc[("2025-2", "2026-1")]
    assert fila["Permanecen_observados"] == 1  # solo id2, cuyo tag ES 2026-1
    assert fila["Permanecen_inferidos"] == 3   # id1, id8, id11 — asumidos por progresión
    assert fila["Base_evidencia"] == "mixta"
    assert fila["Cobertura_destino"] == "sin_observacion"

    for destino in [("2025-2", "2026-2"), ("2026-1", "2026-2")]:
        fila_destino = matriz.loc[destino]
        assert fila_destino["Permanecen_inferidos"] == 0
        assert fila_destino["Base_evidencia"] == "observada"


def test_matriz_sin_log_reproduce_cifras_actuales(df_historico_muestra, lookup_muestra):
    # Regresión: sin registro de observaciones, las cifras deben ser idénticas
    # a las que ya validamos contra datos reales antes de añadir el registro.
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, _ = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    matriz = matriz_permanencia(
        df_est, lookup_muestra, labels_reportables, presencia=None, cobertura=None
    ).set_index(["Cohorte", "Periodo_destino"])

    assert matriz.loc[("2025-2", "2026-1"), "Permanecen"] == 3
    assert matriz.loc[("2025-2", "2026-2"), "Permanecen"] == 2
    assert matriz.loc[("2026-1", "2026-2"), "Permanecen"] == 1  # id4 retenido, id5 no


def test_desercion_detalle_confianza_trayectoria(df_historico_con_hueco, lookup_muestra):
    df_coh = asignar_cohorte(df_historico_con_hueco, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, incompleta = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    detalle = desercion_detalle(df_est, labels_reportables, lookup_muestra, incompleta).set_index(
        "Numero_identificacion"
    )

    assert detalle.loc["11", "Confianza_trayectoria"] == "mixta"
    assert detalle.loc["11", "N_periodos_inferidos"] == 1
    assert detalle.loc["3", "Confianza_trayectoria"] == "observada"


def test_cobertura_no_excluye_cohortes(df_historico_muestra, lookup_muestra, cobertura_parcial):
    # La cobertura de observación es un eje independiente de Cohorte_incompleta:
    # no debe hacer desaparecer celdas de la matriz.
    df_coh = asignar_cohorte(df_historico_muestra, lookup_muestra)
    df_est = estado_por_estudiante(df_coh)
    labels_reportables, _ = cohortes_reportables(df_est, lookup_muestra, LABELS_EXTRAIDOS)

    matriz = matriz_permanencia(df_est, lookup_muestra, labels_reportables, presencia=None, cobertura=cobertura_parcial)

    assert len(matriz) == 3
    assert set(zip(matriz["Cohorte"], matriz["Periodo_destino"])) == {
        ("2025-2", "2026-1"), ("2025-2", "2026-2"), ("2026-1", "2026-2")
    }
