# -*- coding: utf-8 -*-
"""
TNEP bilevel en ambiente de mercado - Garces, Conejo, Garcia-Bertrand y Romero (2009).

Modelos implementados (todos MILP/LP, resueltos con HiGHS via scipy):

  solve_mpec(...)        Problema (36)-(39) linealizado con (40)-(45): restricciones primales,
                         restricciones duales e igualdad de dualidad fuerte de cada problema de
                         nivel inferior (un despeje de mercado por escenario).
  solve_single_level(...) Equivalente de un solo nivel (seccion II-B del articulo): valido cuando
                         el objetivo del nivel superior y los de los niveles inferiores "apuntan
                         en la misma direccion" (objetivo (1) con pesos no negativos).
  solve_costmin(...)     Modelo de minimizacion de costos (inversion + racionamiento), un escenario.
  clear_market(...)      Despeje de mercado (LP) para un plan fijo: bienestar social, racionamiento,
                         precios nodales.

Convenciones: potencia en MW; angulos en rad; b_k = base/x_k (MW/rad); dinero en EUR.
Una "linea" es un circuito individual; cada corredor admite hasta `max_lines` circuitos identicos.
"""
import heapq
import math
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import coo_matrix, vstack

from tnep_data import Scenario, System

INF = np.inf
PI = math.pi


# ------------------------------------------------------------------ capa de modelado minima
class Model:
    """Constructor de MILP disperso: variables por indice, restricciones lo <= a'x <= hi."""

    def __init__(self):
        self.lb, self.ub, self.c, self.integ, self.names = [], [], [], [], []
        self.ri, self.ci, self.v, self.lo, self.hi = [], [], [], [], []
        self.nrow = 0

    def var(self, lb=0.0, ub=INF, obj=0.0, integer=False, name=""):
        self.lb.append(lb); self.ub.append(ub); self.c.append(obj)
        self.integ.append(1 if integer else 0); self.names.append(name)
        return len(self.lb) - 1

    def con(self, terms: Sequence[Tuple[int, float]], lo=-INF, hi=INF):
        for j, a in terms:
            if a != 0.0:
                self.ri.append(self.nrow); self.ci.append(j); self.v.append(a)
        self.lo.append(lo); self.hi.append(hi)
        self.nrow += 1
        return self.nrow - 1

    def add_obj(self, j, coef):
        self.c[j] += coef

    def matrix(self):
        return coo_matrix((self.v, (self.ri, self.ci)), shape=(self.nrow, len(self.lb))).tocsr()

    def solve(self, maximize=True, time_limit=None, mip_gap=1e-6, verbose=False):
        c = np.array(self.c, dtype=float)
        if maximize:
            c = -c
        opts = {"disp": verbose, "mip_rel_gap": mip_gap}
        if time_limit:
            opts["time_limit"] = time_limit
        t0 = time.time()
        res = milp(c, constraints=LinearConstraint(self.matrix(), self.lo, self.hi),
                   bounds=Bounds(self.lb, self.ub), integrality=np.array(self.integ), options=opts)
        res.cpu = time.time() - t0
        if res.x is not None and maximize:
            res.fun = -res.fun
        return res

    def solve_lp(self):
        """LP continuo con linprog, que (a diferencia de milp) entrega los duales. Minimiza -c'x.
        Devuelve (res, pos): pos[fila de igualdad] = indice en res.eqlin.marginals."""
        A = self.matrix()
        lo, hi = np.array(self.lo), np.array(self.hi)
        eq = lo == hi
        up, low = ~eq & np.isfinite(hi), ~eq & np.isfinite(lo)
        res = linprog(-np.array(self.c), A_ub=vstack([A[up], -A[low]]), b_ub=np.concatenate([hi[up], -lo[low]]),
                      A_eq=A[eq], b_eq=lo[eq], bounds=list(zip(self.lb, self.ub)), method="highs")
        return res, {r: k for k, r in enumerate(np.flatnonzero(eq))}


# ------------------------------------------------------------------ red
@dataclass
class Line:
    idx: int
    corridor: int
    copy: int          # 0, 1, 2 dentro del corredor
    i: int
    j: int
    b: float           # MW/rad
    fmax: float        # MW
    cost: float        # EUR
    existing: bool


def build_lines(sysd: System) -> List[Line]:
    lines = []
    for c, (i, j, x, cap, cost, n0) in enumerate(sysd.corridors):
        for k in range(sysd.max_lines):
            lines.append(Line(len(lines), c, k, i, j, sysd.base_mva / x, cap, cost * 1e3, k < n0))
    return lines


def available(line: Line, sc: Scenario) -> bool:
    """Una contingencia retira UNA linea existente del corredor (la copia 0)."""
    return not (line.existing and line.copy == 0 and (line.i, line.j) in sc.outage)


def max_angle_gap(buses, edges, pairs) -> Dict[int, float]:
    """M disyuntivo minimo valido para cada par (i, j): camino mas corto entre i y j sobre las
    lineas existentes `edges` = (i, j, fmax/b), su maxima apertura angular; acotado por 2*pi."""
    adj = {b: [] for b in buses}
    for i, j, w in edges:
        adj[i].append((j, w)); adj[j].append((i, w))
    out = {}
    for c, (s, t) in enumerate(pairs):
        d = {s: 0.0}; pq = [(0.0, s)]
        while pq:
            du, u = heapq.heappop(pq)
            if du > d.get(u, INF):
                continue
            for v, w in adj[u]:
                if du + w < d.get(v, INF):
                    d[v] = du + w; heapq.heappush(pq, (du + w, v))
        out[c] = min(2 * PI, d.get(t, INF))
    return out


def angle_bigM(sysd: System, lines: List[Line], sc: Scenario) -> Dict[int, float]:
    """M por corredor sobre la red existente disponible en el escenario."""
    edges = [(ln.i, ln.j, ln.fmax / ln.b) for ln in lines if ln.existing and available(ln, sc)]
    return max_angle_gap(sysd.buses, edges, [(i, j) for i, j, *_r in sysd.corridors])


def shed_cost(sysd: System, bus: int) -> float:
    return sysd.shed_factor * sysd.dems[bus][1][0]


def plan_from_x(sysd: System, lines: List[Line], xval: Dict[int, float]) -> Dict[Tuple[int, int], int]:
    plan = {}
    for ln in lines:
        if not ln.existing and xval.get(ln.idx, 0.0) > 0.5:
            plan[(ln.i, ln.j)] = plan.get((ln.i, ln.j), 0) + 1
    return dict(sorted(plan.items()))


def plan_cost(sysd: System, plan: Dict[Tuple[int, int], int]) -> float:
    cost = {(i, j): c * 1e3 for (i, j, _x, _cap, c, _n) in sysd.corridors}
    return sum(cost[k] * n for k, n in plan.items())


def plan_str(plan) -> str:
    return ", ".join(f"{i}-{j}" + (f" ({n})" if n > 1 else "") for (i, j), n in plan.items()) or "(ninguna)"


# ------------------------------------------------------------------ bloques del modelo
def add_investment(m: Model, sysd: System, lines: List[Line], fixed_plan=None, budget=True):
    """Variables binarias x_k (solo candidatas), presupuesto (2) y ruptura de simetria."""
    x = {}
    for ln in lines:
        if not ln.existing:
            x[ln.idx] = m.var(0, 1, integer=True, name=f"x[{ln.i}-{ln.j}#{ln.copy}]")
    if budget and sysd.budget is not None:
        m.con([(x[ln.idx], ln.cost) for ln in lines if not ln.existing], hi=sysd.budget * 1e3)
    # lineas identicas en un corredor: construir en orden (elimina soluciones simetricas)
    bycorr = {}
    for ln in lines:
        if not ln.existing:
            bycorr.setdefault(ln.corridor, []).append(ln)
    for lst in bycorr.values():
        for a, b in zip(lst[:-1], lst[1:]):
            m.con([(x[a.idx], 1.0), (x[b.idx], -1.0)], lo=0.0)
    if fixed_plan is not None:
        for (c, lst) in bycorr.items():
            i, j = lst[0].i, lst[0].j
            n = fixed_plan.get((i, j), 0)
            for k, ln in enumerate(lst):
                m.lb[x[ln.idx]] = m.ub[x[ln.idx]] = 1.0 if k < n else 0.0
    return x


def add_primal(m: Model, sysd: System, lines: List[Line], sc: Scenario, x: Dict[int, int],
               obj_weight: float = 0.0, shed_only: bool = False):
    """Restricciones primales (6), (40)-(41), (10)-(19) del despeje de mercado del escenario.
    Devuelve los indices de variables y la expresion del bienestar social declarado (5)."""
    P = dict(g={}, d={}, r={}, f={}, th={})
    sw = []                                   # lista (var, coef) del bienestar social
    for bus, (sizes, prices) in sysd.gens.items():
        for b_, (s, p) in enumerate(zip(sizes, prices)):
            v = m.var(0, s * sc.gf(bus)); P["g"][(bus, b_)] = v; sw.append((v, -p))
    for bus, (sizes, prices) in sysd.dems.items():
        for h, (s, p) in enumerate(zip(sizes, prices)):
            v = m.var(0, s * sc.f(bus)); P["d"][(bus, h)] = v; sw.append((v, p))
        dtot = sum(sizes) * sc.f(bus)
        v = m.var(0, dtot); P["r"][bus] = v; sw.append((v, -shed_cost(sysd, bus)))
        # (13) consumo minimo
        m.con([(P["d"][(bus, h)], 1.0) for h in range(len(sizes))], lo=sysd.dmin_frac * dtot)
    for bus in sysd.buses:
        P["th"][bus] = m.var(0, 0) if bus == sysd.ref_bus else m.var(-PI, PI)
    M = angle_bigM(sysd, lines, sc)
    for ln in lines:
        if not available(ln, sc):
            continue
        if ln.existing:
            f = m.var(-ln.fmax, ln.fmax)
            m.con([(f, 1.0), (P["th"][ln.i], -ln.b), (P["th"][ln.j], ln.b)], lo=0.0, hi=0.0)
        else:
            f = m.var(-ln.fmax, ln.fmax)
            xk = x[ln.idx]
            m.con([(f, 1.0), (xk, -ln.fmax)], hi=0.0)                  # (40)
            m.con([(f, 1.0), (xk, ln.fmax)], lo=0.0)
            Mk = M[ln.corridor]                                        # (41)
            m.con([(f, 1.0 / ln.b), (P["th"][ln.i], -1.0), (P["th"][ln.j], 1.0), (xk, Mk)], hi=Mk)
            m.con([(f, 1.0 / ln.b), (P["th"][ln.i], -1.0), (P["th"][ln.j], 1.0), (xk, -Mk)], lo=-Mk)
        P["f"][ln.idx] = f
    # (6) balance nodal
    P["bal"] = {}
    for bus in sysd.buses:
        t = []
        if bus in sysd.gens:
            t += [(P["g"][(bus, b_)], 1.0) for b_ in range(len(sysd.gens[bus][0]))]
        if bus in sysd.dems:
            t += [(P["d"][(bus, h)], -1.0) for h in range(len(sysd.dems[bus][0]))]
            t.append((P["r"][bus], 1.0))
        for ln in lines:
            if ln.idx in P["f"]:
                if ln.i == bus:
                    t.append((P["f"][ln.idx], -1.0))
                elif ln.j == bus:
                    t.append((P["f"][ln.idx], 1.0))
        P["bal"][bus] = m.con(t, lo=0.0, hi=0.0)
    if obj_weight:
        for v, cf in sw:
            if shed_only and v not in P["r"].values():
                continue
            m.add_obj(v, obj_weight * cf)
    P["sw"] = sw
    return P


def add_dual(m: Model, sysd: System, lines: List[Line], sc: Scenario, x: Dict[int, int], P,
             gamma_max: float):
    """Restricciones duales (22)-(34) con la linealizacion (42)-(45) e igualdad de dualidad
    fuerte (35) del problema de nivel inferior del escenario."""
    lam = {bus: m.var(-INF, INF) for bus in sysd.buses}
    dual_obj = []
    # (22) generadores
    for (bus, b_), g in P["g"].items():
        phi_g = m.var(0, INF)
        m.con([(lam[bus], 1.0), (phi_g, 1.0)], lo=-sysd.gens[bus][1][b_])
        dual_obj.append((phi_g, m.ub[g]))
    # (23)-(24) demandas y racionamiento
    for bus, (sizes, prices) in sysd.dems.items():
        dtot = sum(sizes) * sc.f(bus)
        rho = m.var(-INF, 0)
        dual_obj.append((rho, sysd.dmin_frac * dtot))
        for h, p in enumerate(prices):
            beta = m.var(0, INF)
            m.con([(lam[bus], -1.0), (beta, 1.0), (rho, 1.0)], lo=p)
            dual_obj.append((beta, sizes[h] * sc.f(bus)))
        alpha = m.var(0, INF)
        m.con([(lam[bus], 1.0), (alpha, 1.0)], lo=-shed_cost(sysd, bus))
        dual_obj.append((alpha, dtot))
    # (25) flujos y terminos b_k x_k phi_k de (26)-(27)
    theta_terms = {bus: [] for bus in sysd.buses}
    for ln in lines:
        if ln.idx not in P["f"]:
            continue
        phi = m.var(-gamma_max, gamma_max)
        pmax = m.var(0, INF); pmin = m.var(-INF, 0)
        m.con([(lam[ln.i], -1.0), (lam[ln.j], 1.0), (phi, 1.0), (pmax, 1.0), (pmin, 1.0)], lo=0, hi=0)
        dual_obj += [(pmax, ln.fmax), (pmin, -ln.fmax)]
        if ln.existing:
            eff = [(phi, 1.0)]                               # x_k = 1
        else:
            xk = x[ln.idx]
            pneg = m.var(-gamma_max, gamma_max)              # phi^-_k
            # (44)  -x G <= phi - phi^- <= x G
            m.con([(phi, 1.0), (pneg, -1.0), (xk, -gamma_max)], hi=0.0)
            m.con([(phi, 1.0), (pneg, -1.0), (xk, gamma_max)], lo=0.0)
            # (45)  -(1-x) G <= phi^- <= (1-x) G
            m.con([(pneg, 1.0), (xk, gamma_max)], hi=gamma_max)
            m.con([(pneg, 1.0), (xk, -gamma_max)], lo=-gamma_max)
            eff = [(phi, 1.0), (pneg, -1.0)]                 # = x_k phi_k
        for v, cf in eff:
            theta_terms[ln.i].append((v, -ln.b * cf))
            theta_terms[ln.j].append((v, ln.b * cf))
    # (42)-(43)
    for bus in sysd.buses:
        if bus == sysd.ref_bus:
            chi = m.var(-INF, INF)
            m.con(theta_terms[bus] + [(chi, 1.0)], lo=0, hi=0)
        else:
            xmax = m.var(0, INF); xmin = m.var(-INF, 0)
            m.con(theta_terms[bus] + [(xmax, 1.0), (xmin, 1.0)], lo=0, hi=0)
            dual_obj += [(xmax, PI), (xmin, -PI)]
    # (35) dualidad fuerte: bienestar primal = objetivo dual
    m.con(P["sw"] + [(v, -cf) for v, cf in dual_obj], lo=0.0, hi=0.0)
    return lam


# ------------------------------------------------------------------ modelos completos
@dataclass
class Result:
    status: str
    plan: Dict[Tuple[int, int], int]
    investment: float            # EUR (total, no anualizado)
    objective: float             # EUR/ano
    sw_avg: float                # bienestar social medio anual (EUR/ano)
    sw: List[float]              # por escenario (EUR/ano)
    shed: List[float]            # MW por escenario
    cpu: float
    gap: float
    nvars: int = 0
    ncons: int = 0
    nbin: int = 0


def _collect(m, res, sysd, lines, scen, x, prim) -> Result:
    if res.x is None:
        return Result(res.message, {}, math.nan, math.nan, math.nan, [], [], res.cpu, math.nan,
                      len(m.lb), m.nrow, sum(m.integ))
    X = res.x
    plan = plan_from_x(sysd, lines, {k: X[v] for k, v in x.items()})
    sw = [sysd.sigma * sum(X[v] * cf for v, cf in P["sw"]) for P in prim]
    shed = [sum(X[v] for v in P["r"].values()) for P in prim]
    sw_avg = sum(s.weight * w for s, w in zip(scen, sw))
    gap = getattr(res, "mip_gap", 0.0) or 0.0
    return Result("optimo" if res.status == 0 else res.message, plan, plan_cost(sysd, plan),
                  res.fun, sw_avg, sw, shed, res.cpu, gap, len(m.lb), m.nrow, sum(m.integ))


def solve_mpec(sysd: System, scen: List[Scenario], gamma_max: float = 1000.0, objective="welfare",
               fixed_plan=None, time_limit=None, mip_gap=1e-6, verbose=False,
               risk: Optional[dict] = None) -> Result:
    """Problema bilevel de Garces como MILP de un nivel (MPEC por dualidad fuerte).
    objective = "welfare": funcion objetivo (1);  "shedding": objetivo alternativo (20).
    risk: termino CVaR opcional en el nivel superior (ver add_cvar)."""
    lines = build_lines(sysd)
    m = Model()
    x = add_investment(m, sysd, lines, fixed_plan)
    for ln in lines:
        if not ln.existing:
            m.add_obj(x[ln.idx], -sysd.crf * ln.cost)
    prim = []
    for sc in scen:
        P = add_primal(m, sysd, lines, sc, x, obj_weight=_exp_weight(risk) * sysd.sigma * sc.weight,
                       shed_only=(objective == "shedding"))
        add_dual(m, sysd, lines, sc, x, P, gamma_max)
        prim.append(P)
    add_cvar(m, sysd, scen, prim, risk)
    res = m.solve(True, time_limit, mip_gap, verbose)
    return _collect(m, res, sysd, lines, scen, x, prim)


def solve_single_level(sysd: System, scen: List[Scenario], fixed_plan=None, time_limit=None,
                       mip_gap=1e-6, verbose=False, risk: Optional[dict] = None) -> Result:
    """Equivalente de un solo nivel: (1)-(4) y (6)-(19) sin el operador arg max (5).

    risk = dict(beta, alpha, groups): objetivo con aversion al riesgo tipo Heydari y Barforoushi,
        (1-beta) E[BS] + beta CVaR_alpha[BS] - inversion,
    donde groups[s] indica a que realizacion anual pertenece cada problema de nivel inferior.
    El objetivo sigue siendo no decreciente en cada bienestar, asi que la equivalencia se mantiene."""
    lines = build_lines(sysd)
    m = Model()
    x = add_investment(m, sysd, lines, fixed_plan)
    for ln in lines:
        if not ln.existing:
            m.add_obj(x[ln.idx], -sysd.crf * ln.cost)
    prim = [add_primal(m, sysd, lines, sc, x, obj_weight=_exp_weight(risk) * sysd.sigma * sc.weight)
            for sc in scen]
    add_cvar(m, sysd, scen, prim, risk)
    res = m.solve(True, time_limit, mip_gap, verbose)
    return _collect(m, res, sysd, lines, scen, x, prim)


def _exp_weight(risk) -> float:
    return 1.0 - risk["beta"] if risk and risk.get("measure", "welfare") == "welfare" else 1.0


def add_cvar(m: Model, sysd: System, scen: List[Scenario], prim, risk: Optional[dict]):
    """Termino de riesgo del nivel superior (formulacion lineal de Rockafellar-Uryasev).
    measure = "welfare":  + beta CVaR_alpha[BS_g]            (cola de menor bienestar anual)
    measure = "shed":     - beta CVaR_alpha[costo de racionamiento anual_g]
    groups[s] agrupa los problemas de nivel inferior en realizaciones anuales g."""
    if not risk or risk["beta"] <= 0:
        return
    beta, alpha = risk["beta"], risk["alpha"]
    welfare = risk.get("measure", "welfare") == "welfare"
    zeta = m.var(-INF, INF, obj=beta if welfare else -beta)            # VaR
    for g in sorted(set(risk["groups"])):
        members = [k for k, gg in enumerate(risk["groups"]) if gg == g]
        pg = sum(scen[k].weight for k in members)
        eta = m.var(0, INF, obj=-beta * pg / (1 - alpha))
        terms = [(eta, 1.0), (zeta, -1.0 if welfare else 1.0)]
        for k in members:
            w = sysd.sigma * scen[k].weight / pg
            if welfare:                                     # eta_g >= zeta - BS_g
                terms += [(v, w * cf) for v, cf in prim[k]["sw"]]
            else:                                           # eta_g >= C_g - zeta
                terms += [(r, -w * shed_cost(sysd, bus)) for bus, r in prim[k]["r"].items()]
        m.con(terms, lo=0.0)


def solve_costmin(sysd: System, sc: Scenario, exclude: Optional[List[Dict]] = None,
                  time_limit=None, mip_gap=1e-6) -> Result:
    """Minimizacion de costo de inversion anualizado + costo anual de racionamiento, sujeto a
    (3)-(4) y (6)-(19) para un unico escenario (sin restriccion de presupuesto)."""
    lines = build_lines(sysd)
    m = Model()
    x = add_investment(m, sysd, lines, budget=False)
    for ln in lines:
        if not ln.existing:
            m.add_obj(x[ln.idx], sysd.crf * ln.cost)
    P = add_primal(m, sysd, lines, sc, x)
    for bus, r in P["r"].items():
        m.add_obj(r, sysd.sigma * shed_cost(sysd, bus))
    for plan in (exclude or []):                      # cortes "no-good" para enumerar empates
        ones, zeros = [], []
        bycorr = {}
        for ln in lines:
            if not ln.existing:
                bycorr.setdefault((ln.i, ln.j), []).append(ln)
        for key, lst in bycorr.items():
            n = plan.get(key, 0)
            for k, ln in enumerate(lst):
                (ones if k < n else zeros).append(x[ln.idx])
        m.con([(v, -1.0) for v in ones] + [(v, 1.0) for v in zeros], lo=1.0 - len(ones))
    res = m.solve(False, time_limit, mip_gap)
    one = Scenario(1.0, sc.factor, sc.outage, sc.name, sc.gen_factor)
    return _collect(m, res, sysd, lines, [one], x, [P])


# ------------------------------------------------------------------ despeje de mercado (LP)
@dataclass
class Market:
    sw: float            # EUR/h
    shed: float          # MW
    served: float        # MW
    gen: float           # MW
    lmp: Dict[int, float]
    shed_bus: Dict[int, float]
    flows: Dict[Tuple[int, int], float]
    ok: bool = True
    gen_bus: Optional[Dict[int, float]] = None


def clear_market(sysd: System, plan: Dict[Tuple[int, int], int], sc: Scenario) -> Market:
    """Despeje de mercado (5)-(19) para un plan de expansion fijo: LP resuelto con HiGHS."""
    lines = build_lines(sysd)
    m = Model()
    x = add_investment(m, sysd, lines, fixed_plan=plan, budget=False)
    P = add_primal(m, sysd, lines, sc, x, obj_weight=1.0)
    res, pos = m.solve_lp()
    if res.status != 0:
        return Market(math.nan, math.nan, math.nan, math.nan, {}, {}, {}, ok=False)
    X = res.x
    # precio nodal = costo marginal de servir 1 MW adicional en la barra
    lmp = {bus: float(res.eqlin.marginals[pos[P["bal"][bus]]]) for bus in sysd.buses}
    flows = {}
    for ln in lines:
        if ln.idx in P["f"]:
            flows[(ln.i, ln.j)] = flows.get((ln.i, ln.j), 0.0) + X[P["f"][ln.idx]]
    shed_bus = {b: X[v] for b, v in P["r"].items()}
    gen_bus = {}
    for (bus, _b), v in P["g"].items():
        gen_bus[bus] = gen_bus.get(bus, 0.0) + X[v]
    return Market(gen_bus=gen_bus, sw=-res.fun, shed=sum(shed_bus.values()),
                  served=sum(X[v] for v in P["d"].values()) - sum(shed_bus.values()),
                  gen=sum(X[v] for v in P["g"].values()), lmp=lmp, shed_bus=shed_bus, flows=flows)


def evaluate_plan(sysd: System, plan, scen: List[Scenario]):
    """Bienestar social medio anual (EUR/ano) y racionamiento esperado (MW) de un plan."""
    mk = [clear_market(sysd, plan, s) for s in scen]
    sw = [sysd.sigma * k.sw for k in mk]
    return dict(sw_avg=sum(s.weight * w for s, w in zip(scen, sw)), sw=sw,
                shed=[k.shed for k in mk], markets=mk, investment=plan_cost(sysd, plan))
