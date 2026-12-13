"""
reto2.py — Reto 2: incertidumbre en el TNEP binivel (Garver, datos de Heydari y Barforoushi, 2024)
==================================================================================================
Uso:
    python reto2.py heydari [--kkt]   # valida la Tabla 4 de Heydari (casos 1-4) + sensibilidad del LMP del caso 2
    python reto2.py curva             # segmentación de la curva de duración de carga (caso 1)
    python reto2.py pem               # viento: PEM de Hong (1998) vs. niveles y cuantiles (casos 2 y 3)
    python reto2.py todo [--kkt]

Datos: ../datos/heydari_garver_caso{1..4}.xlsx (hojas bloques y viento) y
       ../datos/curvas_duracion_heydari_fig2.csv (curvas de duración de carga y de viento de la
       Fig. 2 de Heydari, digitalizadas hora a hora).
Todos los planes se evalúan además "hora a hora": el bienestar de cada hora del año se obtiene por
interpolación en una malla fina de niveles de carga (o de viento), resuelta con el plan fijo.
Resultados en ../resultados/reto2_*.csv y fig_reto2_*.png
"""
import argparse
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import tnep_bilevel as T
from datos_bilevel import cargar, condiciones
from tnep_bilevel import resolver_bilevel, texto_plan, x_de_plan

RAIZ = Path(__file__).resolve().parent.parent
DATOS, RES = RAIZ / "datos", RAIZ / "resultados"
AZUL, ORO, GRIS, ROJO, VERDE = "#2a6f97", "#c9a227", "#8d99ae", "#b23a48", "#52796f"


# ---------------------------------------------------------------------------
# datos
# ---------------------------------------------------------------------------
def caso(n):
    return cargar(DATOS / f"heydari_garver_caso{n}.xlsx")


def bloques_heydari():
    """[(horas, nivel)] de la hoja 'bloques' (iguales en los cuatro casos)."""
    b = pd.read_excel(DATOS / "heydari_garver_caso1.xlsx", sheet_name="bloques").sort_values("t")
    return [(float(r.horas), float(r.nivel)) for r in b.itertuples()]


def niveles_viento_heydari():
    """{t: [(1/6, intensidad)]} de la hoja 'viento' (seis escenarios equiprobables por bloque)."""
    v = pd.read_excel(DATOS / "heydari_garver_caso2.xlsx", sheet_name="viento")
    n = v.escenario.nunique()
    return {int(t): [(1 / n, float(i)) for i in g.sort_values("escenario").intensidad] for t, g in v.groupby("t")}


def curva_horaria():
    return pd.read_csv(DATOS / "curvas_duracion_heydari_fig2.csv")


def energia(s, r):
    """GWh/año: fósil, eólica y consumo."""
    fos = sum(s.esc[w].peso * v for (w, i, b), v in r["gen"].items() if (i, b) not in s.eolicas) / 1e3
    eol = sum(s.esc[w].peso * v for (w, i, b), v in r["gen"].items() if (i, b) in s.eolicas) / 1e3
    con = sum(s.esc[w].peso * v for (w, j, h), v in r["dem"].items()) / 1e3
    return fos, eol, con


# ---------------------------------------------------------------------------
# evaluación "hora a hora" de un plan fijo
# ---------------------------------------------------------------------------
_cache = {}


def exacto_carga(s, x, malla=np.linspace(0.2, 1.0, 401)):
    """Caso 1 (sin viento). SW(L) se calcula con el plan fijo en una malla de niveles de carga y se interpola
    en las 8760 horas de la curva. Devuelve (ESW, objetivo, deslastre GWh) en M$/año."""
    clave = ("carga", s.nombre, tuple(sorted(x.items())))
    if clave not in _cache:
        esc = condiciones(s, [(1, g) for g in malla])
        r = resolver_bilevel(s.con_escenarios(esc), modo="unico", x_fijo=x)
        f = np.array([r["sw_M"][w] for w in sorted(esc)])
        d = np.array([r["deslastre_MW"][w] for w in sorted(esc)])
        carga = curva_horaria().carga_pu.values
        esw = float(np.interp(carga, malla, f).sum())
        _cache[clave] = (esw, esw - s.anualidad * r["inversion_M"], float(np.interp(carga, malla, d).sum() / 1e3))
    return _cache[clave]


def sw_viento(s, x, n=141):
    """{t: (malla, SW_t(W) por hora)} con el plan fijo, para la intensidad de viento W en [0, máx]."""
    clave = ("viento", s.nombre, tuple(sorted(x.items())))
    if clave not in _cache:
        malla = np.linspace(0, curva_horaria().viento_pu.max(), n)
        esc = condiciones(s, bloques_heydari(), {t: [(1 / n, g) for g in malla] for t in range(1, 6)})
        r = resolver_bilevel(s.con_escenarios(esc), modo="unico", x_fijo=x)
        f = {t: np.array([r["sw_M"][w] for w, e in esc.items() if e.t == t]) for t in range(1, 6)}
        _cache[clave] = (malla, f, r["inversion_M"])
    return _cache[clave]


def exacto_viento(s, x):
    """Casos 2-4. En cada bloque de carga, SW_t(W) se interpola en las horas de la curva de viento de ese
    bloque. Devuelve (ESW, objetivo) en M$/año."""
    malla, f, inv = sw_viento(s, x)
    curva, bl = curva_horaria(), bloques_heydari()
    esw = sum(bl[t - 1][0] * np.interp(curva.viento_pu[curva.bloque_heydari == t].values, malla, f[t]).mean()
              for t in range(1, 6))
    return float(esw), float(esw - s.anualidad * inv)


# ---------------------------------------------------------------------------
# 1) Validación de Heydari y Barforoushi (2024), Tabla 4
# ---------------------------------------------------------------------------
PAPER_T4 = {  # caso: (obj, AC, DC, ESW, inv, fósil, eólica, consumo, LMP medio, LMP desv, CVaR)
    1: (442.81, "2-6 (4), 3-5 (3)", "—", 462.64, 180, 9627.92, 0, 9627.92, 78.1, 6.104, None),
    2: (489.94, "2-6 (4), 3-5 (2), 4-6 (2), 5-6 (2)", "—", 527.62, 342, 7120.48, 2213.81, 9400.21, 236.186, 376.042, None),
    3: (492.98, "2-6 (4), 3-5 (3), 3-6, 4-6 (2)", "2-6", 530.73, 342.6, 7138.66, 2213.81, 9415.87, 193.301, 338.956, None),
    4: (1652.41, "2-6 (4), 3-5 (3), 4-6 (3)", "2-6", 526.25, 324.6, 7119.39, 2210.24, 9396.5, 243.29, 393.51, 232.38),
}


def _fila_heydari(nombre, n, s, r, u=None):
    fos, eol, con = energia(s, r)
    p = PAPER_T4[n]
    fila = dict(caso=nombre, objetivo=round(r["objetivo"], 2), obj_paper=p[0], plan_ac=r["texto_ac"], ac_paper=p[1],
                plan_dc=r["texto_dc"], dc_paper=p[2], plan_igual=(r["texto_ac"] == p[1] and r["texto_dc"] == p[2]),
                esw=round(r["sw_prom_M"], 2), esw_paper=p[3], inversion=round(r["inversion_M"], 1),
                inv_paper=p[4], fosil_GWh=round(fos, 2), fosil_paper=p[5], eolica_GWh=round(eol, 2),
                eolica_paper=p[6], consumo_GWh=round(con, 2), consumo_paper=p[7],
                cvar=round(r["cvar_M"], 2) if "cvar_M" in r else None, cvar_paper=p[10],
                obj_kkt=round(r["objetivo"], 4) if r["modo"] == "kkt" else None,
                obj_unico=round(u["objetivo"], 4) if u else (round(r["objetivo"], 4) if r["modo"] == "unico" else None),
                solver=r["solver"], modo=r["modo"], estado=r["estado"], gap=r["gap"], tiempo_s=round(r["tiempo_s"], 1))
    if "lmp" in r:
        v = np.array(list(r["lmp"].values()))
        fila.update(lmp_media=round(v.mean(), 2), lmp_media_paper=p[8], lmp_desv=round(v.std(), 2),
                    lmp_desv_paper=p[9])
    print(f"caso {nombre}: AC {r['texto_ac']:38s} DC {r['texto_dc']:5s} inv={fila['inversion']:6.1f} ({p[4]})  "
          f"obj={fila['objetivo']:8.2f} ({p[0]})  {'OK' if fila['plan_igual'] else 'plan distinto'}"
          + (f"  LMP {fila['lmp_media']:.2f}/{fila['lmp_desv']:.2f}" if "lmp_media" in fila else ""), flush=True)
    return fila


def heydari(kkt=False):
    """Tabla 4. Con --kkt se resuelve el MILP del paper (da los LMP) y además el modelo de un nivel, para
    mostrar que los dos dan el mismo objetivo (también con el CVaR del caso 4)."""
    filas = []
    for n in (1, 2, 3, 4):
        s = caso(n)
        u = resolver_bilevel(s, modo="unico", gap=1e-6, desempate=True)
        r = resolver_bilevel(s, modo="kkt", gap=1e-6) if kkt else u
        filas.append(_fila_heydari(str(n), n, s, r, u))
    if kkt:
        # Sensibilidad a la digitalización (caso 2): segundo nivel de viento del bloque 1 en 0,351 en vez de 0,356
        # (dentro del error de ±0,005 de la digitalización). Se reoptimiza el plan completo.
        s = caso(2)
        vi = niveles_viento_heydari()
        vi[1][1] = (vi[1][1][0], 0.351)
        s2 = s.con_escenarios(condiciones(s, bloques_heydari(), vi))
        r = resolver_bilevel(s2, modo="kkt", gap=1e-6)
        filas.append(_fila_heydari("2 (W=0,351 en t=1, ω=2)", 2, s2, r))
    df = pd.DataFrame(filas)
    df.to_csv(RES / "reto2_heydari_tabla4.csv", index=False)
    return df


# ---------------------------------------------------------------------------
# 2) Segmentación de la curva de duración de carga
# ---------------------------------------------------------------------------
def _jenks(g, n):
    """Programación dinámica de Fisher (1958): n grupos contiguos de g que minimizan la suma de errores
    cuadráticos. Devuelve los cortes (índices) en g."""
    m = len(g)
    c1, c2 = np.concatenate([[0], np.cumsum(g)]), np.concatenate([[0], np.cumsum(g ** 2)])
    D = np.full((n + 1, m + 1), np.inf)
    P = np.zeros((n + 1, m + 1), dtype=int)
    D[0, 0] = 0
    for k in range(1, n + 1):
        for b in range(k, m + 1):
            a = np.arange(k - 1, b)
            v = D[k - 1, a] + (c2[b] - c2[a] - (c1[b] - c1[a]) ** 2 / (b - a))
            i = int(np.argmin(v))
            D[k, b], P[k, b] = v[i], a[i]
    cortes, b = [m], m
    for k in range(n, 0, -1):
        b = P[k, b]
        cortes.append(b)
    return np.array(cortes[::-1])


def segmentar(carga, n, metodo="optimo", paso=5, h_pico=88):
    """Divide la curva de duración (ordenada de mayor a menor) en n bloques contiguos.
    metodo = "optimo": minimiza la suma de errores cuadráticos (Fisher/Jenks). Para que sea rápida, la curva
                       se agrega antes en grupos de `paso` horas, así que los cortes caen en múltiplos de paso.
             "igual":  bloques de igual duración.
             "pico":   un primer bloque corto con las h_pico horas de mayor carga (1 % del año) y los n−1
                       bloques restantes óptimos; conserva el pico, que es lo que decide la red.
    Devuelve [(horas, nivel medio)] (el nivel medio conserva la energía de cada bloque)."""
    L = np.sort(np.asarray(carga))[::-1]
    if metodo == "igual":
        cortes = np.linspace(0, len(L), n + 1).round().astype(int)
    elif metodo == "pico":
        resto = segmentar(L[h_pico:], n - 1, "optimo", paso) if n > 1 else []
        return [(h_pico, float(L[:h_pico].mean()))] + resto if n > 1 else [(len(L), float(L.mean()))]
    else:
        g = L[: len(L) // paso * paso].reshape(-1, paso).mean(axis=1)
        cortes = _jenks(g, n) * paso
        cortes[-1] = len(L)
    return [(int(cortes[i + 1] - cortes[i]), float(L[cortes[i]:cortes[i + 1]].mean())) for i in range(n)]


NOMBRE_SEG = {"optimo": "Óptima (Fisher)", "igual": "Igual duración", "pico": "Óptima con pico"}


def estudio_curva(ns=(1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 24, 48)):
    s = caso(1)       # caso 1: solo térmicas (aísla el efecto de la demanda)
    carga = curva_horaria().carga_pu.values
    filas = []
    casos = [("Heydari (Fig. 2)", 5, None), ("Igual duración", 96, "igual")] + \
            [(NOMBRE_SEG[m], n, m) for m in ("optimo", "igual", "pico") for n in ns if not (m == "pico" and n < 2)]
    for nombre, n, metodo in casos:
        bloques = bloques_heydari() if metodo is None else segmentar(carga, n, metodo)
        r = resolver_bilevel(s.con_escenarios(condiciones(s, bloques)), modo="unico", gap=1e-6, desempate=True)
        esw, obj, desl = exacto_carga(s, r["x"])
        energia_bloques = sum(h * l for h, l in bloques) * s.coef_demanda * 760 / 1e3
        filas.append(dict(metodo=nombre, bloques=n, plan=r["texto_ac"], inversion=r["inversion_M"],
                          nivel_bloque1=round(bloques[0][1], 3),
                          esw_modelo=round(r["sw_prom_M"], 2), obj_modelo=round(r["objetivo"], 2),
                          esw_exacto=round(esw, 2), obj_exacto=round(obj, 2), deslastre_GWh=round(desl, 1),
                          energia_demandada_GWh=round(energia_bloques, 1), tiempo_s=round(r["tiempo_s"], 2),
                          estado=r["estado"]))
        print(f"{nombre:17s} N={n:2d}  {r['texto_ac']:30s} inv={r['inversion_M']:6.1f}  "
              f"obj modelo={r['objetivo']:8.2f}  obj hora a hora={obj:8.2f}  t={r['tiempo_s']:.1f}s", flush=True)
    df = pd.DataFrame(filas)
    df["arrepentimiento"] = (df.obj_exacto.max() - df.obj_exacto).round(2)
    df.to_csv(RES / "reto2_curva_duracion.csv", index=False)
    figura_curva(df, ns)
    return df


def figura_curva(df, ns=(1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 24, 48)):
    """Curva y segmentaciones; arrepentimiento con el número de bloques."""
    carga = curva_horaria().carga_pu.values
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.5))
    L = np.sort(carga)[::-1]
    ax[0].plot(np.arange(len(L)), L, color=GRIS, lw=2, label="Curva digitalizada")
    for bl, c, ls, lab in [(segmentar(carga, 5), AZUL, "-", "Óptima, 5 bloques"),
                           (segmentar(carga, 5, "pico"), ROJO, "--", "Óptima con pico, 5 bloques"),
                           (bloques_heydari(), ORO, "-", "Heydari (5 bloques)")]:
        h0 = 0
        for k, (h, l) in enumerate(bl):
            ax[0].plot([h0, h0 + h], [l, l], color=c, lw=1.8, ls=ls, label=lab if k == 0 else None)
            h0 += h
    ax[0].set_xlabel("Horas"); ax[0].set_ylabel("Carga (pu del pico)"); ax[0].legend(fontsize=7, frameon=False)
    ax[0].set_title("Curva de duración de carga", fontsize=10)
    for metodo, c in [("Óptima (Fisher)", AZUL), ("Igual duración", ORO), ("Óptima con pico", ROJO)]:
        d = df[(df.metodo == metodo) & (df.bloques <= 48)]
        ax[1].plot(d.bloques, d.arrepentimiento, "o-", color=c, label=metodo, ms=4)
    ax[1].set_xscale("log", base=2); ax[1].set_yscale("symlog", linthresh=1); ax[1].set_ylim(-0.05, 600)
    ax[1].set_xticks(list(ns), [str(n) for n in ns])
    ax[1].set_xlabel("Número de bloques"); ax[1].set_ylabel("Arrepentimiento (M$/año)")
    ax[1].legend(fontsize=7, frameon=False); ax[1].set_title("Pérdida frente al mejor plan, evaluada hora a hora",
                                                              fontsize=10)
    fig.tight_layout(); fig.savefig(RES / "fig_reto2_curva.png", dpi=200); plt.close(fig)


# ---------------------------------------------------------------------------
# 3) Viento: Point Estimate Method de Hong (1998)
# ---------------------------------------------------------------------------
def momentos(x):
    x = np.asarray(x, float)
    mu, sd = x.mean(), x.std()
    z = (x - mu) / sd
    return mu, sd, float((z ** 3).mean()), float((z ** 4).mean())


def hong(mu, sd, l3, l4, m, esquema="2m+1"):
    """Puntos de concentración y pesos de Hong (1998) para una variable de un total de m
    (fórmulas también en Morales y Pérez-Ruiz, 2007). Devuelve [(peso, valor)] de la variable y el peso
    que queda en la media (w_k,3)."""
    if esquema == "2m+1":
        r = math.sqrt(l4 - 0.75 * l3 ** 2)
        xi = [l3 / 2 + r, l3 / 2 - r]
        w = [1 / (xi[0] * (xi[0] - xi[1])), -1 / (xi[1] * (xi[0] - xi[1]))]
        w3 = 1 / m - 1 / (l4 - l3 ** 2)
    else:  # 2m
        r = math.sqrt(m + (l3 / 2) ** 2)
        xi = [l3 / 2 + r, l3 / 2 - r]
        zeta = 2 * r
        w = [-xi[1] / (m * zeta), xi[0] / (m * zeta)]
        w3 = 0.0
    return [(w[i], mu + xi[i] * sd) for i in range(2)], w3


def distribuciones_viento(curva, metodo):
    """{t: [(prob, intensidad)]} para los 5 bloques de Heydari.
    PEM (adaptación): el beneficio anual es separable por bloque (Σ_t N_t SW_t(W_t)), así que la estimación
    de Hong Σ_k Σ_i w_ki F(μ + ξ_ki σ_k e_k) con m = 5 variables equivale, en cada bloque t, a una
    distribución de 3 puntos: w_t1 y w_t2 en los puntos de concentración y 1 − w_t1 − w_t2 en la media.
    "pem2m-bloque" aplica el esquema 2m a cada bloque por separado (m = 1): dos puntos de peso total 1."""
    out, s_max = {}, curva.viento_pu.max()
    for t in range(1, 6):
        x = curva.viento_pu[curva.bloque_heydari == t].values
        if metodo == "heydari":
            out[t] = niveles_viento_heydari()[t]
        elif metodo == "media":
            out[t] = [(1.0, x.mean())]
        elif metodo.startswith("cuantiles"):
            k = int(metodo.split("-")[1])
            xs = np.sort(x)[::-1]
            out[t] = [(len(p) / len(xs), float(p.mean())) for p in np.array_split(xs, k)]
        elif metodo == "pem2m-bloque":
            pts, _ = hong(*momentos(x), 1, "2m")
            out[t] = pts
        elif metodo.startswith("pem"):
            mu, sd, l3, l4 = momentos(x)
            pts, _ = hong(mu, sd, l3, l4, 5, "2m+1" if metodo == "pem2m+1" else "2m")
            pts = [(w, min(max(v, 0.0), s_max)) for w, v in pts]       # se recorta al soporte [0, máx]
            out[t] = pts + [(1 - sum(w for w, _ in pts), mu)]
    return out


METODOS_VIENTO = [("Valor esperado", "media"), ("PEM 2m (m = 5)", "pem2m"), ("PEM 2m+1 (m = 5)", "pem2m+1"),
                  ("PEM 2m por bloque (m = 1)", "pem2m-bloque"), ("3 cuantiles", "cuantiles-3"),
                  ("6 niveles de Heydari", "heydari"), ("6 cuantiles", "cuantiles-6"),
                  ("10 cuantiles", "cuantiles-10"), ("20 cuantiles", "cuantiles-20")]


def puntos_pem():
    curva, tabla = curva_horaria(), []
    for t in range(1, 6):
        x = curva.viento_pu[curva.bloque_heydari == t].values
        mu, sd, l3, l4 = momentos(x)
        for esq, m in (("2m+1", 5), ("2m", 5), ("2m", 1)):
            pts, w3 = hong(mu, sd, l3, l4, m, esq)
            tabla.append(dict(bloque=t, media=mu, desv=sd, asimetria=l3, curtosis=l4, esquema=esq, m=m,
                              x1=pts[0][1], w1=pts[0][0], x2=pts[1][1], w2=pts[1][0],
                              peso_media=1 - pts[0][0] - pts[1][0]))
    pd.DataFrame(tabla).round(4).to_csv(RES / "reto2_pem_puntos.csv", index=False)


def estudio_pem(n):
    s, curva = caso(n), curva_horaria()
    filas = []
    for nombre, met in METODOS_VIENTO:
        esc = condiciones(s, bloques_heydari(), distribuciones_viento(curva, met))
        s2 = s.con_escenarios(esc)
        r = resolver_bilevel(s2, modo="unico", gap=1e-6, desempate=True)
        fos, eol, con = energia(s2, r)
        esw, obj = exacto_viento(s, r["x"])
        filas.append(dict(caso=n, metodo=nombre, condiciones=len(esc), plan_ac=r["texto_ac"], plan_dc=r["texto_dc"],
                          inversion=round(r["inversion_M"], 1), esw_modelo=round(r["sw_prom_M"], 2),
                          obj_modelo=round(r["objetivo"], 2), esw_exacto=round(esw, 2), obj_exacto=round(obj, 2),
                          eolica_GWh=round(eol, 1), tiempo_s=round(r["tiempo_s"], 1), estado=r["estado"]))
        print(f"caso {n} {nombre:26s} cond={len(esc):3d}  AC {r['texto_ac']:36s} DC {r['texto_dc']:4s} "
              f"inv={r['inversion_M']:6.1f} obj={r['objetivo']:7.2f}  obj hora a hora={obj:7.2f}  "
              f"t={r['tiempo_s']:.1f}s", flush=True)
    df = pd.DataFrame(filas)
    df["sesgo"] = (df.obj_modelo - df.obj_exacto).round(2)
    df["arrepentimiento"] = (df.obj_exacto.max() - df.obj_exacto).round(2)
    df.to_csv(RES / f"reto2_pem_caso{n}.csv", index=False)
    return df


def pem_estimador(n=2):
    """Uso original del PEM: estimar la media y la desviación del beneficio anual de un plan FIJO (el de
    referencia del caso 2) con pocas evaluaciones, frente al cálculo hora a hora (bloques independientes)."""
    s, curva, bl = caso(n), curva_horaria(), bloques_heydari()
    x = x_de_plan(s, PAPER_T4[n][1], "" if PAPER_T4[n][2] == "—" else PAPER_T4[n][2])
    malla, f, _ = sw_viento(s, x)
    sw = lambda t, v: bl[t - 1][0] * np.interp(v, malla, f[t])          # M$/año del bloque t si W_t = v
    xs = {t: curva.viento_pu[curva.bloque_heydari == t].values for t in range(1, 6)}
    filas = [dict(metodo="Hora a hora (8760 h)", evaluaciones=8760,
                  media=sum(sw(t, xs[t]).mean() for t in xs), desv=math.sqrt(sum(sw(t, xs[t]).var() for t in xs)))]
    mom = {t: momentos(xs[t]) for t in xs}
    Fmu = sum(sw(t, mom[t][0]) for t in xs)
    s_max = curva.viento_pu.max()
    for esq in ("2m", "2m+1"):
        E1 = E2 = w3t = 0
        for t in xs:
            pts, w3 = hong(*mom[t], 5, esq)
            w3t += w3
            for w, v in pts:
                F = Fmu - sw(t, mom[t][0]) + sw(t, min(max(v, 0), s_max))
                E1 += w * F
                E2 += w * F * F
        E1 += w3t * Fmu
        E2 += w3t * Fmu ** 2
        filas.append(dict(metodo=f"PEM {esq} (m = 5)", evaluaciones=10 + (esq == "2m+1"), media=E1,
                          desv=math.sqrt(max(E2 - E1 ** 2, 0))))
    filas.append(dict(metodo="Valor en la media", evaluaciones=1, media=Fmu, desv=0.0))
    df = pd.DataFrame(filas).round(2)
    df["error_media_pct"] = (100 * (df.media - df.media[0]) / df.media[0]).round(2)
    df.to_csv(RES / "reto2_pem_estimador.csv", index=False)
    print(df.to_string(index=False), flush=True)
    return df


def figura_pem(dfs):
    fig, axs = plt.subplots(1, len(dfs), figsize=(10, 3.6), sharey=True)
    for ax, df in zip(axs, dfs):
        y = np.arange(len(df))
        ax.barh(y - 0.2, df.obj_modelo, 0.4, color=ORO, label="Estimado por el modelo")
        ax.barh(y + 0.2, df.obj_exacto, 0.4, color=AZUL, label="Real (hora a hora)")
        for yi, (inv, a) in enumerate(zip(df.inversion, df.arrepentimiento)):
            ax.text(df.obj_modelo.max() + 3, yi, f"{inv:g} M$" + (f"  (−{a:.2f})" if a > 0.005 else ""),
                    va="center", fontsize=7)
        ax.set_yticks(y, df.metodo, fontsize=8); ax.invert_yaxis()
        ax.set_xlim(min(df.obj_modelo.min(), df.obj_exacto.min()) - 10, df.obj_modelo.max() + 42)
        ax.set_title(f"Caso {df.caso[0]}" + (" (HVAC)" if df.caso[0] == 2 else " (HVAC y HVDC)"), fontsize=10)
        ax.set_xlabel("Bienestar esperado − inversión anualizada (M$/año)", fontsize=8)
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=8, frameon=False, loc="lower center", ncol=2)
    fig.tight_layout(rect=(0, 0.07, 1, 1)); fig.savefig(RES / "fig_reto2_pem.png", dpi=200); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("que", choices=["heydari", "curva", "pem", "todo"])
    ap.add_argument("--kkt", action="store_true", help="validar Heydari con el MILP KKT completo (da LMP)")
    ap.add_argument("--solver", default="auto", choices=["auto", "gurobi", "highs"])
    a = ap.parse_args()
    T.SOLVER = a.solver
    RES.mkdir(exist_ok=True)
    if a.que in ("heydari", "todo"):
        heydari(a.kkt)
    if a.que in ("curva", "todo"):
        estudio_curva()
    if a.que in ("pem", "todo"):
        puntos_pem()
        figura_pem([estudio_pem(2), estudio_pem(3)])
        pem_estimador(2)


if __name__ == "__main__":
    main()
