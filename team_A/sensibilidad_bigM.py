"""Sensibilidad de las constantes de linealizacion M (disyuntiva de flujo, (41))
y Gamma (cota de phi_k, (44)-(45)).

El articulo fija M = Gamma = 1000 "por simulaciones numericas". Aqui:
  1. Se mide el maximo |phi_k| requerido en la solucion optima (cota inferior
     para Gamma: si Gamma es menor, se recorta el espacio dual).
  2. Se resuelve el binivel con distintos Gamma y M y se compara plan, objetivo
     y tiempo.

Unidades del codigo: b_k en MW/rad, angulos en rad, phi en EUR/MWh. Con theta
en [-pi, pi], M = 2*pi es suficiente para la disyuntiva (41).

Uso:  python sensibilidad_bigM.py [--solver gurobi|appsi_highs]
"""
import argparse
import math
import time

import pyomo.environ as pyo

from tnep import model as tm
from tnep.data_garver import get_data as garver
from tnep.data_rts import get_data as rts
from validar_garver import write_csv


def max_phi(S, m):
    """max |phi_k| sobre lineas existentes y candidatas construidas."""
    v = 0.0
    for (k, w) in m.phi:
        if S.lines[k]["existing"] or pyo.value(m.x[k]) > 0.5:
            v = max(v, abs(pyo.value(m.phi[k, w])))
    return v


def main(solver):
    rows = []
    cases = [("Garver", tm.build_system(garver())),
             ("RTS24 sin cont.", tm.build_system(rts("nc", True)))]   # bloques sin redondear
    for name, S in cases:
        cU = max(d["cU"] for d in S.demands.values())
        configs = [
            ("Articulo: M=1000, G=1000", 1000, 1000),
            ("M=2pi, G=1000", 2 * math.pi * 1.001, 1000),
            ("M=2pi, G=2 max cU (propuesto)", 2 * math.pi * 1.001, 2 * cU),
            ("M=2pi, G=100 (recortado)", 2 * math.pi * 1.001, 100),
            ("M=2pi, G=10 (recortado)", 2 * math.pi * 1.001, 10),
        ]
        for label, M, G in configs:
            t = time.time()
            m = tm.build_model(S, "bilevel", M=M, Gamma=G)
            try:
                tm.solve(m, solver=solver, time_limit=900)
                dt = time.time() - t
                plan, cost = tm.plan_of(S, m)
                obj = pyo.value(m.obj) / 1e6
                mp = max_phi(S, m)
                rows.append([name, label, round(M, 3), G, tm.plan_str(plan),
                             round(cost / 1e6, 2), round(obj, 4), round(mp, 2), round(dt, 2)])
            except Exception:  # infactible
                dt = time.time() - t
                rows.append([name, label, round(M, 3), G, "INFACTIBLE", "", "", "", round(dt, 2)])
            print(rows[-1], flush=True)
    write_csv("sensibilidad_bigM.csv",
              ["Caso", "Configuracion", "M", "Gamma", "Plan", "Inversion [MEUR]",
               "Objetivo [MEUR/ano]", "max |phi| [EUR/MWh]", "CPU [s]"], rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="appsi_highs")
    main(ap.parse_args().solver)
