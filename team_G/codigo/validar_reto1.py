"""
validar_reto1.py — Reto 1: reproduce las Tablas IV, V, VIII y X de Garcés et al. (2009)
=======================================================================================
Uso:
    python validar_reto1.py                 # Garver (Tablas IV y V) + IEEE 24 sin contingencias (Tabla VIII)
    python validar_reto1.py --multicont     # además IEEE 24 multicontingencia (Tabla X, 22 escenarios)
    python validar_reto1.py --multicont --modo-multicont kkt   # Tabla X con el MILP KKT completo (horas)
    python validar_reto1.py --solver highs  # forzar solver (auto | gurobi | highs)
    python validar_reto1.py --sensibilidad  # sensibilidad del MILP a los big-M Γ y M

Escribe en ../resultados/:
    reto1_comparacion.csv        nuestro resultado vs. el paper, fila por fila (con solver, estado y brecha)
    reto1_costo_min_optimos.csv  todos los planes óptimos de mínimo costo (enumeración con cortes)
    reto1_lmp_garver.csv         precios nodales (−λ) del modelo bilevel en Garver
    sensibilidad_gamma_M.csv     (--sensibilidad)
    fig_reto1_garver.png         planes de Garver sobre la red
"""
import argparse
import copy
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import tnep_bilevel as T
from datos_bilevel import Escenario, cargar, sacar_circuito
from tnep_bilevel import optimos_costo_min, resolver_bilevel, texto_plan, x_de_plan

RAIZ = Path(__file__).resolve().parent.parent
DATOS, RES = RAIZ / "datos", RAIZ / "resultados"

# Valores publicados (plan, inversión M€, bienestar promedio M€)
PAPER = {
    ("Garver", "Bilevel"): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
    ("Garver", "Costo-min E1"): ("2-3, 2-6 (2), 3-5", 19.31, -2613.02),
    ("Garver", "Costo-min E2"): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
    ("Garver", "Costo-min E3"): ("2-6, 3-5, 4-6 (2)", 21.24, -423.57),
    ("Garver", "Contingencia 1-2"): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
    ("Garver", "Contingencia 1-4"): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
    ("Garver", "Contingencia 1-5"): ("1-5, 2-3, 3-5, 4-6 (3)", 28.96, 292.72),
    ("Garver", "Contingencia 2-3"): ("2-3, 3-5, 4-6 (3)", 25.10, 292.53),
    ("Garver", "Contingencia 2-4"): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
    ("Garver", "Contingencia 3-5"): ("2-3, 3-5 (2), 4-6 (3)", 28.96, 292.70),
    ("IEEE 24", "Bilevel"): ("6-10, 10-11, 11-13, 14-23", 22.99, 742.59),
    ("IEEE 24", "Costo-min E1"): ("6-7, 7-8, 13-14", 9.02, -2430.44),
    ("IEEE 24", "Costo-min E2"): ("2-8, 6-7 (2), 7-8, 11-13", 17.48, 687.17),
    ("IEEE 24", "Costo-min E3"): ("6-10, 7-8 (2), 13-14", 9.13, -1399.75),
    ("IEEE 24 multicont.", "Bilevel"): ("3-9, 6-10, 7-8 (2), 10-11, 11-13, 13-14", 28.64, 717.97),
}

# Bienestar del escenario w con el plan de mínimo costo de ese escenario (columna "Social welfare"
# de las Tablas IV y VIII; el paper no dice con qué despacho se calculó)
PAPER_SW_ESC = {("Garver", 1): 275.60, ("Garver", 2): 291.50, ("Garver", 3): 286.62,
                ("IEEE 24", 1): 587.83, ("IEEE 24", 2): 606.54, ("IEEE 24", 3): 621.62}

filas = []
optimos = []


def anotar(sistema, caso, r, sw_prom=None, tiempo=None, nota="", **extra):
    plan_p, inv_p, sw_p = PAPER[(sistema, caso)]
    sw = r["sw_prom_M"] if sw_prom is None else sw_prom
    fila = dict(sistema=sistema, caso=caso, plan=texto_plan(r["plan"]), plan_paper=plan_p,
                plan_igual=texto_plan(r["plan"]) == plan_p,
                inversion_M=round(r["inversion_M"], 2), inversion_paper=inv_p,
                sw_prom_M=round(sw, 2), sw_prom_paper=sw_p, dif_sw_pct=round(100 * (sw - sw_p) / abs(sw_p), 3),
                solver=r["solver"], modo=r["modo"], estado=r["estado"], gap=r["gap"],
                tiempo_s=round(tiempo if tiempo is not None else r["tiempo_s"], 2), nota=nota)
    fila.update(extra)
    filas.append(fila)
    print(f"{sistema:18s} {caso:17s} {fila['plan']:42s} inv={fila['inversion_M']:6.2f} ({inv_p:6.2f})  "
          f"SW={fila['sw_prom_M']:9.2f} ({sw_p:9.2f})  {'OK' if fila['plan_igual'] else 'plan distinto'}", flush=True)
    return fila


def bloque_bilevel(sistema, s, verificar_unico=True):
    r = resolver_bilevel(s, modo="kkt", desempate=True)
    extra = dict(obj_kkt=round(r["objetivo"], 4))
    if verificar_unico:   # el equivalente de un nivel debe dar el mismo óptimo (Sección II-B)
        u = resolver_bilevel(s, modo="unico")
        assert abs(u["objetivo"] - r["objetivo"]) < 1e-4 * max(1, abs(r["objetivo"])), "KKT y un nivel difieren"
        extra["obj_unico"] = round(u["objetivo"], 4)
    anotar(sistema, "Bilevel", r, **extra)
    return r


def bloque_costo_min(sistema, s):
    """Mínimo costo por escenario. Se enumeran TODOS los planes óptimos (cortes de exclusión), así que
    el resultado no depende de cuál devuelva el solver: la fila coincide si el plan del paper está entre ellos."""
    for w in s.esc:
        caso = f"Costo-min E{w}"
        plan_p = PAPER[(sistema, caso)][0]
        ops = optimos_costo_min(s, w)
        sws = []
        for o in ops:
            ev = resolver_bilevel(s, modo="unico", x_fijo=o["x"])
            sws.append(ev["sw_prom_M"])
            optimos.append(dict(sistema=sistema, escenario=w, plan=texto_plan(o["plan"]),
                                costo_M_anio=round(o["objetivo"], 4), inversion_M=round(o["inversion_M"], 2),
                                sw_prom_M=round(ev["sw_prom_M"], 2), sw_escenario_M=round(ev["sw_M"][w], 2),
                                es_plan_paper=texto_plan(o["plan"]) == plan_p))
        textos = [texto_plan(o["plan"]) for o in ops]
        i = textos.index(plan_p) if plan_p in textos else 0
        r = ops[i]
        ev = resolver_bilevel(s, modo="unico", x_fijo=r["x"])
        nota = "" if len(ops) == 1 else \
            (f"{len(ops)} planes óptimos de igual costo ({r['objetivo']:.4f} M€/año); bienestar promedio entre "
             f"{min(sws):.2f} y {max(sws):.2f} M€")
        anotar(sistema, caso, r, sw_prom=ev["sw_prom_M"], tiempo=sum(o["tiempo_s"] for o in ops), nota=nota,
               n_optimos=len(ops), sw_esc_M=round(ev["sw_M"][w], 2), sw_esc_paper=PAPER_SW_ESC[(sistema, w)])
        if nota:
            print("    -> " + nota)


def garver():
    s = cargar(DATOS / "garver6_bilevel.xlsx")
    r = bloque_bilevel("Garver", s)
    lmp = pd.DataFrame([dict(escenario=w, barra=n, lmp=round(v, 2)) for (w, n), v in r["lmp"].items()])
    lmp.pivot(index="barra", columns="escenario", values="lmp").to_csv(RES / "reto1_lmp_garver.csv")
    bloque_costo_min("Garver", s)
    planes_figura = {"Binivel": r["plan"]}
    planes_figura.update({f"Mínimo costo E{w}": texto_a_plan(PAPER[("Garver", f"Costo-min E{w}")][0]) for w in (1, 2, 3)})
    # Tabla V: un cuarto escenario (peso 0.10) con la salida de una línea existente; E1 baja a 0.40
    for cont in ["1-2", "1-4", "1-5", "2-3", "2-4", "3-5"]:
        esc = {1: Escenario(1, 0.40, {}), 2: s.esc[2], 3: s.esc[3],
               4: Escenario(4, 0.10, {}, {sacar_circuito(s.circ, cont)})}
        anotar("Garver", f"Contingencia {cont}", resolver_bilevel(s.con_escenarios(esc), modo="kkt", desempate=True))
    figura_garver(s, planes_figura)


def texto_a_plan(texto):
    return {p.strip().split(" ")[0]: (int(p.split("(")[1].rstrip(")")) if "(" in p else 1) for p in texto.split(",")}


def ieee24(multicont=False, modo_multicont="unico"):
    s = cargar(DATOS / "ieee24_bilevel.xlsx")
    bloque_bilevel("IEEE 24", s)
    bloque_costo_min("IEEE 24", s)
    if multicont:
        s = cargar(DATOS / "ieee24_multicont.xlsx")
        # 22 escenarios. El MILP KKT completo no termina en tiempo razonable con HiGHS, así que se resuelve
        # el equivalente de un nivel y se certifica el plan: el conjunto factible del MILP (primal + dual +
        # dualidad fuerte) está contenido en el del modelo de un nivel y el objetivo es el mismo, así que el
        # óptimo de un nivel es cota superior del MILP. Si el MILP con x fijo en ese plan es factible y
        # alcanza el mismo valor, el plan es óptimo del MILP del paper.
        r = resolver_bilevel(s, modo=modo_multicont, gap=1e-6)
        extra = {f"obj_{r['modo']}": round(r["objetivo"], 4)}
        nota = ""
        if modo_multicont == "unico":
            k = resolver_bilevel(s, modo="kkt", x_fijo=r["x"])
            assert abs(k["objetivo"] - r["objetivo"]) < 1e-5 * abs(r["objetivo"]), "el plan no certifica en el MILP"
            extra["obj_kkt"] = round(k["objetivo"], 4)
            nota = (f"resuelto con el modelo de un nivel; certificado en el MILP KKT con x fijo "
                    f"({k['objetivo']:.4f} = {r['objetivo']:.4f} M€, {k['tiempo_s']:.1f} s)")
            print("    -> " + nota)
        anotar("IEEE 24 multicont.", "Bilevel", r, nota=nota, **extra)


def sensibilidad():
    """Sensibilidad del MILP KKT a los big-M: Γ (duales) y M (ángulos)."""
    out = []
    s = cargar(DATOS / "garver6_bilevel.xlsx")
    for G in (1, 5, 10, 100, 1e3, 1e4, 1e5, 1e6):
        r = resolver_bilevel(s, modo="kkt", Gamma=G)
        out.append(dict(sistema="Garver", parametro="Gamma", valor=G, Gamma=G, M=s.M, plan=texto_plan(r["plan"]),
                        objetivo=round(r["objetivo"], 4), estado=r["estado"], tiempo_s=round(r["tiempo_s"], 2)))
        print(out[-1], flush=True)
    for Mv in (6.3, 10, 100, 1000):
        s2 = copy.copy(s)
        s2.M = Mv
        r = resolver_bilevel(s2, modo="kkt")
        out.append(dict(sistema="Garver", parametro="M", valor=Mv, Gamma=s.Gamma, M=Mv, plan=texto_plan(r["plan"]),
                        objetivo=round(r["objetivo"], 4), estado=r["estado"], tiempo_s=round(r["tiempo_s"], 2)))
        print(out[-1], flush=True)
    s = cargar(DATOS / "heydari_garver_caso2.xlsx")
    for G in (1e3, 2e3, 1e4, 1e5):
        r = resolver_bilevel(s, modo="kkt", Gamma=G, gap=1e-4)
        out.append(dict(sistema="Heydari caso 2", parametro="Gamma", valor=G, Gamma=G, M=s.M,
                        plan=r["texto_ac"], objetivo=round(r["objetivo"], 4), estado=r["estado"],
                        tiempo_s=round(r["tiempo_s"], 2)))
        print(out[-1], flush=True)
    pd.DataFrame(out).to_csv(RES / "sensibilidad_gamma_M.csv", index=False)


# coordenadas para dibujar Garver
POS_GARVER = {1: (0.0, 1.2), 2: (1.3, 1.2), 3: (1.3, 0.0), 4: (0.65, 2.25), 5: (0.0, 0.0), 6: (2.6, 2.0)}


def figura_garver(s, planes):
    fig, axs = plt.subplots(1, len(planes), figsize=(2.6 * len(planes), 2.7))
    exist = {}
    for c in s.circ.values():
        if c.existente:
            exist[c.corredor] = exist.get(c.corredor, 0) + 1
    for ax, (tit, plan) in zip(axs, planes.items()):
        for corr, n in exist.items():
            i, j = (int(v) for v in corr.split("-"))
            (x0, y0), (x1, y1) = POS_GARVER[i], POS_GARVER[j]
            ax.plot([x0, x1], [y0, y1], color="#8d99ae", lw=1.2, zorder=1)
        for corr, n in plan.items():
            i, j = (int(v) for v in corr.split("-"))
            (x0, y0), (x1, y1) = POS_GARVER[i], POS_GARVER[j]
            off = 0.07 if corr in exist else 0
            ax.plot([x0 + off, x1 + off], [y0 - off, y1 - off], color="#b23a48", lw=1.0 + 0.9 * n, zorder=2)
            ax.text((x0 + x1) / 2 + off + 0.06, (y0 + y1) / 2 - off + 0.06, f"{n}", color="#b23a48", fontsize=8,
                    fontweight="bold")
        for b, (x, y) in POS_GARVER.items():
            ax.scatter([x], [y], s=170, color="white", edgecolor="#2a6f97", lw=1.5, zorder=3)
            ax.text(x, y, str(b), ha="center", va="center", fontsize=8, zorder=4)
        ax.set_title(tit, fontsize=9)
        ax.set_xlim(-0.3, 2.9); ax.set_ylim(-0.3, 2.55); ax.set_aspect("equal"); ax.axis("off")
    fig.text(0.5, 0.02, "Gris: circuitos existentes. Rojo: circuitos nuevos (número de circuitos en el corredor).",
             ha="center", fontsize=8)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(RES / "fig_reto1_garver.png", dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--multicont", action="store_true")
    ap.add_argument("--modo-multicont", default="unico", choices=["unico", "kkt"])
    ap.add_argument("--solver", default="auto", choices=["auto", "gurobi", "highs"])
    ap.add_argument("--sensibilidad", action="store_true", help="solo la sensibilidad a Γ y M")
    a = ap.parse_args()
    T.SOLVER = a.solver
    RES.mkdir(exist_ok=True)
    if a.sensibilidad:
        sensibilidad()
        return
    garver()
    ieee24(a.multicont, a.modo_multicont)
    df = pd.DataFrame(filas)
    df.to_csv(RES / "reto1_comparacion.csv", index=False)
    pd.DataFrame(optimos).to_csv(RES / "reto1_costo_min_optimos.csv", index=False)
    print(f"\nPlanes iguales al paper: {df.plan_igual.sum()}/{len(df)}   "
          f"máx. |dif. bienestar| = {df.dif_sw_pct.abs().max():.3f} %")


if __name__ == "__main__":
    main()
