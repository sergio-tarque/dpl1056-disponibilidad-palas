import pandas as pd
import pytest

import datos as D


def ts(s: str) -> pd.Timestamp:
    return pd.Timestamp(s)


def tabla(filas):
    """Construye una mini tabla maestra con las columnas que usa el pipeline."""
    cols = ["Codigo Detención", "DM", "Equipo", "Hora Inicio", "Hora Término", "Mantenimiento", "TIPO DE PERDIDA"]
    return pd.DataFrame([f + ["NP MECANICA"] * (7 - len(f)) for f in filas], columns=cols)


def test_union_cuenta_una_vez_los_traslapes():
    tramos = pd.DataFrame({"ini": [ts("2026-01-01 10:00"), ts("2026-01-01 11:00")], "fin": [ts("2026-01-01 12:00"), ts("2026-01-01 13:00")]})
    assert D._union(tramos) == [(ts("2026-01-01 10:00"), ts("2026-01-01 13:00"))]


def test_por_dia_corta_en_el_cambio_de_dia_productivo_0800():
    # detención de 06:00 a 10:00: 2 h pertenecen al día anterior (turno B) y 2 h al día nuevo
    horas = D._por_dia([(ts("2026-01-02 06:00"), ts("2026-01-02 10:00"))])
    assert horas == {ts("2026-01-01"): 2.0, ts("2026-01-02"): 2.0}


def test_limpiar_descarta_registros_invalidos():
    df = tabla([
        ["NP-EQ1-1", "Flota 1", "Equipo 1", "01-01-2026 10:00", "01-01-2026 12:00", "NP"],
        ["NP-EQ1-2", "Flota 1", "Equipo 1", "01-01-2026 12:00", "01-01-2026 11:00", "NP"],  # término antes del inicio
        ["NP-EQ1-3", "Flota 1", "Equipo 1", "", "01-01-2026 11:00", "np"],  # sin fecha
    ])
    d, perfil = D.limpiar(df)
    assert len(d) == 1
    assert perfil == {"registros": 3, "sin_fecha": 1, "fin_antes_inicio": 1, "validos": 1}


def test_indicadores_disponibilidad_mttr_y_fallas_unicas():
    df = tabla([
        # una falla NP registrada en dos tramos con el mismo código: cuenta como 1 falla y 3 h
        ["NP-EQ1-1", "Flota 1", "Equipo 1", "01-01-2026 09:00", "01-01-2026 11:00", "NP"],
        ["NP-EQ1-1", "Flota 1", "Equipo 1", "01-01-2026 11:00", "01-01-2026 12:00", "NP"],
        ["PL-EQ1-2", "Flota 1", "Equipo 1", "01-01-2026 14:00", "01-01-2026 17:00", "PL"],
    ])
    d, _ = D.limpiar(df)
    ind = D.indicadores(D.horas_diarias(d), ["equipo"]).iloc[0]
    assert ind["fallas"] == 1
    assert ind["h_det"] == pytest.approx(6.0)
    assert ind["DF"] == pytest.approx(18 / 24)
    assert ind["MTTR"] == pytest.approx(3.0)


def test_disponibilidad_mecanica_suma_eqac_e_interferencia():
    df = tabla([
        ["NP-EQ1-1", "Flota 1", "Equipo 1", "01-01-2026 09:00", "01-01-2026 15:00", "NP", "EQAC"],
        ["NP-EQ1-2", "Flota 1", "Equipo 1", "01-01-2026 16:00", "01-01-2026 22:00", "NP", "NP MECANICA"],
    ])
    d, _ = D.limpiar(df)
    ind = D.indicadores(D.horas_diarias(d), ["equipo"]).iloc[0]
    assert ind["DF"] == pytest.approx(12 / 24)
    assert ind["DMec"] == pytest.approx(18 / 24)


def test_clasificacion_malos_actores():
    import tablero as T

    assert T.clasificar(0.80, 20, 12, 40, 8, 0.70) == "Agudo-crónico"
    assert T.clasificar(0.80, 20, 5, 40, 8, 0.70) == "Crónico"
    assert T.clasificar(0.80, 60, 12, 40, 8, 0.70) == "Agudo"
    assert T.clasificar(0.50, None, None, 40, 8, 0.70) == "Baja DF"
    assert T.clasificar(0.90, 60, 5, 40, 8, 0.70) is None


def test_resumir_comentario():
    import tablero as T

    txt = "AVISO: Baja potencia\nINSPECCION: revisión\nDIAGNOSTICO: Filtros saturados\nEJECUCION: cambio de filtros"
    assert T.resumir(txt) == "Aviso: Baja potencia · Diagnóstico: Filtros saturados"
    assert T.resumir("AVISO: Pauta 50 h\nEJECUCION: Se realiza pauta") == "Aviso: Pauta 50 h · Ejecución: Se realiza pauta"
    assert T.resumir(None) == ""


def test_efecto_anotacion_cuenta_eventos_del_mes():
    d, _ = D.limpiar(tabla([
        ["NP-EQ1-1", "Flota 1", "Equipo 1", "01-10-2026 08:00", "01-10-2026 10:00", "NP"],
        ["NP-EQ2-2", "Flota 1", "Equipo 2", "02-10-2026 08:00", "02-10-2026 11:00", "NP"],
        ["NP-EQ2-3", "Flota 1", "Equipo 2", "02-11-2026 08:00", "02-11-2026 09:00", "NP"],
    ]))
    d["Evento"] = ["Falla HOMBRE AUSENTE", "Revisión hombre ausente", "HOMBRE AUSENTE"]
    d["COMPONENTE_STD"] = ""
    ef = D.efecto_anotacion(d, "2026-10", r"HOMBRE AUSENTE")
    assert ef == {"eventos": 2, "equipos": 2, "horas": 5.0}
