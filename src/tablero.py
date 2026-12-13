"""Datos del tablero semanal de malos actores (estilo de la maqueta del curso anterior).

Se calculan todas las combinaciones de semana y flota y se guardan en un JSON dentro de
la página: los selectores de año, semana y flota funcionan sin servidor (GitHub Pages).

Clasificación de cada equipo en la semana (límites = valores de su flota en esa semana):
- Crónico: MTBF bajo el límite (falla seguido).
- Agudo: MTTR sobre el límite (demora en reparar).
- Agudo-crónico: ambos.  Baja DF: solo está bajo la meta de disponibilidad física.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

import datos as D

TODAS = "Todas"
NO_FALLA = ("PLAN MATRIZ", "No aplica", "REPARACION MAYOR", "SUCIO", "MANTENCION", "Falla funcional (por definir)")
ORDEN = {"Agudo-crónico": 0, "Crónico": 1, "Agudo": 2, "Baja DF": 3}


def _r(x, n=1):
    return None if x is None or pd.isna(x) else round(float(x), n)


def semana_de(dia: pd.Series) -> pd.Series:
    """Lunes de la semana (lunes a domingo, días productivos de 08:00 a 08:00)."""
    return dia - pd.to_timedelta(dia.dt.weekday, unit="D")


def clasificar(df_: float, mtbf, mttr, lim_mtbf, lim_mttr, meta: float) -> str | None:
    cron = mtbf is not None and not pd.isna(mtbf) and mtbf < lim_mtbf
    agu = mttr is not None and not pd.isna(mttr) and mttr > lim_mttr
    if cron and agu:
        return "Agudo-crónico"
    if cron:
        return "Crónico"
    if agu:
        return "Agudo"
    if df_ < meta:
        return "Baja DF"
    return None


SECCIONES = ("AVISO", "INSPECCION", "DIAGNOSTICO", "EJECUCION", "PENDIENTES DE EJECUCION", "PENDIENTES")


def resumir(texto, largo: int = 320) -> str:
    """Comentario del evento: aviso, diagnóstico y pendientes (o el inicio del texto)."""
    if not isinstance(texto, str) or not texto.strip():
        return ""
    partes, actual = {}, None
    for linea in texto.replace("\r", "").split("\n"):
        cab, _, resto = linea.partition(":")
        if cab.strip().upper() in SECCIONES:
            actual = cab.strip().upper()
            partes[actual] = resto.strip()
        elif actual and linea.strip():
            partes[actual] = (partes[actual] + " " + linea.strip()).strip()
    orden = [("AVISO", "Aviso"), ("DIAGNOSTICO", "Diagnóstico"), ("PENDIENTES DE EJECUCION", "Pendiente"), ("PENDIENTES", "Pendiente")]
    out = " · ".join(f"{n}: {partes[k]}" for k, n in orden if partes.get(k))
    if not out or ("DIAGNOSTICO" not in partes and "PENDIENTES DE EJECUCION" not in partes and partes.get("EJECUCION")):
        out = (out + " · " if out else "") + ("Ejecución: " + partes["EJECUCION"] if partes.get("EJECUCION") else " ".join(texto.split()))
    return out if len(out) <= largo else out[: largo - 1].rstrip() + "…"


def construir(h: pd.DataFrame, ev: pd.DataFrame, meta: float, om: pd.DataFrame | None = None, todos: pd.DataFrame | None = None) -> dict:
    h = h.assign(semana=semana_de(h["dia"]))
    fin_datos = h["dia"].max()
    completas = sorted(s for s in h["semana"].unique() if s + pd.Timedelta(days=6) <= fin_datos)
    h = h[h["semana"].isin(completas)]
    clave = {s: f"{s.isocalendar().year}-S{s.isocalendar().week:02d}" for s in completas}
    semanas = [
        {"id": clave[s], "anio": int(s.isocalendar().year), "n": int(s.isocalendar().week),
         "ini": f"{s:%d-%m-%Y}", "fin": f"{s + pd.Timedelta(days=6):%d-%m-%Y}"}
        for s in completas
    ]
    flotas = sorted(h["flota"].unique())
    todo = pd.concat([h, h.assign(flota=TODAS)])

    # KPIs por flota y semana
    sem = D.indicadores(todo, ["flota", "semana"])
    kpi = {}
    for f, g in sem.groupby("flota"):
        g = g.sort_values("semana")
        kpi[f] = {clave[s]: [_r(a, 4), _r(b, 4), _r(c), _r(d_), int(e)]
                  for s, a, b, c, d_, e in zip(g["semana"], g["DF"], g["DMec"], g["MTBF"], g["MTTR"], g["fallas"])}

    # Equipos: límites de su propia flota en la semana
    lim = D.indicadores(h[~h["equipo"].isin(D.STAND_BY)], ["flota", "semana"]).set_index(["flota", "semana"])
    eq = D.indicadores(h, ["flota", "equipo", "semana"])
    eq = eq.join(lim[["MTBF", "MTTR"]].rename(columns={"MTBF": "lim_mtbf", "MTTR": "lim_mttr"}), on=["flota", "semana"])
    eqs: dict = {f: {} for f in [TODAS, *flotas]}
    limites: dict = {f: {} for f in flotas}
    for (f, s), g in eq.groupby(["flota", "semana"]):
        filas = []
        for r in g.itertuples():
            c = clasificar(r.DF, r.MTBF, r.MTTR, r.lim_mtbf, r.lim_mttr, meta)
            filas.append([r.equipo, _r(r.DF, 4), _r(r.MTBF), _r(r.MTTR), _r(r.h_np, 0), c,
                          bool(pd.notna(r.MTBF) and r.MTBF < r.lim_mtbf), bool(pd.notna(r.MTTR) and r.MTTR > r.lim_mttr)])
        eqs[f][clave[s]] = filas
        eqs[TODAS].setdefault(clave[s], []).extend(filas)
        limites[f][clave[s]] = [_r(g["lim_mtbf"].iloc[0]), _r(g["lim_mttr"].iloc[0])]

    # Eventos NP de la semana (día productivo del inicio)
    ev = ev.assign(dia=(ev["ini"] - pd.Timedelta(hours=D.INICIO_DIA)).dt.normalize())
    ev = ev.assign(semana=semana_de(ev["dia"]), Turno=ev["Turno"].fillna("").str.strip().str.upper())
    ev = ev[ev["semana"].isin(completas)].rename(columns={"DM": "flota"})
    ev["hp"] = pd.to_numeric(ev["Horas Personas"].fillna("").str.replace(",", "."), errors="coerce")
    ev_t = pd.concat([ev, ev.assign(flota=TODAS)])
    sis, modos, perd, emp, tur = {}, {}, {}, {}, {}

    def top(serie, n=None):
        serie = serie.sort_values(ascending=False)
        return [[str(k).replace("_", " "), _r(v, 0)] for k, v in serie.head(n).items() if v >= 0.5]

    for (f, s), g in ev_t.groupby(["flota", "semana"]):
        c = clave[s]
        gf = g[~g["MODO_FALLA"].fillna("").str.startswith(NO_FALLA)]
        sis.setdefault(f, {})[c] = top(gf.groupby("SISTEMA_STD")["horas"].sum())
        modos.setdefault(f, {})[c] = top(gf.groupby("MODO_FALLA")["horas"].sum(), 10)
        perd.setdefault(f, {})[c] = top(g.groupby(g["TIPO DE PERDIDA"].fillna("SIN TIPO").str.strip())["horas"].sum())
        u = g.drop_duplicates("Codigo Detención")
        em = pd.DataFrame({"h": g.groupby("RESPONSABLE")["horas"].sum(), "f": u.groupby("RESPONSABLE").size(),
                           "hh": g.groupby("RESPONSABLE")["hp"].sum()}).fillna(0).sort_values("h", ascending=False)
        emp.setdefault(f, {})[c] = [[k, _r(r.h, 0), int(r.f), _r(r.hh, 0)] for k, r in em.head(8).iterrows()]
        tur.setdefault(f, {})[c] = {t: [int((u["Turno"] == t).sum()), _r(g.loc[g["Turno"] == t, "horas"].sum(), 0)] for t in ("A", "B")}

    # Detalle para supervisores: solo las últimas 12 semanas (para que la página no pese demasiado)
    ult12 = completas[-12:]
    eventos, repetidas = {}, {}
    cols = ["Equipo", "ini", "fin", "horas", "Turno", "COMPONENTE_STD", "MODO_FALLA", "RESPONSABLE", "TIPO DE PERDIDA"]
    for (f, s), g in ev_t[ev_t["semana"].isin(ult12)].groupby(["flota", "semana"]):
        g = g.sort_values("ini", ascending=False)
        eventos.setdefault(f, {})[clave[s]] = [
            [a, f"{b:%d-%m %H:%M}", f"{c_:%d-%m %H:%M}", _r(x), t, str(co).title(), str(mo), str(re), str(tp).strip()]
            for a, b, c_, x, t, co, mo, re, tp in g[cols].values]
    ff = ev_t[~ev_t["MODO_FALLA"].fillna("").str.startswith(NO_FALLA)].drop_duplicates(["flota", "Codigo Detención"])
    for s in ult12:
        fin_s = s + pd.Timedelta(days=7, hours=D.INICIO_DIA)
        v = ff[(ff["ini"] < fin_s) & (ff["ini"] >= fin_s - pd.Timedelta(days=30))]
        for f, g in v.groupby("flota"):
            r = g.groupby(["Equipo", "COMPONENTE_STD"]).agg(n=("ini", "size"), u=("ini", "max")).reset_index()
            r = r[r["n"] >= 3].sort_values(["n", "u"], ascending=False)
            repetidas.setdefault(f, {})[clave[s]] = [[a, str(b).title(), int(n), f"{u:%d-%m}"] for a, b, n, u in r.values]

    # Comentarios de los equipos con más horas detenidas (últimas 12 semanas)
    comentarios = {}
    if todos is not None:
        hs = h[h["semana"].isin(ult12)]
        top_eq = hs.groupby(["flota", "semana", "equipo"])["h_det"].sum().reset_index()
        for s in ult12:
            w0 = s + pd.Timedelta(hours=D.INICIO_DIA)
            w1 = w0 + pd.Timedelta(days=7)
            v = todos[(todos["ini"] < w1) & (todos["fin"] > w0)].copy()
            v["h_sem"] = (v["fin"].clip(upper=w1) - v["ini"].clip(lower=w0)).dt.total_seconds() / 3600
            v = v.groupby(["DM", "Equipo", "Codigo Detención"]).agg(
                h=("h_sem", "sum"), ini=("ini", "min"), fin=("fin", "max"), tipo=("Mantenimiento", "first"),
                comp=("COMPONENTE_STD", "first"), txt=("Evento", "first")).reset_index()
            for f in [TODAS, *flotas]:
                t = top_eq[top_eq["semana"] == s]
                t = t if f == TODAS else t[t["flota"] == f]
                filas = []
                for r in t.sort_values("h_det", ascending=False).head(5).itertuples():
                    if r.h_det < 12:
                        continue
                    e = v[v["Equipo"] == r.equipo].sort_values("h", ascending=False).head(2)
                    filas.append([r.equipo, r.flota, _r(r.h_det, 0),
                                  [[str(x.comp).title(), x.tipo, _r(x.h, 0), f"{x.ini:%d-%m %H:%M}", f"{x.fin:%d-%m %H:%M}", resumir(x.txt)] for x in e.itertuples()]])
                comentarios.setdefault(f, {})[clave[s]] = filas

    # OneMine: utilización y razones de demora (solo donde hay datos)
    util, demoras, util_tur, util_mes, util_eq = {}, {}, {}, {}, {}
    if om is not None and len(om):
        o = om.assign(semana=semana_de(om["dia"]))
        o = pd.concat([o, o.assign(flota=TODAS)])
        piv = o.pivot_table(index=["flota", "semana"], columns="estado", values="horas", aggfunc="sum").fillna(0)
        for (f, s), r in piv.iterrows():
            if s in clave:
                util.setdefault(f, {})[clave[s]] = _r(r.get("Operativo", 0) / max(r.get("Operativo", 0) + r.get("Demora", 0), 1e-9), 4)
        pt = o.pivot_table(index=["flota", "semana", "turno"], columns="estado", values="horas", aggfunc="sum").fillna(0)
        for (f, s, t), r in pt.iterrows():
            if s in clave:
                util_tur.setdefault(f, {}).setdefault(clave[s], {})[t] = _r(r.get("Operativo", 0) / max(r.get("Operativo", 0) + r.get("Demora", 0), 1e-9), 4)
        pe = om.assign(semana=semana_de(om["dia"])).pivot_table(index=["flota", "semana", "equipo"], columns="estado", values="horas", aggfunc="sum").fillna(0)
        for (f, s, e_), r in pe.iterrows():
            if s in clave:
                u_ = _r(r.get("Operativo", 0) / max(r.get("Operativo", 0) + r.get("Demora", 0), 1e-9), 4)
                for ff_ in (f, TODAS):
                    util_eq.setdefault(ff_, {}).setdefault(clave[s], {})[e_] = u_
        dm = o[o["estado"] == "Demora"]
        for (f, s), g in dm.groupby(["flota", "semana"]):
            if s in clave:
                demoras.setdefault(f, {})[clave[s]] = top(g.groupby("descripcion")["horas"].sum(), 10)
        om_m = o.assign(mes=o["dia"].dt.to_period("M")).pivot_table(index=["flota", "mes"], columns="estado", values="horas", aggfunc="sum").fillna(0)
        for (f, p_), r in om_m.iterrows():
            util_mes.setdefault(f, {})[str(p_)] = _r(r.get("Operativo", 0) / max(r.get("Operativo", 0) + r.get("Demora", 0), 1e-9), 4)

    # Evolución mensual (solo meses completos): DF, DMec, equipos disponibles, horas PL y NP, utilización
    m = todo.assign(mes=todo["dia"].dt.to_period("M"))
    ult_mes = fin_datos.to_period("M")
    if (fin_datos + pd.Timedelta(days=1)).to_period("M") == ult_mes:
        m = m[m["mes"] < ult_mes]
    mes = D.indicadores(m, ["flota", "mes"])
    dias = m.groupby(["flota", "mes"])["dia"].nunique()
    neq = m.groupby(["flota", "mes"])["equipo"].nunique()
    mensual = {}
    for r in mes.itertuples():
        k = (r.flota, r.mes)
        mensual.setdefault(r.flota, []).append([str(r.mes), _r(r.DF, 4), _r(r.DMec, 4), _r(r.h_disp / (24 * dias[k]), 1), int(neq[k]),
                                                 _r(r.h_pl, 0), _r(r.h_np, 0), util_mes.get(r.flota, {}).get(str(r.mes))])

    return {"meta": meta, "anotaciones": D.ANOTACIONES, "stand_by": list(D.STAND_BY),
            "meta_mtbf": D.META_MTBF, "meta_mttr": D.META_MTTR, "flotas": [TODAS, *flotas], "semanas": semanas,
            "kpi": kpi, "equipos": eqs, "limites": limites, "sistemas": sis, "modos": modos, "perdidas": perd, "empresas": emp,
            "turnos": tur, "eventos": eventos, "repetidas": repetidas, "comentarios": comentarios, "util": util, "util_turno": util_tur,
            "util_equipo": util_eq, "demoras": demoras,
            "mensual": mensual, "detalle_desde": clave[ult12[0]]}


def resumen(datos: dict, flota: str = TODAS) -> dict:
    """Lectura de la última semana (para la Big Idea, los hallazgos y las pruebas)."""
    s = datos["semanas"][-1]
    filas = [x for x in datos["equipos"][flota].get(s["id"], []) if x[5]]
    return {"semana": s, "malos": len(filas), "total": len(datos["equipos"][flota].get(s["id"], [])),
            "agudo_cronicos": sum(1 for x in filas if x[5] == "Agudo-crónico")}


def a_json(datos: dict) -> str:
    def conv(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        raise TypeError(type(o))
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=conv).replace("</", "<\\/")


CSS = """
.tab{margin:0 0 26px}
.tab .cab{display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px}
.tab h1{margin:0;font-size:1.45rem} .tab .sub{color:#555;font-size:.9rem}
.tab .sel{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:flex-end}
.tab select{padding:6px 10px;border:1px solid #999;border-radius:8px;background:#fff;font-size:1.1rem;font-weight:600;color:#222;min-width:70px}
.tab .sel label{font-size:1rem;color:#444}
.tab select option{font-size:16px;font-weight:400;padding:4px 8px}
.tab .cab>div:last-child{margin-left:auto}
.tab .act{display:flex;gap:10px;align-items:center;justify-content:flex-end;color:#666;font-size:.8rem;margin-top:6px}
.tab .btn2{border:1px solid #0072B2;color:#0072B2;border-radius:8px;padding:5px 12px;text-decoration:none;font-weight:600;background:#fff}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}
.card{border:1px solid #ddd;border-radius:10px;padding:10px 14px;background:#fff}
.card .k{color:#444;font-size:.85rem} .card .v{font-size:1.9rem;font-weight:600;margin:2px 0}
.card .m{font-size:.8rem;color:#555} .card.focus{border:2px solid #0072B2;background:#EEF5FB}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}
.panel{border:1px solid #ddd;border-radius:10px;padding:14px 16px;background:#fff;margin:14px 0}
.panel h3{margin:0 0 2px;font-size:1.05rem} .panel .d{color:#555;font-size:.85rem;margin:0 0 8px}
.ma{width:100%;border-collapse:collapse;font-size:.88rem;font-variant-numeric:tabular-nums}
.ma th{color:#555;font-weight:400;text-align:right;padding:4px 6px;border:0}
.ma td{text-align:right;padding:3px 6px;border:0} .ma td:first-child,.ma th:first-child,.ma th:nth-child(2){text-align:left}
.ma td.bar{position:relative;width:32%} .ma .b{height:15px;background:#0072B2;border-radius:3px}
.ma .meta{position:absolute;top:0;bottom:0;border-left:1.5px dashed #666}
.ma .r{color:#D55E00;font-weight:600}
.chip{display:inline-block;min-width:112px;text-align:center;border-radius:12px;padding:1px 8px;font-size:.8rem;border:1px solid}
.c0{background:#FBE3D6;border-color:#D55E00} .c1{background:#FDF0DC;border-color:#E69F00}
.c2{background:#FFF7C2;border-color:#C9A800} .c3{background:#F0F0F0;border-color:#999}
.sis{display:grid;grid-template-columns:190px 1fr 60px;gap:4px 10px;font-size:.88rem;align-items:center}
.sis .b{height:15px;border-radius:3px;display:inline-block;vertical-align:middle} .sis span.n{margin-left:6px}
.sis .h{color:#555}
.tabs{display:flex;gap:4px;border-bottom:2px solid #0072B2;margin-top:6px;flex-wrap:wrap}
.tabs button{border:1px solid #ccc;border-bottom:0;background:#f2f2f2;padding:8px 16px;border-radius:9px 9px 0 0;font-size:.95rem;cursor:pointer;color:#222}
.tabs button.on{background:#0072B2;color:#fff;border-color:#0072B2;font-weight:600}
.tabs small{display:block;font-size:.72rem;font-weight:400;opacity:.85}
.pg{display:none}.pg.on{display:block}
.dos{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;margin:14px 0} .dos .panel{margin:0}
.gr{height:300px}.gr2{height:260px}.gr3{height:330px} .tw{overflow-x:auto} .lista{max-height:460px;overflow-y:auto}
.sem{border-collapse:collapse} .sem td,.sem th{text-align:center;padding:5px 4px;font-size:.82rem;border:1px solid #fff}
.sem td.ok{background:#CDEBDF} .sem td.no{background:#F7CDB7;color:#8a3200;font-weight:600}
.ma2{font-size:.8rem;width:100%;border-collapse:collapse} .ma2 td,.ma2 th{padding:4px 6px;border-bottom:1px solid #eee;text-align:left}
.ma2 th{position:sticky;top:0;background:#fff;color:#555;font-weight:500}
.ue{display:grid;grid-template-columns:170px 1fr 70px;gap:4px 10px;font-size:.88rem;align-items:center}
.ue .b{height:14px;border-radius:3px;display:inline-block;vertical-align:middle;max-width:80%} .ue span.n{margin-left:6px} .ue .h{color:#555}
.ue .r{color:#D55E00;font-weight:600}
.co{border-left:4px solid #0072B2;padding:6px 12px;margin:10px 0;background:#F7FAFD;border-radius:0 8px 8px 0}
.co-h{font-size:.92rem;margin-bottom:4px} .co-e{font-size:.85rem;margin:6px 0} .co-e .chip{min-width:0;font-size:.72rem}
.co-t{color:#444;margin:3px 0 0 4px;line-height:1.35}
#ev-q{width:100%;max-width:420px;padding:6px 10px;border:1px solid #ccc;border-radius:8px;margin-bottom:8px}
@media(max-width:700px){.dos{grid-template-columns:1fr} .cards{grid-template-columns:repeat(2,1fr)} .ma td.bar{display:none} .ma th:nth-child(2){display:none}}
"""

PLANTILLA = Path(__file__).with_name("tablero.html")  # marcado + JavaScript del tablero


def html(datos: dict, url_actualizar: str, informe: str = "", big_idea: str = "", anio: int | str = "") -> str:
    """Tablero completo: la pestaña «Análisis» (informe del proyecto) abre primero; luego Gerencia, Jefes de Turno y Supervisores."""
    t = PLANTILLA.read_text(encoding="utf-8")
    for clave, valor in (("__URL__", url_actualizar), ("__BIGIDEA__", big_idea), ("__INFORME__", informe), ("__ANIO__", str(anio))):
        t = t.replace(clave, valor)
    return t.replace("__DATOS__", a_json(datos))
