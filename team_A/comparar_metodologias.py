"""Reto 2 - Comparacion de metodologias para representar la incertidumbre en el
TNEP binivel de Garces, sobre los casos 1 y 2 de Heydari (2024) en Garver.

  Metodologia 1: segmentacion mediante curva de duracion (Heydari):
                 5 bloques de carga x 6 intensidades de viento.
  Metodologia 2: Point Estimate Method de Hong (1998), esquemas 2m y 2m+1;
                 en el caso 2, por bloque (viento) o global (carga y viento).

Cada plan se evalua ademas con la referencia (metodologia 1 completa) para
medir la perdida de bienestar por usar una representacion mas gruesa.

Uso:  python comparar_metodologias.py [--solver gurobi|appsi_highs]
Salida: resultados/comparacion_metodologias.csv
"""
import argparse
import math
import time

import pyomo.environ as pyo

from tnep import model as tm
from tnep.data_heydari import get_data, escenarios, escenarios_pem
from validar_garver import write_csv
from validar_heydari import indicadores


def sw_por_escenario(S, plan):
    """bienestar horario por escenario [$/h] y probabilidad (peso/horas totales)"""
    m = tm.build_model(S, "single", fixed_x=tm.plan_to_x(S, plan))
    for v in m.x.values():
        v.domain = pyo.Reals
    pyo.SolverFactory("appsi_highs").solve(m)
    T = sum(S.scen[w]["weight"] for w in S.scen)
    return [(pyo.value(m.SW(w)), S.scen[w]["weight"] / T) for w in S.scen], T


def estadisticos(S, plan):
    vals, T = sw_por_escenario(S, plan)
    e = sum(p * v for v, p in vals)
    var = sum(p * v * v for v, p in vals) - e * e
    return e * T / 1e6, math.sqrt(max(var, 0.0))     # E[SW] anual [M$], desv. horaria [$/h]


def metodologias(caso):
    if caso == 1:
        return [("M1 Curva de duracion (Heydari)", escenarios(False)),
                ("M2 PEM 2m", escenarios_pem(1, "2m")),
                ("M2 PEM 2m+1", escenarios_pem(1, "2m+1"))]
    return [("M1 Curva de duracion (Heydari)", escenarios(True)),
            ("M2 PEM 2m por bloque", escenarios_pem(2, "2m", "bloques")),
            ("M2 PEM 2m+1 por bloque", escenarios_pem(2, "2m+1", "bloques")),
            ("M2 PEM 2m global", escenarios_pem(2, "2m", "global")),
            ("M2 PEM 2m+1 global", escenarios_pem(2, "2m+1", "global"))]


def main(solver):
    rows = []
    for caso in (1, 2):
        D = get_data(caso)
        S_ref = tm.build_system(D)                       # referencia = metodologia 1
        crf, ref_obj_opt = D["crf"], None
        for nombre, sc in metodologias(caso):
            D_m = dict(D, scenarios=sc)
            S = tm.build_system(D_m)
            gamma = 20 * max(d["cU"] for d in S.demands.values())
            t = time.time()
            m = tm.build_model(S, "bilevel", Gamma=gamma)
            tm.solve(m, solver=solver)
            cpu = time.time() - t
            plan, cost = tm.plan_of(S, m)
            esw_m, sd_m = estadisticos(S, plan)          # estimacion de la propia metodologia
            esw_r, sd_r = estadisticos(S_ref, plan)      # evaluado con la referencia
            obj_r = esw_r - crf * cost / 1e6
            if ref_obj_opt is None:
                ref_obj_opt = obj_r
            rows.append([caso, nombre, len(sc), tm.plan_str(plan), round(cost / 1e6, 2),
                         round(pyo.value(m.obj) / 1e6, 2), round(esw_m, 2), round(sd_m, 0),
                         round(esw_r, 2), round(sd_r, 0), round(obj_r, 2),
                         round(ref_obj_opt - obj_r, 2), round(cpu, 1)])
            print(rows[-1], flush=True)
    write_csv("comparacion_metodologias.csv",
              ["Caso", "Metodologia", "Escenarios", "Plan", "Inversion [M$]",
               "Objetivo propio [M$]", "E[SW] propio [M$]", "Desv. SW propia [$/h]",
               "E[SW] referencia [M$]", "Desv. SW referencia [$/h]",
               "Objetivo referencia [M$]", "Perdida vs M1 [M$/ano]", "CPU binivel [s]"], rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="appsi_highs")
    main(ap.parse_args().solver)
