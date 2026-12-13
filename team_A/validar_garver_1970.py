"""Validacion contra el caso clasico de Garver (1970), modelo DC de minima
inversion, segun la referencia estandar de Romero, Monticelli, Garcia y
Haffner (2002), "Test systems and mathematical models for transmission network
expansion planning", IEE Proc.-Gener. Transm. Distrib. 149(1):27-36.

Soluciones de referencia (costos en 10^3 US$):
  * con redespacho de generacion:  3-5, 4-6 (3)             -> 110
  * sin redespacho de generacion:  2-6 (4), 3-5, 4-6 (2)    -> 200

Uso:  python validar_garver_1970.py [--solver gurobi|appsi_highs]
"""
import argparse

import pyomo.environ as pyo

from tnep import model as tm
from tnep.data_garver import CORRIDORS
from validar_garver import write_csv

# costos originales de Garver (10^3 US$) en el orden de la Tabla I
COSTOS_1970 = [40, 38, 60, 20, 68, 20, 40, 31, 30, 59, 20, 48, 63, 30, 61]
DEMANDAS = [(1, 80), (2, 240), (3, 40), (4, 160), (5, 240)]   # 760 MW
GEN_MAX = [(1, 150), (3, 360), (6, 600)]                      # con redespacho
GEN_FIJA = [(1, 50), (3, 165), (6, 545)]                      # sin redespacho

REF = {"Con redespacho": ("3-5, 4-6 (3)", 110),
       "Sin redespacho": ("2-6 (4), 3-5, 4-6 (2)", 200)}


def datos(gens):
    corr = [(o, r, x, cap, c, n0) for (o, r, x, cap, _, n0), c
            in zip(CORRIDORS, COSTOS_1970)]
    return dict(buses=[1, 2, 3, 4, 5, 6], slack=1, base_mva=100.0,
                corridors=corr, max_per_corridor=5, max_new_per_corridor=5,
                generators=[(b, [(p, 1.0)]) for b, p in gens],
                demands=[(b, [(d, 100.0)]) for b, d in DEMANDAS],
                scenarios=[(1.0, {b: 1.0 for b in range(1, 7)}, [])],
                sigma=1.0, crf=1.0, budget=1e9, dmin_frac=1.0,
                shed_mult=100.0, cost_unit=1.0)


def main(solver):
    rows = []
    for caso, gens, fija in [("Con redespacho", GEN_MAX, False),
                             ("Sin redespacho", GEN_FIJA, True)]:
        S = tm.build_system(datos(gens))
        m = tm.build_model(S, "central")
        if fija:   # generacion fija en su valor
            for q in S.gblocks:
                m.g[q, 1].fix(S.gblocks[q]["size"])
        tm.solve(m, solver=solver)
        plan, cost = tm.plan_of(S, m)
        ref_plan, ref_cost = REF[caso]
        rows.append([caso, ref_plan, ref_cost, tm.plan_str(plan), round(cost, 2),
                     "Si" if (tm.plan_str(plan) == ref_plan and abs(cost - ref_cost) < 1e-6)
                     else "No"])
        print(rows[-1])
    write_csv("garver_1970.csv",
              ["Caso", "Plan Garver (ref.)", "Costo ref. [10^3 US$]",
               "Plan este trabajo", "Costo este trabajo [10^3 US$]", "Coincide"], rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="appsi_highs")
    main(ap.parse_args().solver)
