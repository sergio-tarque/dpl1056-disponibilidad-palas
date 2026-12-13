"""Anonimiza y resume la exportación de OneMine para subirla al repositorio.

Se ejecuta en el PC del autor cada vez que hay una exportación nueva (igual que la Tabla Maestra).
La llave de equivalencias NUNCA se sube al repositorio: se pasa con --equivalencias desde una carpeta privada.

Uso:
    python herramientas/preparar_onemine.py --entrada "BD ONEMINE.csv" \
        --equivalencias ../privado/equivalencias_equipos.csv

Resultado: data/onemine_estados_anonimo.csv (flota, equipo anónimo, día, turno, estado, descripción, horas),
sin nombres de operadores ni usuarios, comentarios ni códigos reales de equipo.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger("preparar_onemine")
COLUMNAS = ["EQUIPO", "FECHA", "TURNO", "ESTADO", "DESCRIPCION", "DURACION-SEG"]
RENOMBRAR_DESCRIPCION = {"Mantención Programada Ch": "Mantención Programada Chancador"}


def preparar(entrada: Path, equivalencias: Path) -> pd.DataFrame:
    eq = pd.read_csv(equivalencias, sep=";", encoding="utf-8-sig", dtype=str)
    om = pd.read_csv(entrada, sep=";", encoding="utf-8-sig", dtype=str, usecols=COLUMNAS)
    fuera = sorted(set(om["EQUIPO"]) - set(eq["equipo"]))
    if fuera:
        log.info("Equipos que no están en la Tabla Maestra (se excluyen): %s", ", ".join(fuera))
    om = om[om["EQUIPO"].isin(eq["equipo"])].merge(eq[["equipo", "flota", "equipo_anon"]], left_on="EQUIPO", right_on="equipo")
    om["horas"] = pd.to_numeric(om["DURACION-SEG"], errors="coerce") / 3600
    om["DESCRIPCION"] = om["DESCRIPCION"].replace(RENOMBRAR_DESCRIPCION)
    a = (om.groupby(["flota", "equipo_anon", "FECHA", "TURNO", "ESTADO", "DESCRIPCION"], as_index=False)["horas"].sum()
         .rename(columns={"equipo_anon": "equipo", "FECHA": "dia", "TURNO": "turno", "ESTADO": "estado", "DESCRIPCION": "descripcion"}))
    a["horas"] = a["horas"].round(4)
    a["_d"] = pd.to_datetime(a["dia"], format="%d-%m-%Y")
    return a.sort_values(["flota", "equipo", "_d", "turno", "estado"]).drop(columns="_d")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--entrada", required=True, type=Path, help="CSV exportado de OneMine (separador ;)")
    p.add_argument("--equivalencias", required=True, type=Path, help="llave privada equipo real → anónimo (no se sube)")
    p.add_argument("--salida", default=Path("data/onemine_estados_anonimo.csv"), type=Path)
    a = p.parse_args()
    df = preparar(a.entrada, a.equivalencias)
    df.to_csv(a.salida, sep=";", index=False, encoding="utf-8-sig")
    log.info("Escrito %s: %s filas, días %s a %s", a.salida, len(df), df["dia"].iloc[0], df["dia"].iloc[-1])


if __name__ == "__main__":
    main()
