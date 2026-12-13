"""Reto 1 - Validacion de Garces et al. (2009) en el sistema de Garver.

Reproduce:
  * Tabla IV: enfoque binivel vs. minimo costo por escenario.
  * Tabla V : binivel con contingencias simples (4 escenarios).
  * Modelo clasico centralizado (tesis de Garces Negrete, sec. 6.1).
  * Verificacion: equivalencia binivel / un nivel y precios nodales.

Uso:  python validar_garver.py [--solver gurobi|appsi_highs]
Salidas en resultados/garver_*.csv
"""
import argparse
import csv
import os
import time

import pyomo.environ as pyo

from tnep import model as tm
from tnep.data_garver import get_data, SCENARIOS

OUT = "resultados"

# Valores publicados (Tablas IV y V del articulo)
PAPER_IV = {
    "Binivel": ("2-3, 3-5, 4-6 (3)", 25.10, None, 292.71),
    "Costo min. esc. 1": ("2-3, 2-6 (2), 3-5", 19.31, 275.60, -2613.02),
    "Costo min. esc. 2": ("2-3, 3-5, 4-6 (3)", 25.10, 291.50, 292.71),
    "Costo min. esc. 3": ("2-6, 3-5, 4-6 (2)", 21.24, 286.62, -423.57),
}
PAPER_V = {
    (1, 2): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
    (1, 4): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
    (1, 5): ("1-5, 2-3, 3-5, 4-6 (3)", 28.96, 292.72),
    (2, 3): ("2-3, 3-5, 4-6 (3)", 25.10, 292.53),
    (2, 4): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
    (3, 5): ("2-3, 3-5 (2), 4-6 (3)", 28.96, 292.70),
}


def run(S, mode, solver, **kw):
    t = time.time()
    m = tm.build_model(S, mode, **kw)
    tm.solve(m, solver=solver)
    plan, cost = tm.plan_of(S, m)
    return m, plan, cost, time.time() - t


def write_csv(name, header, rows):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main(solver):
    D = get_data()
    S = tm.build_system(D)

    # ------------------------------------------------------------------ Tabla IV
    print("\n=== Tabla IV: binivel vs. minimo costo ===")
    rows = []
    m, plan, cost, t = run(S, "bilevel", solver)
    avg, out = tm.evaluate_plan(S, plan)
    p = PAPER_IV["Binivel"]
    rows.append(["Binivel", tm.plan_str(plan), round(cost / 1e6, 2), "",
                 round(avg / 1e6, 2), round(t, 2), p[0], p[1], "", p[3]])
    bil_model, bil_plan = m, plan

    for w, sc in enumerate(SCENARIOS, start=1):
        Sw = tm.build_system(D, [(1.0, sc[1], [])])
        _, plan, cost, t = run(Sw, "costmin", solver)
        sw, _ = tm.evaluate_plan(Sw, plan)
        avg, _ = tm.evaluate_plan(S, plan)
        p = PAPER_IV[f"Costo min. esc. {w}"]
        rows.append([f"Costo min. esc. {w}", tm.plan_str(plan), round(cost / 1e6, 2),
                     round(sw / 1e6, 2), round(avg / 1e6, 2), round(t, 2),
                     p[0], p[1], p[2], p[3]])

    # planes publicados de minimo costo evaluados con nuestro modelo
    for label, pl in [("Plan art. esc. 1", {(2, 3): 1, (3, 5): 1, (2, 6): 2}),
                      ("Plan art. esc. 2", {(2, 3): 1, (3, 5): 1, (4, 6): 3})]:
        avg, _ = tm.evaluate_plan(S, pl)
        cost = sum(S.lines[k]["cost"] for k, v in tm.plan_to_x(S, pl).items() if v)
        rows.append([label + " (evaluado)", tm.plan_str(pl), round(cost / 1e6, 2), "",
                     round(avg / 1e6, 2), "", "", "", "", ""])

    hdr = ["Enfoque", "Plan", "Inversion [MEUR]", "SW escenario [MEUR]",
           "SW promedio [MEUR]", "CPU [s]", "Plan articulo", "Inv. art.",
           "SW esc. art.", "SW prom. art."]
    write_csv("garver_tabla_IV.csv", hdr, rows)
    for r in rows:
        print(r[:6])

    # --------------------------------------- equivalencia binivel / un nivel
    print("\n=== Equivalencia binivel vs. un nivel ===")
    _, plan1, cost1, t1 = run(S, "single", solver)
    ob_b = pyo.value(bil_model.obj)
    m1 = tm.build_model(S, "single")
    tm.solve(m1, solver=solver)
    ob_1 = pyo.value(m1.obj)
    print("binivel:", tm.plan_str(bil_plan), ob_b, "| un nivel:", tm.plan_str(plan1), ob_1)
    write_csv("garver_equivalencia.csv",
              ["Modelo", "Plan", "Objetivo [EUR/ano]"],
              [["Binivel (36)-(45)", tm.plan_str(bil_plan), round(ob_b, 2)],
               ["Un nivel (solo primal)", tm.plan_str(plan1), round(ob_1, 2)]])

    # --------------------------------------- precios nodales del plan binivel
    rows = []
    for w in S.scen:
        lam_bil = {s: -pyo.value(bil_model.lam[s, w]) for s in S.buses}
        for s in S.buses:
            rows.append([w, s, round(lam_bil[s], 2), round(out[w]["lam"][s], 2)])
    write_csv("garver_precios_nodales.csv",
              ["Escenario", "Barra", "LMP binivel (-lambda) [EUR/MWh]",
               "LMP despacho LP [EUR/MWh]"], rows)
    write_csv("garver_bienestar_escenarios.csv",
              ["Escenario", "Peso", "SW [MEUR/ano]", "Racionamiento [MW]"],
              [[w, S.scen[w]["weight"], round(out[w]["SW"] / 1e6, 2),
                round(out[w]["shed"], 2)] for w in S.scen])

    # --------------------------------------- modelo clasico centralizado
    print("\n=== Modelo clasico centralizado (pico, escenario 1) ===")
    S1 = tm.build_system(D, [(1.0, SCENARIOS[0][1], [])])
    _, plan, cost, t = run(S1, "central", solver)
    print(tm.plan_str(plan), round(cost / 1e6, 3), "MEUR  (tesis: 3-5, 4-6 (3); 21,239)")
    write_csv("garver_clasico.csv", ["Plan", "Inversion [MEUR]", "Tesis plan", "Tesis inv."],
              [[tm.plan_str(plan), round(cost / 1e6, 3), "3-5, 4-6 (3)", 21.239]])

    # ------------------------------------------------------------------ Tabla V
    print("\n=== Tabla V: contingencias simples ===")
    rows = []
    base = {b: 1 for b in range(1, 6)}
    for cont in PAPER_V:
        sc = [(0.40, SCENARIOS[0][1], []), (0.25, SCENARIOS[1][1], []),
              (0.25, SCENARIOS[2][1], []), (0.10, base, [cont])]
        Sc = tm.build_system(D, sc)
        _, plan, cost, t = run(Sc, "bilevel", solver)
        avg, _ = tm.evaluate_plan(Sc, plan)
        p = PAPER_V[cont]
        rows.append([f"{cont[0]}-{cont[1]}", tm.plan_str(plan), round(cost / 1e6, 2),
                     round(avg / 1e6, 2), round(t, 2), p[0], p[1], p[2]])
        print(rows[-1])
    write_csv("garver_tabla_V.csv",
              ["Contingencia", "Plan", "Inversion [MEUR]", "SW promedio [MEUR]",
               "CPU [s]", "Plan articulo", "Inv. art.", "SW art."], rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="appsi_highs",
                    help="gurobi (licencia academica) o appsi_highs")
    main(ap.parse_args().solver)
