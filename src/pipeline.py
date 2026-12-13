"""Pipeline del proyecto integrador: descarga → limpieza → indicadores → figuras → página web.

Uso:
    python src/pipeline.py --salida site
    python src/pipeline.py --salida site --local data/tabla_maestra_anonima.csv
"""

from __future__ import annotations

import argparse
import html
import logging
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import datos as D
import figuras as F
import tablero as T

REPO = "sergio-tarque/dpl1056-disponibilidad-palas"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
URL_ACTUALIZAR = f"https://github.com/{REPO}/actions/workflows/pipeline.yml"
log = logging.getLogger("pipeline")


def argumentos() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Genera la página de disponibilidad de la flota de palas.")
    p.add_argument("--salida", default="site", help="carpeta donde se escribe la página")
    p.add_argument("--url", default=D.URL_DATOS, help="URL del CSV anonimizado")
    p.add_argument("--local", default=None, help="usar un CSV local en vez de descargar")
    p.add_argument("--onemine-local", default=None, help="usar un CSV local de OneMine en vez de descargar")
    p.add_argument("--meta", type=float, default=D.META_DF, help="meta de disponibilidad física (0-1)")
    return p.parse_args()


def perfil_calidad(d, h, perfil: dict) -> list[tuple[str, str]]:
    sumadas = ((d["fin"] - d["ini"]).dt.total_seconds() / 3600).sum()
    np_ = d[d["Mantenimiento"] == "NP"]
    causa = (~np_["CAUSA_FALLA"].fillna("").str.startswith(("No determinada", "Sin modo"))).mean()
    return [
        ("Registros en la fuente", f"{perfil['registros']:,}".replace(",", ".")),
        ("Descartados sin fecha u hora", str(perfil["sin_fecha"])),
        ("Descartados con término antes del inicio", str(perfil["fin_antes_inicio"])),
        ("Registros usados", f"{perfil['validos']:,}".replace(",", ".")),
        ("Período cubierto", f"{d['ini'].min():%d-%m-%Y} a {d['fin'].max():%d-%m-%Y}"),
        ("Horas registradas (sumando traslapes)", f"{sumadas:,.0f}".replace(",", ".")),
        ("Horas detenidas reales (uniendo traslapes)", f"{h['h_det'].sum():,.0f}".replace(",", ".")),
        ("Componentes oficiales (estandarizados desde 3.438 variantes escritas)", str(d["COMPONENTE_STD"].nunique())),
        ("Fallas NP con causa identificada en el texto", F.pct(causa)),
        ("Decisión de limpieza", "Las horas detenidas se calculan uniendo tramos que se traslapan (tiempo real), "
                                 "con días productivos de 08:00 a 08:00 (turno A 08-20, turno B 20-08)."),
    ]


def pagina(salida: Path, ctx: dict) -> None:
    figs = "".join(
        "<figure>"
        + (f["html"] if f.get("html") else f'<img src="{f["png"]}" alt="{html.escape(f["alt"])}">')
        + f'<figcaption>{html.escape(f["alt"])}</figcaption></figure>'
        for f in ctx["figuras"]
    )
    filas = "".join(f"<tr><td>{html.escape(a)}</td><td>{html.escape(b)}</td></tr>" for a, b in ctx["calidad"])
    hall = "".join(f"<li>{html.escape(h)}</li>" for h in ctx["hallazgos"])
    rk = ctx["ranking"]
    ranking = "".join(
        f"<tr class=\"{'bajo' if r.DF < ctx['meta'] else ''}\"><td>{i}</td><td>{html.escape(r.equipo)}</td><td>{html.escape(r.flota)}</td>"
        f"<td>{F.pct(r.DF)}</td><td>{F.pct(r.DMec)}</td><td>{f'{r.h_np:,.0f}'.replace(',', '.')}</td><td>{r.fallas:.0f}</td>"
        f"<td>{f'{r.MTTR:.1f}'.replace('.', ',')}</td></tr>"
        for i, r in enumerate(rk.itertuples(), 1)
    )
    kpis = "".join(f'<div class="kpi"><b>{v}</b><span>{k}</span></div>' for k, v in ctx["kpis"])
    informe = f"""<p class="nota">Informe del proyecto con el año completo: no depende de los selectores de semana ni de flota.
Para la jefatura de mantenimiento y planificación: qué equipos y modos de falla priorizar, y si atacar la frecuencia o la duración de las fallas.
Última actualización: <b>{ctx['actualizado']}</b> · datos hasta {ctx['hasta']}.</p>
<h2>Indicadores del año {ctx['anio']}</h2>
<div class="kpis">{kpis}</div>
{figs}
<h2 id="ranking">Malos actores · ranking por horas NP {ctx['anio']}</h2>
<p class="nota">Ordenado por horas detenidas no programadas. En bermellón, los equipos bajo la meta de disponibilidad física.</p>
<div class="tbox"><table class="rk"><thead><tr><th>#</th><th>Equipo</th><th>Flota</th><th>DF</th><th>DMec</th>
<th>Horas NP</th><th>Fallas</th><th>MTTR (h)</th></tr></thead>
<tbody>{ranking}</tbody></table></div>
<h2>Hallazgos</h2><ul>{hall}</ul>
<h2>Recomendación</h2><p>{html.escape(ctx['recomendacion'])}</p>
<h2>Perfil de calidad de los datos</h2><table>{filas}</table>
"""
    tablero = T.html(ctx["tab"], URL_ACTUALIZAR, informe, html.escape(ctx["big_idea"]), ctx["anio"])
    doc = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Disponibilidad de la flota de palas LHD</title>
<script src="{ctx['plotly_cdn']}" charset="utf-8"></script>
<style>{T.CSS}
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;max-width:980px;margin:auto;padding:24px;color:#222;line-height:1.5}}
h1{{font-size:1.7rem;margin-bottom:.2rem}} .big{{font-size:1.02rem;background:#FFF3E8;border-left:5px solid #D55E00;padding:10px 14px;margin:0 0 14px}}
.kpis{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:14px 0}} .kpi{{border:1px solid #ddd;border-radius:8px;padding:10px}}
.kpi b{{display:block;font-size:1.5rem}} .kpi span{{color:#555;font-size:.85rem}}
#p-pro h2{{font-size:1.2rem;margin-top:26px}} figure{{margin:28px 0}} figure img{{max-width:100%}} figcaption{{color:#666;font-size:.85rem}}
table{{border-collapse:collapse;width:100%}} .nota{{color:#666;font-size:.85rem}}
.tbox{{max-height:430px;overflow:auto;border:1px solid #eee}} .rk th{{position:sticky;top:0;background:#fafafa;text-align:right;padding:6px}}
.rk td{{text-align:right;font-variant-numeric:tabular-nums}} .rk td:nth-child(2),.rk td:nth-child(3),.rk th:nth-child(2),.rk th:nth-child(3){{text-align:left}}
.rk tr.bajo td{{color:#D55E00;font-weight:600}} td{{border-bottom:1px solid #eee;padding:6px}} footer{{color:#666;font-size:.85rem;margin-top:30px}}
</style></head><body>
{tablero}
<footer><p><b>Fuente:</b> Tabla Maestra de mantenimiento de la faena, anonimizada (flotas, equipos, empresas y personas).
Uso académico autorizado por el docente del curso DPL1056. <a href="https://github.com/{REPO}">Repositorio</a> ·
<a href="https://github.com/{REPO}/blob/main/data/README.md">Datos y licencia</a>.</p>
<p>El botón «Actualizar» abre GitHub Actions: con «Run workflow» se vuelve a ejecutar el pipeline y la página se publica de nuevo en unos minutos.</p></footer>
</body></html>"""
    (salida / "index.html").write_text(doc, encoding="utf-8")


def main() -> None:
    a = argumentos()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)

    ruta = Path(a.local) if a.local else D.descargar(a.url)
    d, perfil = D.limpiar(D.leer(ruta))
    log.info("Registros válidos: %s de %s", perfil["validos"], perfil["registros"])

    h = D.horas_diarias(d)
    anio = int(h["dia"].max().year)
    h_anio = h[h["dia"].dt.year == anio]
    eq = D.indicadores(h_anio, ["flota", "equipo"])
    flota = D.indicadores(h_anio, ["flota"])
    total = D.indicadores(h_anio.assign(todo="flota"), ["todo"]).iloc[0]
    sem = D.indicadores(h.assign(semana=h["dia"].dt.to_period("W").dt.start_time), ["semana"])
    sem = sem[sem["semana"] + pd.Timedelta(days=6) <= h["dia"].max()]  # solo semanas completas
    ev = D.eventos_np(d)
    ev_anio = ev[ev["ini"].dt.year == anio]
    log.info("Indicadores calculados para %s", anio)

    figs = []
    t, alt = F.df_por_equipo(eq, a.meta, anio, salida / "fig1_df_equipos.png", D.STAND_BY)
    figs.append({"titulo": t, "alt": alt, "png": "fig1_df_equipos.png"})
    t2, alt = F.tendencia_semanal(sem, a.meta, salida / "fig2_tendencia.png", D.ANOTACIONES)
    figs.append({"titulo": t2, "alt": alt, "png": "fig2_tendencia.png"})
    activos = h[~h["equipo"].isin(D.STAND_BY)]  # el jack-knife excluye los equipos en stand-by
    eq_anios = D.indicadores(activos.assign(anio=activos["dia"].dt.year), ["anio", "flota", "equipo"])
    t3, alt = F.jackknife(eq_anios, salida / "fig3_jackknife.html", salida / "fig3_jackknife.png")
    alt += f" Se excluyen los equipos en stand-by ({', '.join(D.STAND_BY)})."
    figs.append({"titulo": t3, "alt": alt, "html": (salida / "fig3_jackknife.html").read_text(encoding="utf-8")})
    jk = (salida / "fig3_jackknife.html").read_text(encoding="utf-8")
    cdn = re.search(r'src="(https://cdn\.plot\.ly/[^"]+)"', jk)
    figs[-1]["html"] = re.sub(r'<script[^>]*src="https://cdn\.plot\.ly/[^"]+"[^>]*></script>', "", jk)
    t4, alt, top3, share3 = F.pareto_sistemas(ev_anio, salida / "fig4_pareto_sistemas.png")
    figs.append({"titulo": t4, "alt": alt, "png": "fig4_pareto_sistemas.png"})
    modo, share_modo = F.modo_principal(ev_anio)
    log.info("Figuras generadas en %s", salida)
    try:
        ruta_om = Path(a.onemine_local) if a.onemine_local else D.descargar(D.URL_ONEMINE, D.CACHE_ONEMINE)
        om = D.leer_onemine(ruta_om)
        log.info("OneMine: %s filas", len(om))
    except (RuntimeError, OSError, ValueError) as e:
        log.warning("Sin datos de OneMine (%s): la página se genera sin utilización", e)
        om = None
    tab = T.construir(h, ev, a.meta, om, d)
    res = T.resumen(tab)
    log.info("Tablero semanal: %s semanas, %s flotas", len(tab["semanas"]), len(tab["flotas"]) - 1)

    # Big Idea: evolución de 12 meses, el mes más bajo y su causa (si tiene nota de contexto) y el sistema principal
    mens = tab["mensual"]["Todas"][-12:]
    df_ini, df_fin = mens[0][1], mens[-1][1]
    bajos = [k for k, m in enumerate(mens) if m[1] < a.meta]

    def mes_txt(m):
        return f"{MESES[int(m[0][5:]) - 1]} de {m[0][:4]}"

    causa, sostener = "Todos los meses cumplieron la meta. ", "Para mantenerla, "
    if bajos:
        k = bajos[-1]
        ult = mens[k]
        nota = D.ANOTACIONES.get(ult[0], {})
        previos = [x for x in bajos if x < k]
        desde = previos[-1] + 1 if previos else 0
        if nota.get("detalle") and desde < k:
            ef = D.efecto_anotacion(d, ult[0], nota["patron"]) if nota.get("patron") else None
            cuanto = f" en {ef['equipos']} equipos, con {F.num(ef['horas'], 0)} h detenidas" if ef and ef["eventos"] else ""
            causa = (f"Desde {mes_txt(mens[desde])} cumple la meta todos los meses salvo {mes_txt(ult)} ({F.pct(ult[1])}), y esa caída "
                     f"no fue desgaste: fue {nota['detalle']}{cuanto}{', ' + nota['contexto'] if nota.get('contexto') else ''}. ")
            sostener = "La flota está en condiciones de sostener la meta; "
        else:
            peor = min(mens, key=lambda m: m[1])
            causa = f"{len(bajos)} de los 12 meses quedaron bajo la meta (el más bajo, {mes_txt(peor)}: {F.pct(peor[1])}). "
            sostener = "Para sostener la meta, "
    big = (f"La disponibilidad de la flota {'subió' if df_fin >= df_ini else 'bajó'} de {F.pct(df_ini)} a {F.pct(df_fin)} en 12 meses. "
           f"{causa}{sostener}el siguiente foco es el {top3[0]}, que concentra la mayor parte de las horas por fallas.")
    hall_nota = []
    for mes, n in D.ANOTACIONES.items():
        if n.get("patron"):
            ef = D.efecto_anotacion(d, mes, n["patron"])
            if ef["eventos"]:
                hall_nota.append(f"En {MESES[int(mes[5:]) - 1]} de {mes[:4]}: {n['texto'].lower()}, {ef['eventos']} intervenciones no programadas "
                                 f"en {ef['equipos']} equipos y {F.num(ef['horas'], 0)} h detenidas; explica la caída de ese mes.")

    peor_f = flota.sort_values("DF").iloc[0]
    peor_e = eq[~eq["equipo"].isin(D.STAND_BY)].sort_values("DF").iloc[0]
    eq_act = eq[~eq["equipo"].isin(D.STAND_BY)]
    bajo = int((eq_act["DF"] < a.meta).sum())
    ctx = {
        "actualizado": datetime.now(ZoneInfo("America/Santiago")).strftime("%d-%m-%Y %H:%M"),
        "hasta": f"{d['fin'].max():%d-%m-%Y}",
        "big_idea": big,
        "kpis": [
            (f"Disponibilidad física {anio}", F.pct(total["DF"])),
            (f"Disponibilidad mecánica {anio}", F.pct(total["DMec"])),
            ("Equipos activos bajo la meta", f"{bajo} de {len(eq_act)}"),
            ("Fallas NP", f"{int(total['fallas']):,}".replace(",", ".")),
            ("MTTR flota", f"{total['MTTR']:.1f} h".replace(".", ",")),
            ("MTBF flota", f"{total['MTBF']:.1f} h".replace(".", ",")),
        ],
        "figuras": figs,
        "tab": tab,
        "plotly_cdn": cdn.group(1) if cdn else "https://cdn.plot.ly/plotly-3.0.1.min.js",
        "anio": anio,
        "meta": a.meta,
        "ranking": eq.sort_values("h_np", ascending=False),
        "hallazgos": [
            f"En la última semana completa (semana {res['semana']['n']}, {res['semana']['ini']} a {res['semana']['fin']}) "
            f"{res['malos']} de {res['total']} equipos son malos actores y {res['agudo_cronicos']} son agudo-crónicos.",
            *hall_nota,
            t, t2, t3, t4,
            f"El modo de falla con más horas NP es «{modo}» ({F.pct(share_modo)} de las horas NP).",
            f"{peor_f['flota']} tiene la menor disponibilidad ({F.pct(peor_f['DF'])}); "
            f"el equipo más bajo es {peor_e['equipo']} ({F.pct(peor_e['DF'])}).",
        ],
        "recomendacion": "Priorizar en el plan de la próxima semana los equipos del cuadrante «agudo y crónico» del jack-knife "
                         "y los tres sistemas principales del Pareto: en los equipos con muchas fallas, reforzar inspección "
                         "y mantenimiento preventivo (frecuencia); en los de reparaciones largas, asegurar repuestos y apoyo (duración).",
        "calidad": perfil_calidad(d, h, perfil),
    }
    pagina(salida, ctx)
    log.info("Página escrita en %s", salida / "index.html")


if __name__ == "__main__":
    main()
