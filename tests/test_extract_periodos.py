import pandas as pd

from src.extract_periodos import construir_lookup_periodos


def test_construir_lookup_periodos_colapsa_subperiodos():
    # Payload real de GET /periodos: "2025-2.1" es un sub-periodo de "2025-2".
    raw = [
        {"Consecutivo": 8, "Nombre": "2027-1", "Fecha_inicio": "2027-01-01T00:00:00",
         "Fecha_fin": "2027-06-30T00:00:00", "Ordenamiento": 6, "Estado": True},
        {"Consecutivo": 7, "Nombre": "2026-2", "Fecha_inicio": "2026-06-01T00:00:00",
         "Fecha_fin": "2026-10-06T00:00:00", "Ordenamiento": 5, "Estado": True},
        {"Consecutivo": 6, "Nombre": "2026-1", "Fecha_inicio": "2026-01-01T00:00:00",
         "Fecha_fin": "2026-03-31T00:00:00", "Ordenamiento": 4, "Estado": True},
        {"Consecutivo": 5, "Nombre": "2025-2.1", "Fecha_inicio": "2025-09-01T00:00:00",
         "Fecha_fin": "2025-10-05T00:00:00", "Ordenamiento": 3, "Estado": True},
        {"Consecutivo": 4, "Nombre": "2025-2", "Fecha_inicio": "2025-07-01T00:00:00",
         "Fecha_fin": "2025-10-05T00:00:00", "Ordenamiento": 2, "Estado": True},
        {"Consecutivo": 3, "Nombre": "2025-1", "Fecha_inicio": "2025-01-01T00:00:00",
         "Fecha_fin": "2025-06-30T00:00:00", "Ordenamiento": 1, "Estado": True},
    ]

    lookup = construir_lookup_periodos(raw)

    assert lookup["Label"].tolist() == ["2025-1", "2025-2", "2026-1", "2026-2", "2027-1"]
    assert lookup["Orden_label"].tolist() == [1, 2, 3, 4, 5]  # denso, a pesar del salto en Ordenamiento

    fila_25_2 = lookup.set_index("Label").loc["2025-2"]
    assert sorted(fila_25_2["Ids"]) == [4, 5]
    assert pd.notna(fila_25_2["Fecha_inicio"])
