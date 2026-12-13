"""Reto 1 - Validacion de Garces et al. (2009) en el IEEE RTS de 24 barras.

Reproduce:
  * Tabla VIII: caso sin contingencias (3 escenarios, presupuesto 23 MEUR).
  * Tabla X  : caso multicontingencia (22 escenarios, presupuesto 30 MEUR).

Uso:  python validar_rts24.py [--solver gurobi|appsi_highs] [--caso nc|mc|todos]
                              [--datos exactos|tabla] [--tlim 3600]

  --datos exactos (por defecto): bloques de oferta y demanda sin redondear
          (40/30/30 % y 80/10/10 % de 3 veces el IEEE RTS) y pesos 0,75/21 en el
          caso multicontingencia. Reproduce los bienestares publicados.
  --datos tabla: bloques y pesos redondeados, tal como se imprimen en las
          Tablas VI y IX. Mismos planes; bienestar con un desfase de 0,03 %.

Salidas en resultados/rts24_*.csv (sufijo _tabla con --datos tabla).
"""
import argparse
import time

import pyomo.environ as pyo

from tnep import model as tm
from tnep.data_rts import get_data, SCENARIOS_NC
from validar_garver import write_csv

PAPER_VIII = {
    "Binivel": ("6-10, 10-11, 11-13, 14-23", 22.99, None, 742.59),
    "Costo min. esc. 1": ("6-7, 7-8, 13-14", 9.02, 587.83, -2430.44),
    "Costo min. esc. 2": ("2-8, 6-7 (2), 7-8, 11-13", 17.48, 606.54, 687.17),
    "Costo min. esc. 3": ("6-10, 7-8 (2), 13-14", 9.13, 621.62, -1399.75),
}
PAPER_X = ("3-9, 6-10, 7-8 (2), 10-11, 11-13, 13-14", 28.64, 717.97)


def run(S, mode, solver, tlim=None):
    t = time.time()
    m = tm.build_model(S, mode)
    tm.solve(m, solver=solver, time_limit=tlim)
    plan, cost = tm.plan_of(S, m)
    return m, plan, cost, time.time() - t


def caso_nc(solver, tlim, exacto, suf):
    print("\n=== Tabla VIII: RTS24 sin contingencias ===")
    D = get_data("nc", exacto)
    S = tm.build_system(D)
    rows = []
    for label, mode in [("Binivel", "bilevel"), ("Un nivel (verificacion)", "single")]:
        m, plan, cost, t = run(S, mode, solver, tlim)
        avg, out = tm.evaluate_plan(S, plan)
        p = PAPER_VIII["Binivel"]
        rows.append([label, tm.plan_str(plan), round(cost / 1e6, 2), "",
                     round(avg / 1e6, 2), round(pyo.value(m.obj) / 1e6, 4), round(t, 1),
                     p[0], p[1], "", p[3]])
        print(rows[-1][:7], flush=True)
    for w, sc in enumerate(SCENARIOS_NC, start=1):
        Sw = tm.build_system(D, [(1.0, sc[1], [])])
        _, plan, cost, t = run(Sw, "costmin", solver, tlim)
        sw, _ = tm.evaluate_plan(Sw, plan)
        avg, _ = tm.evaluate_plan(S, plan)
        p = PAPER_VIII[f"Costo min. esc. {w}"]
        rows.append([f"Costo min. esc. {w}", tm.plan_str(plan), round(cost / 1e6, 2),
                     round(sw / 1e6, 2), round(avg / 1e6, 2), "", round(t, 1),
                     p[0], p[1], p[2], p[3]])
        print(rows[-1][:7], flush=True)
    write_csv(f"rts24_tabla_VIII{suf}.csv",
              ["Enfoque", "Plan", "Inversion [MEUR]", "SW escenario [MEUR]",
               "SW promedio [MEUR]", "Objetivo [MEUR]", "CPU [s]", "Plan articulo",
               "Inv. art.", "SW esc. art.", "SW prom. art."], rows)


def caso_mc(solver, tlim, exacto, suf):
    print("\n=== Tabla X: RTS24 multicontingencia ===")
    D = get_data("mc", exacto)
    S = tm.build_system(D)
    rows = []
    for label, mode in [("Un nivel (verificacion)", "single"), ("Binivel", "bilevel")]:
        m, plan, cost, t = run(S, mode, solver, tlim)
        avg, _ = tm.evaluate_plan(S, plan)
        rows.append([label, tm.plan_str(plan), round(cost / 1e6, 2), round(avg / 1e6, 2),
                     round(pyo.value(m.obj) / 1e6, 4), round(t, 1),
                     PAPER_X[0], PAPER_X[1], PAPER_X[2]])
        print(rows[-1][:6], flush=True)
        write_csv(f"rts24_tabla_X{suf}.csv",
                  ["Modelo", "Plan", "Inversion [MEUR]", "SW promedio [MEUR]",
                   "Objetivo [MEUR]", "CPU [s]", "Plan articulo", "Inv. art.", "SW art."],
                  rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="appsi_highs")
    ap.add_argument("--caso", default="todos", choices=["nc", "mc", "todos"])
    ap.add_argument("--datos", default="exactos", choices=["exactos", "tabla"],
                    help="exactos: bloques sin redondear; tabla: como se publican")
    ap.add_argument("--tlim", type=float, default=None, help="limite de tiempo [s]")
    a = ap.parse_args()
    exacto = a.datos == "exactos"
    suf = "" if exacto else "_tabla"
    print(f"Datos: {a.datos}")
    if a.caso in ("nc", "todos"):
        caso_nc(a.solver, a.tlim, exacto, suf)
    if a.caso in ("mc", "todos"):
        caso_mc(a.solver, a.tlim, exacto, suf)
