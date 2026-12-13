"""Figuras del proyecto: PNG con matplotlib y la figura interactiva con plotly (HTML).

Paleta Okabe-Ito (apta para daltonismo). Cada función devuelve el título calculado
desde los datos y el texto alternativo de la figura.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402

FOCO = "#D55E00"  # bermellón: lo que hay que mirar
GRIS = "#BBBBBB"
AZUL = "#0072B2"
COLORES_FLOTA = {"Flota 1": "#0072B2", "Flota 2": "#E69F00", "Flota 3": "#009E73"}
FUENTE = "Fuente: Tabla Maestra de mantenimiento, datos anonimizados."
NO_FALLA = ("PLAN MATRIZ", "No aplica", "REPARACION MAYOR", "SUCIO", "MANTENCION", "Falla funcional (por definir)")

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def pct(x: float) -> str:
    return f"{x * 100:.1f}".replace(".", ",") + " %"


def num(x: float, dec: int = 1) -> str:
    """Número en formato chileno: 1.234,5"""
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _guardar(fig, ruta: Path) -> None:
    fig.text(0.01, 0.01, FUENTE, fontsize=8, color="#555555")
    fig.savefig(ruta, dpi=130, bbox_inches="tight")
    plt.close(fig)


def df_por_equipo(ind: pd.DataFrame, meta: float, anio: int, ruta: Path, stand_by=()) -> tuple[str, str]:
    """Comparación: disponibilidad física de cada equipo frente a la meta (los equipos en stand-by, aparte y en gris claro)."""
    t = ind.sort_values("DF")
    sb = t["equipo"].isin(stand_by)
    bajo = (t["DF"] < meta) & ~sb
    activos = int((~sb).sum())
    titulo = f"{int(bajo.sum())} de {activos} equipos activos están bajo la meta de {pct(meta)} de disponibilidad en {anio}"
    etiquetas = t["equipo"] + " (" + t["flota"] + ")" + np.where(sb, " · stand-by", "")
    colores = ["#E4E4E4" if s_ else (FOCO if b else GRIS) for s_, b in zip(sb, bajo)]
    fig, ax = plt.subplots(figsize=(9, max(5, len(t) * 0.22)))
    ax.barh(etiquetas, t["DF"], color=colores)
    ax.axvline(meta, color="black", lw=1, ls="--")
    ax.text(meta, len(t) - 0.5, f" meta {pct(meta)}", va="bottom", fontsize=9)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_xlabel("Disponibilidad física")
    ax.set_title(titulo, loc="left", fontsize=12, fontweight="bold")
    _guardar(fig, ruta)
    alt = (f"Barras horizontales con la disponibilidad física de {len(t)} equipos en {anio}; en bermellón los {int(bajo.sum())} "
           f"equipos activos bajo la meta"
           + (f"; en gris claro los {int(sb.sum())} en stand-by ({', '.join(sorted(t.loc[sb, 'equipo']))}), que no cuentan." if sb.any() else "."))
    return titulo, alt


def tendencia_semanal(sem: pd.DataFrame, meta: float, ruta: Path, anotaciones: dict | None = None) -> tuple[str, str]:
    """Tendencia: disponibilidad semanal de la flota en las últimas 52 semanas; marca la caída reciente y su causa si se conoce."""
    s = sem.tail(52).reset_index(drop=True)
    anotaciones = anotaciones or {}
    u12 = s.tail(12)
    k = u12["DF"].idxmin()
    rec = s["DF"].tail(4).mean()
    nota = anotaciones.get(f"{s.loc[k, 'semana']:%Y-%m}", {})
    if rec - s.loc[k, "DF"] > 0.03 and k < len(s) - 4:
        mes = MESES[s.loc[k, "semana"].month - 1]
        titulo = f"La disponibilidad se recuperó a {pct(rec)} en las últimas 4 semanas, tras caer a {pct(s.loc[k, 'DF'])} en {mes}"
    else:
        ult, ant = s["DF"].tail(12).mean(), s["DF"].iloc[-24:-12].mean()
        titulo = f"La disponibilidad de la flota {'subió' if ult >= ant else 'bajó'} de {pct(ant)} a {pct(ult)} en las últimas 12 semanas"
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(s["semana"], s["DF"], color=GRIS, lw=1)
    ax.plot(s["semana"].tail(12), s["DF"].tail(12), color=FOCO, lw=2.5)
    ax.axhline(meta, color="black", lw=1, ls="--")
    ax.text(s["semana"].iloc[0], meta, f" meta {pct(meta)}", va="bottom", fontsize=9)
    if nota:
        ax.annotate(nota["texto"], xy=(s.loc[k, "semana"], s.loc[k, "DF"]), xytext=(-150, -28), textcoords="offset points",
                    fontsize=9, color="#333333", arrowprops={"arrowstyle": "-", "color": "#777777"})
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_ylabel("Disponibilidad física semanal")
    ax.set_title(titulo, loc="left", fontsize=12, fontweight="bold")
    _guardar(fig, ruta)
    alt = (f"Línea con la disponibilidad semanal de la flota en 52 semanas; las últimas 12 en bermellón, con mínimo de "
           f"{pct(s.loc[k, 'DF'])}" + (f", marcado con la nota «{nota['texto']}»" if nota else "") + f" y promedio de {pct(rec)} en las últimas 4.")
    return titulo, alt


def _limites(t: pd.DataFrame) -> tuple[float, float]:
    """Límites de la flota: frecuencia = fallas / h disponibles (×100); MTTR = h NP / fallas."""
    return t["fallas"].sum() / t["h_disp"].sum() * 100, t["h_np"].sum() / t["fallas"].sum()


def _titulo_jk(t: pd.DataFrame, anio: int) -> str:
    lf, lm = _limites(t)
    n = int(((t["frecuencia"] * 100 > lf) & (t["MTTR"] > lm)).sum())
    return f"{n} equipos fallan más seguido y demoran más en repararse que el promedio de la flota en {anio}"


def jackknife(ind_anio: pd.DataFrame, ruta_html: Path, ruta_png: Path) -> tuple[str, str]:
    """Interactiva: jack-knife por equipo (frecuencia vs MTTR) con selector de año; la leyenda filtra por flota."""
    t = ind_anio[ind_anio["fallas"] > 0].copy()
    t["frec100"] = t["frecuencia"] * 100
    anios = sorted(t["anio"].unique())
    ult = anios[-1]
    fig = go.Figure()
    trazas = []
    for anio in anios:
        for flota, g in t[t["anio"] == anio].groupby("flota"):
            fig.add_trace(go.Scatter(
                x=g["frec100"], y=g["MTTR"], mode="markers+text", name=flota, legendgroup=flota, visible=bool(anio == ult),
                text=g["equipo"].str.replace("Equipo ", "E"), textposition="top center",
                marker={"size": 11, "color": COLORES_FLOTA.get(flota, AZUL)}, customdata=g[["equipo", "fallas", "h_np", "DF"]],
                hovertemplate="%{customdata[0]}<br>Fallas: %{customdata[1]:.0f}<br>Horas NP: %{customdata[2]:.0f}"
                "<br>MTTR: %{y:.1f} h<br>Fallas/100 h: %{x:.2f}<br>DF: %{customdata[3]:.1%}<extra></extra>",
            ))
            trazas.append(anio)
        # límites de la flota en el año: líneas punteadas como trazas (funcionan en escala logarítmica)
        u = t[t["anio"] == anio]
        lf, lm = _limites(u)
        xs, ys = [u["frec100"].min() * 0.8, u["frec100"].max() * 1.25], [u["MTTR"].min() * 0.8, u["MTTR"].max() * 1.25]
        for x, y, nombre in (([lf, lf], ys, f"Límite frecuencia {lf:.2f}"), (xs, [lm, lm], f"Límite MTTR {lm:.1f} h")):
            fig.add_trace(go.Scatter(x=x, y=y, mode="lines", line={"dash": "dash", "color": "black", "width": 1},
                                     name=nombre, showlegend=False, hoverinfo="name", visible=bool(anio == ult)))
            trazas.append(anio)

    botones = [{"label": str(a), "method": "update",
                "args": [{"visible": [x == a for x in trazas]}, {"title.text": _titulo_jk(t[t["anio"] == a], a)}]}
               for a in anios]
    titulo = _titulo_jk(t[t["anio"] == ult], ult)
    fig.update_layout(
        title={"text": titulo, "x": 0}, template="simple_white", height=560, margin={"b": 110},
        xaxis_type="log", yaxis_type="log",
        xaxis_title="Frecuencia de fallas (fallas por 100 h disponibles = 100/MTBF), escala log.",
        yaxis_title="MTTR (horas), escala log.",
        updatemenus=[{"buttons": botones, "active": len(anios) - 1, "x": 1, "xanchor": "right", "y": 1.13, "yanchor": "top"}],
        legend={"title": {"text": "Flota (clic para filtrar)"}},
        annotations=[{"text": FUENTE + " Líneas punteadas: límites de la flota en el año.", "x": 0, "y": -0.25, "xref": "paper",
                      "yref": "paper", "showarrow": False, "font": {"size": 10}},
                     {"text": "Agudo y crónico", "x": 1, "y": 1, "xref": "paper", "yref": "paper", "showarrow": False, "font": {"color": FOCO}}],
    )
    fig.write_html(ruta_html, include_plotlyjs="cdn", full_html=False)
    # versión estática (PNG) del último año
    u = t[t["anio"] == ult]
    lf, lm = _limites(u)
    f2, ax = plt.subplots(figsize=(8, 5))
    for flota, g in u.groupby("flota"):
        ax.scatter(g["frec100"], g["MTTR"], color=COLORES_FLOTA.get(flota, AZUL), label=flota)
    ax.axvline(lf, color="black", ls="--", lw=1)
    ax.axhline(lm, color="black", ls="--", lw=1)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Fallas por 100 h disponibles (log)")
    ax.set_ylabel("MTTR (horas, log)")
    ax.legend(frameon=False)
    ax.set_title(titulo, loc="left", fontsize=11, fontweight="bold")
    _guardar(f2, ruta_png)
    n = int(((u["frec100"] > lf) & (u["MTTR"] > lm)).sum())
    alt = f"Dispersión de {len(u)} equipos en {ult}: frecuencia de fallas en X y MTTR en Y; {n} quedan sobre ambos límites. Selector de año arriba a la derecha."
    return titulo, alt


def pareto_sistemas(ev: pd.DataFrame, ruta: Path) -> tuple[str, str, list[str], float]:
    """A elección: Pareto de horas de detención NP por sistema del equipo."""
    e = ev[~ev["MODO_FALLA"].fillna("").str.startswith(NO_FALLA)]
    p = e.groupby("SISTEMA_STD")["horas"].sum().sort_values(ascending=False)
    acum = p.cumsum() / p.sum()
    top3, t3 = [x.replace("_", " ").lower() for x in p.index[:3]], acum.iloc[min(2, len(acum) - 1)]
    titulo = f"Tres sistemas ({', '.join(top3)}) concentran {pct(t3)} de las horas de detención NP"
    q = p[::-1]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(q.index.str.replace("_", " "), q.values, color=[FOCO if i >= len(q) - 3 else GRIS for i in range(len(q))])
    for y, (v, a) in enumerate(zip(q.values, acum[::-1].values)):
        ax.text(v, y, f"  {pct(a)} acum.", va="center", fontsize=8, color="#555555")
    ax.set_xlabel("Horas de detención NP")
    ax.set_title(titulo, loc="left", fontsize=12, fontweight="bold")
    _guardar(fig, ruta)
    alt = f"Barras de horas NP por sistema con su porcentaje acumulado; los 3 primeros en bermellón suman {pct(t3)}."
    return titulo, alt, top3, t3


def modo_principal(ev: pd.DataFrame) -> tuple[str, float]:
    """Modo de falla con más horas NP y su participación."""
    e = ev[~ev["MODO_FALLA"].fillna("").str.startswith(NO_FALLA)]
    p = e.groupby("MODO_FALLA")["horas"].sum().sort_values(ascending=False)
    return p.index[0], p.iloc[0] / p.sum()
