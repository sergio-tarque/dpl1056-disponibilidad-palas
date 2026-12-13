"""Descarga, limpieza y cálculo de indicadores de la flota de palas LHD.

Indicadores (tiempos reales, sin traslapes):
- Horas calendario: 24 h por equipo y día productivo (TA 08-20 + TB 20-08).
- Horas detenidas: unión de los tramos de detención del equipo (los traslapes se cuentan una vez).
- Disponibilidad física (DF) = (horas calendario - horas detenidas) / horas calendario.
- Fallas = Códigos de Detención NP únicos.
- Disponibilidad mecánica (DMec) = DF + horas detenidas por EQAC e interferencia / horas calendario.
- MTTR = horas NP / fallas.  Frecuencia = fallas / horas disponibles.  MTBF = horas disponibles / fallas.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import requests

URL_DATOS = (
    "https://raw.githubusercontent.com/sergio-tarque/dpl1056-disponibilidad-palas/"
    "main/data/tabla_maestra_anonima.csv"
)
CACHE = Path("data/cache/tabla_maestra_anonima.csv")
URL_ONEMINE = URL_DATOS.replace("tabla_maestra_anonima.csv", "onemine_estados_anonimo.csv")
CACHE_ONEMINE = Path("data/cache/onemine_estados_anonimo.csv")
INICIO_DIA = 8  # el día productivo parte a las 08:00 (turno A)
META_DF = 0.70
META_MTBF = 27.1  # horas, metas del dashboard de disponibilidad (maqueta)
META_MTTR = 10.4

# Equipos en stand-by (reserva): no se muestran en el jack-knife ni cuentan para sus límites.
STAND_BY = {"Equipo 5": "Flota 1", "Equipo 8": "Flota 1"}

# Notas de contexto por mes (AAAA-MM). Explican caídas con causa conocida; "patron" (opcional) busca en el texto
# de los eventos NP del mes para cuantificar el efecto. Para agregar otra, sumar una línea.
ANOTACIONES = {
    "2026-04": {"texto": "Mantención del chancador", "grafico": "utilizacion"},
    "2026-10": {"texto": "Revisión hombre ausente (toda la flota)", "grafico": "disponibilidad",
                "detalle": "la revisión del dispositivo hombre ausente", "contexto": "tras un accidente en otra faena",
                "patron": r"HOMBRE AUSENTE|HOMBRE MUERTO"},
}
NO_MECANICA = {"EQAC", "INTERFERENCIA"}  # detenciones que no son del equipo: suman a la disponibilidad mecánica

log = logging.getLogger(__name__)


def descargar(url: str = URL_DATOS, cache: Path = CACHE, timeout: int = 60) -> Path:
    """Descarga el CSV; si falla la red, usa la última copia en caché."""
    cache.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = requests.get(url, timeout=timeout)
        r.raise_for_status()
        cache.write_bytes(r.content)
        log.info("Datos descargados (%.1f MB)", len(r.content) / 1e6)
    except requests.RequestException as e:
        if not cache.exists():
            raise RuntimeError(f"No se pudo descargar {url} y no hay caché") from e
        log.warning("Descarga fallida (%s); se usa la caché %s", e, cache)
    return cache


def leer(ruta: Path | str) -> pd.DataFrame:
    return pd.read_csv(ruta, sep=";", encoding="utf-8-sig", dtype=str)


def limpiar(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Convierte tipos y descarta registros sin tramo válido. Devuelve (datos, perfil de calidad)."""
    d = df.copy()
    d["ini"] = pd.to_datetime(d["Hora Inicio"], format="%d-%m-%Y %H:%M", errors="coerce")
    d["fin"] = pd.to_datetime(d["Hora Término"], format="%d-%m-%Y %H:%M", errors="coerce")
    d["Mantenimiento"] = d["Mantenimiento"].str.strip().str.upper()
    sin_fecha = d["ini"].isna() | d["fin"].isna()
    invertido = ~sin_fecha & (d["fin"] <= d["ini"])
    perfil = {
        "registros": len(d),
        "sin_fecha": int(sin_fecha.sum()),
        "fin_antes_inicio": int(invertido.sum()),
    }
    d = d[~sin_fecha & ~invertido].copy()
    perfil["validos"] = len(d)
    return d, perfil


def _union(tramos: pd.DataFrame) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Une tramos que se traslapan (misma detención registrada dos veces o tareas en paralelo)."""
    out: list[list[pd.Timestamp]] = []
    for s, e in sorted(zip(tramos["ini"], tramos["fin"])):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [(s, e) for s, e in out]


def _por_dia(tramos: list[tuple[pd.Timestamp, pd.Timestamp]]) -> dict[pd.Timestamp, float]:
    """Reparte las horas de cada tramo en días productivos (08:00 a 08:00)."""
    horas: dict[pd.Timestamp, float] = {}
    for s, e in tramos:
        cur = s
        while cur < e:
            dia = (cur - pd.Timedelta(hours=INICIO_DIA)).normalize()
            corte = min(e, dia + pd.Timedelta(days=1, hours=INICIO_DIA))
            horas[dia] = horas.get(dia, 0.0) + (corte - cur).total_seconds() / 3600
            cur = corte
    return horas


def horas_diarias(d: pd.DataFrame) -> pd.DataFrame:
    """Tabla equipo × día con horas detenidas reales (total, NP y PL) y fallas NP."""
    filas = []
    for (flota, equipo), g in d.groupby(["DM", "Equipo"]):
        tot = _por_dia(_union(g))
        np_ = _por_dia(_union(g[g["Mantenimiento"] == "NP"]))
        pl = _por_dia(_union(g[g["Mantenimiento"] == "PL"]))
        eqi = _por_dia(_union(g[g["TIPO DE PERDIDA"].fillna("").str.strip().str.upper().isin(NO_MECANICA)]))
        for dia in tot:
            filas.append((flota, equipo, dia, tot[dia], np_.get(dia, 0.0), pl.get(dia, 0.0), eqi.get(dia, 0.0)))
    h = pd.DataFrame(filas, columns=["flota", "equipo", "dia", "h_det", "h_np", "h_pl", "h_eqint"])
    # fallas: código NP único, asignado al día productivo en que empieza
    npd = d[d["Mantenimiento"] == "NP"].sort_values("ini").drop_duplicates("Codigo Detención")
    npd = npd.assign(dia=(npd["ini"] - pd.Timedelta(hours=INICIO_DIA)).dt.normalize())
    fallas = npd.groupby(["Equipo", "dia"]).size().rename("fallas").reset_index()
    fallas = fallas.rename(columns={"Equipo": "equipo"})
    h = h.merge(fallas, on=["equipo", "dia"], how="left").fillna({"fallas": 0})
    return calendario(h)


def calendario(h: pd.DataFrame) -> pd.DataFrame:
    """Completa con días sin detención (24 h disponibles) desde el primer registro de cada equipo."""
    fin = h["dia"].max()
    partes = []
    for (flota, equipo), g in h.groupby(["flota", "equipo"]):
        dias = pd.date_range(g["dia"].min(), fin, freq="D")
        base = pd.DataFrame({"flota": flota, "equipo": equipo, "dia": dias})
        partes.append(base.merge(g, on=["flota", "equipo", "dia"], how="left"))
    out = pd.concat(partes, ignore_index=True).fillna({"h_det": 0, "h_np": 0, "h_pl": 0, "h_eqint": 0, "fallas": 0})
    out["h_det"] = out["h_det"].clip(upper=24)
    out["h_cal"] = 24.0
    return out


def indicadores(h: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """DF, MTTR, MTBF y frecuencia agregados por las columnas indicadas."""
    g = h.groupby(por, as_index=False)[["h_cal", "h_det", "h_np", "h_pl", "h_eqint", "fallas"]].sum()
    g["h_disp"] = g["h_cal"] - g["h_det"]
    g["DF"] = g["h_disp"] / g["h_cal"]
    g["DMec"] = (g["h_disp"] + g["h_eqint"]).clip(upper=g["h_cal"]) / g["h_cal"]
    g["MTTR"] = g["h_np"] / g["fallas"].where(g["fallas"] > 0)
    g["MTBF"] = g["h_disp"] / g["fallas"].where(g["fallas"] > 0)
    g["frecuencia"] = g["fallas"] / g["h_disp"].where(g["h_disp"] > 0)
    return g


def efecto_anotacion(d: pd.DataFrame, mes: str, patron: str) -> dict:
    """Eventos NP del mes cuyo texto o componente calza con el patrón: intervenciones, equipos y horas."""
    npd = eventos_np(d)
    npd = npd[npd["ini"].dt.to_period("M").astype(str) == mes]
    m = npd["Evento"].fillna("").str.upper().str.contains(patron) | npd["COMPONENTE_STD"].fillna("").str.upper().str.contains(patron)
    x = npd[m]
    return {"eventos": int(x["Codigo Detención"].nunique()), "equipos": int(x["Equipo"].nunique()), "horas": float(x["horas"].sum())}


def leer_onemine(ruta: Path | str) -> pd.DataFrame:
    """Estados de OneMine resumidos por equipo, día productivo y turno (horas)."""
    om = pd.read_csv(ruta, sep=";", encoding="utf-8-sig")
    om["dia"] = pd.to_datetime(om["dia"], format="%d-%m-%Y")
    return om


def eventos_np(d: pd.DataFrame) -> pd.DataFrame:
    """Eventos NP con horas reales por código (para Pareto de modos y componentes)."""
    npd = d[d["Mantenimiento"] == "NP"].copy()
    npd["horas"] = (npd["fin"] - npd["ini"]).dt.total_seconds() / 3600
    return npd
