"""Reto 2 - Validacion de Heydari y Barforoushi (2024) en el sistema de Garver,
casos 1 (solo termicas) y 2 (termicas + eolica), Tabla 4.

Incertidumbre representada como en Heydari: curva de duracion de carga en 5
bloques y 6 intensidades de viento por bloque (Fig. 2, digitalizada).

Uso:  python validar_heydari.py [--solver gurobi|appsi_highs]
Salida: resultados/heydari_tabla4.csv
"""
import argparse
import time

import numpy as np
import pyomo.environ as pyo

from tnep import model as tm
from tnep.data_heydari import get_data
from validar_garver import write_csv

PAPER = {  # Tabla 4 de Heydari
    1: dict(plan="2-6 (4), 3-5 (3)", inv=180.0, obj=442.81, ESW=462.64, Efosil=9627.92,
            Eeol=None, Econs=9627.92, LMPmed=78.1, LMPstd=6.104),
    2: dict(plan="2-6 (4), 3-5 (2), 4-6 (2), 5-6 (2)", inv=342.0, obj=489.94, ESW=527.62,
            Efosil=7120.48, Eeol=2213.81, Econs=9400.21, LMPmed=236.186, LMPstd=376.042),
}


def indicadores(S, plan):
    """Despacho LP con el plan fijo: bienestar esperado, energias y LMP."""
    m = tm.build_model(S, "single", fixed_x=tm.plan_to_x(S, plan))
    for v in m.x.values():
        v.domain = pyo.Reals
    m.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)
    pyo.SolverFactory("appsi_highs").solve(m)
    W = list(S.scen)
    wt = {w: S.scen[w]["weight"] for w in W}           # horas
    eol = [q for q in S.gblocks if S.gblocks[q]["price"] == 0.0]
    ef = sum(wt[w] * sum(pyo.value(m.g[q, w]) for q in S.gblocks if q not in eol) for w in W)
    ew = sum(wt[w] * sum(pyo.value(m.g[q, w]) for q in eol) for w in W)
    # Heydari reporta como consumo la energia generada + racionamiento (= sum d)
    ec = sum(wt[w] * sum(pyo.value(m.d[q, w]) for q in S.dblocks) for w in W)
    lam = np.array([[-m.dual[m.bal[s, w]] / wt[w] for s in S.buses] for w in W])
    return dict(ESW=sum(wt[w] * pyo.value(m.SW(w)) for w in W) / 1e6,
                Efosil=ef / 1e3, Eeol=ew / 1e3, Econs=ec / 1e3,
                LMPmed=float(lam.mean()), LMPstd=float(lam.std()))


def rangos_energia(S, plan):
    """Rango de cada indicador de energia entre todos los despachos que alcanzan el
    bienestar optimo. Varias pujas de demanda igualan ofertas de generacion (ambas
    son las de Garces x 1,1), asi que aceptar o no esos bloques no cambia el
    bienestar y las energias no quedan determinadas de forma unica."""
    m = tm.build_model(S, "single", fixed_x=tm.plan_to_x(S, plan))
    for v in m.x.values():
        v.domain = pyo.Reals
    opt = pyo.SolverFactory("appsi_highs")
    opt.solve(m)
    W = list(S.scen)
    wt = {w: S.scen[w]["weight"] for w in W}
    sw = sum(wt[w] * m.SW(w) for w in W)
    eol = [q for q in S.gblocks if S.gblocks[q]["price"] == 0.0]
    expr = {
        "E fosil [GWh]": sum(wt[w] * m.g[q, w] for w in W for q in S.gblocks if q not in eol) / 1e3,
        "E eolica [GWh]": sum(wt[w] * m.g[q, w] for w in W for q in eol) / 1e3 if eol else None,
        "Consumo [GWh]": sum(wt[w] * m.d[q, w] for w in W for q in S.dblocks) / 1e3,
        "Racionamiento [GWh]": sum(wt[w] * m.r[j, w] for w in W for j in S.demands) / 1e3,
    }
    m.keep = pyo.Constraint(expr=sw >= pyo.value(sw) - 1.0)      # 1 $ de tolerancia
    m.obj.deactivate()
    out = {}
    for nombre, e in expr.items():
        if e is None:
            continue
        lim = []
        for sense in (pyo.minimize, pyo.maximize):
            m.o2 = pyo.Objective(expr=e, sense=sense)
            opt.solve(m)
            lim.append(pyo.value(e))
            m.del_component(m.o2)
        out[nombre] = lim
    return out


def main(solver):
    rows = []
    rangos = []
    for caso in (1, 2):
        S = tm.build_system(get_data(caso))
        gamma = 20 * max(d["cU"] for d in S.demands.values())   # cota holgada
        for modo in ("bilevel", "single"):
            t = time.time()
            m = tm.build_model(S, modo, Gamma=gamma)
            tm.solve(m, solver=solver)
            plan, cost = tm.plan_of(S, m)
            ind = indicadores(S, plan)
            p = PAPER[caso]
            rows.append([caso, "Binivel" if modo == "bilevel" else "Un nivel",
                         tm.plan_str(plan), p["plan"], round(cost / 1e6, 2), p["inv"],
                         round(pyo.value(m.obj) / 1e6, 2), p["obj"],
                         round(ind["ESW"], 2), p["ESW"], round(ind["Efosil"], 2), p["Efosil"],
                         round(ind["Eeol"], 2), p["Eeol"] or "", round(ind["Econs"], 2), p["Econs"],
                         round(ind["LMPmed"], 2), p["LMPmed"], round(ind["LMPstd"], 2), p["LMPstd"],
                         round(time.time() - t, 1)])
            print(rows[-1][:9], flush=True)
        pub = {"E fosil [GWh]": PAPER[caso]["Efosil"], "E eolica [GWh]": PAPER[caso]["Eeol"],
               "Consumo [GWh]": PAPER[caso]["Econs"],
               "Racionamiento [GWh]": round(PAPER[caso]["Econs"] - PAPER[caso]["Efosil"]
                                            - (PAPER[caso]["Eeol"] or 0.0), 2)}
        for nombre, (lo, hi) in rangos_energia(S, plan).items():
            rangos.append([caso, nombre, round(lo, 2), round(hi, 2), pub[nombre],
                           "Si" if lo - 0.005 <= pub[nombre] <= hi + 0.005 else "No"])
            print(rangos[-1], flush=True)
    write_csv("heydari_rangos_energia.csv",
              ["Caso", "Indicador", "Minimo entre despachos optimos", "Maximo entre despachos optimos",
               "Heydari", "Heydari dentro del rango"], rangos)
    write_csv("heydari_tabla4.csv",
              ["Caso", "Modelo", "Plan", "Plan Heydari", "Inversion [M$]", "Inv. Heydari",
               "Objetivo [M$]", "Obj. Heydari", "E[SW] [M$]", "E[SW] Heydari",
               "E fosil [GWh]", "E fosil Heydari", "E eolica [GWh]", "E eolica Heydari",
               "Consumo [GWh]", "Consumo Heydari", "LMP medio [$/MWh]", "LMP medio Heydari",
               "LMP desv. [$/MWh]", "LMP desv. Heydari", "CPU [s]"], rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="appsi_highs")
    main(ap.parse_args().solver)
