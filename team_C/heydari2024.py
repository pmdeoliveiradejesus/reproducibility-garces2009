# -*- coding: utf-8 -*-
"""
Modelo de Heydari y Barforoushi (2024), "HVDC/HVAC transmission network expansion planning in
electricity markets in the presence of wind resources", Electric Power Systems Research 229, 110182.

TNEP bilevel estocastico con: candidatas HVAC y HVDC, parques eolicos, bloques de demanda t con
N_t horas, escenarios de viento w y aversion al riesgo (CVaR del beneficio anual).

  solve(case)          modelo de un nivel (primal de cada despeje + nivel superior con CVaR)
  solve(case, mpec=1)  MPEC completo: primal + dual (30)-(53) + dualidad fuerte (54), linealizado
                       con (59)-(70)
  clear(...)           despeje de mercado (LP) con el plan fijo: LMP, energias, racionamiento

Datos del caso Garver:
  - bloques de oferta/demanda de Garces (2009), demanda x 2.2, precios de la Tabla 3 (x 1.1);
  - lineas HVAC/HVDC del repositorio GP de la UTP (ref. [41] del articulo);
  - niveles de carga y de viento medidos sobre la Fig. 2 del articulo (son los de Baringo y
    Conejo, 2012): 5 bloques de demanda x 6 intensidades de viento equiprobables.
Unidades: MW, rad, USD.
"""
import math
from dataclasses import dataclass
from typing import Dict, List

import numpy as np

from tnep_bilevel import INF, PI, Model, max_angle_gap

BASE = 100.0
BUSES = [1, 2, 3, 4, 5, 6]
REF = 1
# corredor: (i, j, x p.u., capacidad MW, costo HVAC M$, n0 existentes, costo HVDC M$)
CORR = [
    (1, 2, 0.40, 100, 40, 1, 64.6), (1, 3, 0.38, 100, 38, 0, 62.6), (1, 4, 0.60, 80, 60, 1, 80.6),
    (1, 5, 0.20, 100, 20, 1, 44.6), (1, 6, 0.68, 70, 68, 0, 86.4), (2, 3, 0.20, 100, 20, 1, 44.6),
    (2, 4, 0.40, 100, 40, 1, 64.6), (2, 5, 0.31, 100, 31, 0, 55.6), (2, 6, 0.30, 100, 30, 0, 54.6),
    (3, 4, 0.59, 82, 59, 0, 80.0), (3, 5, 0.20, 100, 20, 1, 44.6), (3, 6, 0.48, 100, 48, 0, 72.6),
    (4, 5, 0.63, 75, 63, 0, 82.5), (4, 6, 0.30, 100, 30, 0, 54.6), (5, 6, 0.61, 78, 61, 0, 81.1),
]
MAX_AC, MAX_DC = 4, 2
# unidades termicas: (barra, bloques MW, precios $/MWh)  -- Tabla 3
THERMAL = [(1, [60, 45, 45], [66, 71.5, 74.8]),
           (3, [144, 108, 108], [71.5, 74.8, 77]),
           (6, [240, 180, 180], [77, 82.5, 88])]
# caso 1: las unidades de las barras 4 y 6 son termicas
EXTRA_THERMAL = [(4, [200, 150, 150], [71.5, 76, 80]), (6, [200, 150, 150], [71.5, 76, 80])]
# parques eolicos: (barra, capacidad MW, multiplicador de intensidad); oferta a precio cero
WIND = [(4, 500.0, 1.0), (6, 500.0, 1.1)]
# demandas: barra -> (bloques MW de Garces, precios de compra $/MWh de la Tabla 3)
DEM = {1: ([72, 4, 4], [123.75, 90.2, 88]), 2: ([216, 12, 12], [126.5, 82.5, 79.2]),
       3: ([36, 2, 2], [132, 88, 77]), 4: ([144, 8, 8], [121, 93.5, 82.5]),
       5: ([216, 12, 12], [123.2, 88, 83.6])}
DEMAND_COEF = 2.2
# Fig. 2: (nivel de carga p.u., horas) y niveles de viento p.u. por bloque
LOAD_BLOCKS = [(0.914, 1000), (0.774, 3000), (0.635, 3000), (0.480, 1000), (0.334, 760)]
WIND_LEVELS = [[0.468, 0.354, 0.264, 0.198, 0.130, 0.066],
               [0.473, 0.335, 0.259, 0.192, 0.126, 0.060],
               [0.421, 0.296, 0.234, 0.179, 0.121, 0.066],
               [0.514, 0.402, 0.300, 0.222, 0.145, 0.074],
               [0.507, 0.401, 0.321, 0.226, 0.116, 0.042]]
NW = 6
CRF = 0.10 * 1.10 ** 25 / (1.10 ** 25 - 1)       # 10 %, 25 anos = 0.110168
BUDGET = 400e6
DMIN, SHED_FACTOR = 0.90, 10.0

# resultados publicados (Tabla 4)
PAPER = {
    1: dict(obj=442.81, ac={(2, 6): 4, (3, 5): 3}, dc={}, sw=462.64, inv=180.0, fossil=9627.92,
            wind=0.0, cons=9627.92, lmp=78.1, lmp_sd=6.104),
    2: dict(obj=489.94, ac={(2, 6): 4, (3, 5): 2, (4, 6): 2, (5, 6): 2}, dc={}, sw=527.62, inv=342.0,
            fossil=7120.48, wind=2213.81, cons=9400.21, lmp=236.186, lmp_sd=376.042),
    3: dict(obj=492.98, ac={(2, 6): 4, (3, 5): 3, (3, 6): 1, (4, 6): 2}, dc={(2, 6): 1}, sw=530.73,
            inv=342.6, fossil=7138.66, wind=2213.81, cons=9415.87, lmp=193.301, lmp_sd=338.956),
    4: dict(obj=1652.41, ac={(2, 6): 4, (3, 5): 3, (4, 6): 3}, dc={(2, 6): 1}, sw=526.25, inv=324.6,
            fossil=7119.39, wind=2210.24, cons=9396.5, lmp=243.29, lmp_sd=393.51, cvar=232.38),
}


@dataclass
class Case:
    wind: bool = True
    hvdc: bool = True
    beta: float = 0.0
    alpha: float = 0.8
    demand_coef: float = DEMAND_COEF
    name: str = ""


CASES = {1: Case(False, False, name="1: solo termicas, HVAC"),
         2: Case(True, False, name="2: viento, HVAC"),
         3: Case(True, True, name="3: viento, HVAC + HVDC"),
         4: Case(True, True, beta=5.0, name="4: viento, HVAC + HVDC, riesgo")}


@dataclass
class Line:
    idx: int
    corridor: int
    copy: int
    i: int
    j: int
    b: float
    fmax: float
    cost: float
    existing: bool
    dc: bool


def build_lines(hvdc: bool) -> List[Line]:
    lines = []
    for c, (i, j, x, cap, cac, n0, cdc) in enumerate(CORR):
        for k in range(MAX_AC):
            lines.append(Line(len(lines), c, k, i, j, BASE / x, cap, cac * 1e6, k < n0, False))
        if hvdc:
            for k in range(MAX_DC):
                lines.append(Line(len(lines), c, k, i, j, 0.0, cap, cdc * 1e6, False, True))
    return lines


def angle_bigM(lines) -> Dict[int, float]:
    edges = [(ln.i, ln.j, ln.fmax / ln.b) for ln in lines if ln.existing]
    return max_angle_gap(BUSES, edges, [(i, j) for i, j, *_r in CORR])


def generators(case: Case, t: int, w: int):
    """Lista (barra, tamano MW, precio) de los bloques ofertados en el bloque t y escenario w."""
    gens = [(bus, s, p) for bus, sizes, prices in THERMAL for s, p in zip(sizes, prices)]
    if case.wind:
        for bus, cap, mult in WIND:
            gens.append((bus, cap * min(1.0, mult * WIND_LEVELS[t][w]), 0.0))
    else:
        gens += [(bus, s, p) for bus, sizes, prices in EXTRA_THERMAL for s, p in zip(sizes, prices)]
    return gens


def add_investment(m: Model, lines, fixed=None):
    x = {}
    for ln in lines:
        if not ln.existing:
            x[ln.idx] = m.var(0, 1, integer=True)
    m.con([(x[ln.idx], ln.cost) for ln in lines if not ln.existing], hi=BUDGET)        # (3)
    by = {}
    for ln in lines:
        if not ln.existing:
            by.setdefault((ln.corridor, ln.dc), []).append(ln)
    for lst in by.values():                                   # ruptura de simetria
        for a, b in zip(lst[:-1], lst[1:]):
            m.con([(x[a.idx], 1.0), (x[b.idx], -1.0)], lo=0.0)
    if fixed is not None:
        ac, dc = fixed
        for (c, isdc), lst in by.items():
            n = (dc if isdc else ac).get((lst[0].i, lst[0].j), 0)
            for k, ln in enumerate(lst):
                m.lb[x[ln.idx]] = m.ub[x[ln.idx]] = 1.0 if k < n else 0.0
    return x


def add_primal(m: Model, case: Case, lines, x, t: int, w: int, bigM):
    """Restricciones primales (10)-(28) del despeje (t, w), con (59)-(63)."""
    level = case.demand_coef * LOAD_BLOCKS[t][0]
    P = dict(g=[], d={}, r={}, f={}, th={}, wind=[])
    sw = []
    for bus, size, price in generators(case, t, w):
        v = m.var(0, size); P["g"].append((bus, v, price)); sw.append((v, -price))
        if price == 0.0 and case.wind:
            P["wind"].append(v)
    for bus, (sizes, prices) in DEM.items():
        for h, (s, p) in enumerate(zip(sizes, prices)):
            v = m.var(0, s * level); P["d"][(bus, h)] = v; sw.append((v, p))
        dtot = sum(sizes) * level
        v = m.var(0, dtot); P["r"][bus] = v; sw.append((v, -SHED_FACTOR * prices[0]))
        m.con([(P["d"][(bus, h)], 1.0) for h in range(len(sizes))], lo=DMIN * dtot)      # (21)
    for bus in BUSES:
        P["th"][bus] = m.var(0, 0) if bus == REF else m.var(-PI, PI)
    for ln in lines:
        f = m.var(-ln.fmax, ln.fmax)
        if ln.dc:                                              # (14)-(16): |f| <= x fmax
            m.con([(f, 1.0), (x[ln.idx], -ln.fmax)], hi=0.0)
            m.con([(f, 1.0), (x[ln.idx], ln.fmax)], lo=0.0)
        elif ln.existing:                                      # (11)
            m.con([(f, 1.0), (P["th"][ln.i], -ln.b), (P["th"][ln.j], ln.b)], lo=0.0, hi=0.0)
        else:                                                  # (59)-(60)
            xk, Mk = x[ln.idx], bigM[ln.corridor]
            m.con([(f, 1.0), (xk, -ln.fmax)], hi=0.0)
            m.con([(f, 1.0), (xk, ln.fmax)], lo=0.0)
            m.con([(f, 1.0 / ln.b), (P["th"][ln.i], -1.0), (P["th"][ln.j], 1.0), (xk, Mk)], hi=Mk)
            m.con([(f, 1.0 / ln.b), (P["th"][ln.i], -1.0), (P["th"][ln.j], 1.0), (xk, -Mk)], lo=-Mk)
        P["f"][ln.idx] = f
    P["bal"] = {}
    for bus in BUSES:                                          # (10)
        tms = [(v, 1.0) for b, v, _p in P["g"] if b == bus]
        if bus in DEM:
            tms += [(P["d"][(bus, h)], -1.0) for h in range(len(DEM[bus][0]))] + [(P["r"][bus], 1.0)]
        for ln in lines:
            if ln.i == bus:
                tms.append((P["f"][ln.idx], -1.0))
            elif ln.j == bus:
                tms.append((P["f"][ln.idx], 1.0))
        P["bal"][bus] = m.con(tms, lo=0.0, hi=0.0)
    P["sw"] = sw
    return P


def add_dual(m: Model, case: Case, lines, x, P, t: int, w: int, gamma: float):
    """Restricciones duales (30)-(53) y dualidad fuerte (54), linealizadas con (64)-(70)."""
    level = case.demand_coef * LOAD_BLOCKS[t][0]
    lam = {b: m.var(-INF, INF) for b in BUSES}
    dobj = []
    for bus, v, price in P["g"]:                               # (30)-(31)
        u = m.var(0, INF); m.con([(lam[bus], 1.0), (u, 1.0)], lo=-price); dobj.append((u, m.ub[v]))
    for bus, (sizes, prices) in DEM.items():                   # (32)-(33)
        dtot = sum(sizes) * level
        rho = m.var(-INF, 0); dobj.append((rho, DMIN * dtot))
        for h, p in enumerate(prices):
            be = m.var(0, INF); m.con([(lam[bus], -1.0), (be, 1.0), (rho, 1.0)], lo=p)
            dobj.append((be, sizes[h] * level))
        al = m.var(0, INF); m.con([(lam[bus], 1.0), (al, 1.0)], lo=-SHED_FACTOR * prices[0])
        dobj.append((al, dtot))
    th = {b: [] for b in BUSES}
    for ln in lines:
        phi = m.var(-gamma, gamma)
        pmax = m.var(0, INF); pmin = m.var(-INF, 0)
        dobj += [(pmax, ln.fmax), (pmin, -ln.fmax)]
        if ln.existing:
            eff = [(phi, 1.0)]
        else:                                                  # x*phi = phi - phi^-  (65)-(66), (69)-(70)
            xk = x[ln.idx]; neg = m.var(-gamma, gamma)
            m.con([(phi, 1.0), (neg, -1.0), (xk, -gamma)], hi=0.0)
            m.con([(phi, 1.0), (neg, -1.0), (xk, gamma)], lo=0.0)
            m.con([(neg, 1.0), (xk, gamma)], hi=gamma)
            m.con([(neg, 1.0), (xk, -gamma)], lo=-gamma)
            eff = [(phi, 1.0), (neg, -1.0)]
        if ln.dc:
            m.con([(lam[ln.i], -1.0), (lam[ln.j], 1.0), (phi, 1.0)], lo=0, hi=0)          # (35)
            m.con([(v, -cf) for v, cf in eff] + [(pmax, 1.0), (pmin, 1.0)], lo=0, hi=0)   # (36)/(64)
        else:
            m.con([(lam[ln.i], -1.0), (lam[ln.j], 1.0), (phi, 1.0), (pmax, 1.0), (pmin, 1.0)],
                  lo=0, hi=0)                                                              # (34)
            for v, cf in eff:                                                              # (67)-(68)
                th[ln.i].append((v, -ln.b * cf)); th[ln.j].append((v, ln.b * cf))
    for b in BUSES:
        if b == REF:
            chi = m.var(-INF, INF); m.con(th[b] + [(chi, 1.0)], lo=0, hi=0)
        else:
            a1 = m.var(0, INF); a2 = m.var(-INF, 0)
            m.con(th[b] + [(a1, 1.0), (a2, 1.0)], lo=0, hi=0); dobj += [(a1, PI), (a2, -PI)]
    m.con(P["sw"] + [(v, -cf) for v, cf in dobj], lo=0.0, hi=0.0)                          # (54)


def plan_of(lines, xval):
    ac, dc = {}, {}
    for ln in lines:
        if not ln.existing and xval.get(ln.idx, 0) > 0.5:
            tgt = dc if ln.dc else ac
            tgt[(ln.i, ln.j)] = tgt.get((ln.i, ln.j), 0) + 1
    return dict(sorted(ac.items())), dict(sorted(dc.items()))


def plan_cost(lines, plan):
    ac, dc = plan
    cost = 0.0
    for c, (i, j, _x, _cap, cac, _n0, cdc) in enumerate(CORR):
        cost += ac.get((i, j), 0) * cac * 1e6 + dc.get((i, j), 0) * cdc * 1e6
    return cost


def pstr(d):
    return ", ".join(f"{i}-{j} ({n})" for (i, j), n in d.items()) or "-"


def solve(case: Case, mpec=False, fixed=None, gamma=5000.0, time_limit=1800, mip_gap=1e-5,
          verbose=False):
    """Problema (1)-(28). Con mpec=False se omite el arg max (9) (modelo de un nivel); con
    mpec=True se agregan las restricciones duales y la dualidad fuerte de cada despeje."""
    lines = build_lines(case.hvdc)
    bigM = angle_bigM(lines)
    m = Model()
    x = add_investment(m, lines, fixed)
    for ln in lines:
        if not ln.existing:
            m.add_obj(x[ln.idx], -CRF * ln.cost)
    NT = len(LOAD_BLOCKS)
    prim = {}
    for t in range(NT):
        for w in range(NW):
            P = add_primal(m, case, lines, x, t, w, bigM)
            for v, cf in P["sw"]:
                m.add_obj(v, LOAD_BLOCKS[t][1] / NW * cf)       # N_t * delta(w)
            if mpec:
                add_dual(m, case, lines, x, P, t, w, gamma)
            prim[(t, w)] = P
    if case.beta > 0:                                          # (1)-(2), (8): CVaR del beneficio
        eta = m.var(-INF, INF, obj=case.beta)
        for w in range(NW):
            S = m.var(0, INF, obj=-case.beta / NW / (1 - case.alpha))
            terms = [(S, 1.0), (eta, -1.0)]
            for t in range(NT):
                terms += [(v, LOAD_BLOCKS[t][1] * cf) for v, cf in prim[(t, w)]["sw"]]
            terms += [(x[ln.idx], -CRF * ln.cost) for ln in lines if not ln.existing]
            m.con(terms, lo=0.0)                               # S(w) >= eta - beneficio(w)
    res = m.solve(True, time_limit, mip_gap, verbose)
    if res.x is None:
        return dict(status=res.message, cpu=res.cpu)
    plan = plan_of(lines, {k: res.x[v] for k, v in x.items()})
    return dict(status="optimo" if res.status == 0 else res.message, cpu=res.cpu, plan=plan,
                obj=res.fun / 1e6, gap=getattr(res, "mip_gap", 0.0) or 0.0, nvars=len(m.lb),
                ncons=m.nrow, nbin=sum(m.integ), inv=plan_cost(lines, plan) / 1e6)


def clear(case: Case, plan, t: int, w: int):
    """Despeje de mercado (9)-(28) con el plan fijo. Devuelve bienestar ($/h), LMP y energias."""
    lines = build_lines(case.hvdc)
    m = Model()
    x = add_investment(m, lines, fixed=plan)
    P = add_primal(m, case, lines, x, t, w, angle_bigM(lines))
    for v, cf in P["sw"]:
        m.add_obj(v, cf)
    res, pos = m.solve_lp()
    X = res.x
    lmp = [float(res.eqlin.marginals[pos[P["bal"][b]]]) for b in BUSES]
    wind = sum(X[v] for v in P["wind"])
    gen = sum(X[v] for _b, v, _p in P["g"])
    return dict(sw=-res.fun, lmp=lmp, wind=wind, fossil=gen - wind,
                cons=sum(X[v] for v in P["d"].values()), shed=sum(X[v] for v in P["r"].values()))


def evaluate(case: Case, plan):
    """Indicadores de la Tabla 4 para un plan dado (M$, GWh, $/MWh)."""
    NT = len(LOAD_BLOCKS)
    tot = dict(sw=0.0, fossil=0.0, wind=0.0, cons=0.0, shed=0.0)
    lmps, wts, profit = [], [], np.zeros(NW)
    lines = build_lines(case.hvdc)
    inv = plan_cost(lines, plan)
    for t in range(NT):
        for w in range(NW):
            r = clear(case, plan, t, w)
            h = LOAD_BLOCKS[t][1]
            for k in tot:
                tot[k] += h / NW * r[k]
            profit[w] += h * r["sw"]
            lmps += r["lmp"]; wts += [h / NW] * len(BUSES)
    lmps, wts = np.array(lmps), np.array(wts)
    profit -= CRF * inv
    order = np.sort(profit); ntail = (1 - case.alpha) * NW      # CVaR discreto, pesos iguales
    k = int(math.floor(ntail + 1e-9)); cvar = order[:k].sum()
    if ntail - k > 1e-9:
        cvar += (ntail - k) * order[k]
    cvar /= ntail
    mean_w = float(np.average(lmps, weights=wts))
    return dict(sw=tot["sw"] / 1e6, inv=inv / 1e6, obj=(tot["sw"] - CRF * inv) / 1e6,
                fossil=tot["fossil"] / 1e3, wind=tot["wind"] / 1e3, cons=tot["cons"] / 1e3,
                shed=tot["shed"] / 1e3, lmp=float(lmps.mean()), lmp_sd=float(lmps.std()),
                lmp_h=mean_w, lmp_h_sd=float(np.sqrt(np.average((lmps - mean_w) ** 2, weights=wts))),
                cvar=float(cvar / 1e6), profit=(profit / 1e6).round(2).tolist())
