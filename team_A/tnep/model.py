"""Modelo binivel de TNEP en ambiente de mercado (Garces, Conejo,
Garcia-Bertrand y Romero, 2009), reformulado como MILP mediante:

  * restricciones primales de cada problema de nivel inferior (6)-(19),
  * restricciones duales (22)-(34),
  * condicion de dualidad fuerte (35),
  * linealizacion disyuntiva (40)-(45).

Modos de construccion:
  'bilevel'  -> formulacion completa (36)-(45) del articulo.
  'single'   -> equivalente de un nivel (solo primal). Como el objetivo del
                nivel superior contiene el bienestar social de cada escenario
                con peso positivo, ambos objetivos estan alineados (Sec. II-B)
                y este modelo debe dar el mismo plan; sirve de verificacion.
  'costmin'  -> enfoque clasico de minimo costo (inversion + racionamiento).

Unidades: potencias en MW, precios en EUR/MWh, susceptancias en MW/rad
(b = base_mva / x_pu), angulos en rad, inversion en EUR.
"""
import math
from dataclasses import dataclass, field

import pyomo.environ as pyo


# ---------------------------------------------------------------------------
# Preprocesamiento de datos
# ---------------------------------------------------------------------------
@dataclass
class System:
    buses: list
    slack: int
    lines: dict            # k -> dict(o, r, b, fmax, cost, existing, corridor)
    corridor_lines: dict   # corridor -> [k...]
    gblocks: dict          # (i, b) -> dict(bus, size, price)
    dblocks: dict          # (j, h) -> dict(bus, size, price)
    demands: dict          # j -> dict(bus, cU)
    scen: dict             # w -> dict(weight, factor{bus}, out set(k))
    sigma: float
    crf: float
    budget: float
    dmin_frac: float
    extra: dict = field(default_factory=dict)

    def gmax(self, i, b, w):
        """tamano del bloque b del generador i en el escenario w (disponibilidad
        por escenario, p. ej. eolica: gen_factor = {i: fraccion disponible})"""
        return self.gblocks[(i, b)]["size"] * self.scen[w]["gen_factor"].get(i, 1.0)

    def dmax_jh(self, j, h, w):
        bus = self.dblocks[(j, h)]["bus"]
        return self.dblocks[(j, h)]["size"] * self.scen[w]["factor"].get(bus, 1.0)

    def dmax_j(self, j, w):
        return sum(self.dmax_jh(jj, h, w) for (jj, h) in self.dblocks if jj == j)

    def dmin_j(self, j, w):
        return self.dmin_frac * self.dmax_j(j, w)


def build_system(data, scenarios=None):
    """Expande corredores en lineas individuales (existentes + candidatas)."""
    lines, corridor_lines = {}, {}
    k = 0
    for c, (o, r, xpu, cap, cost, n0) in enumerate(data["corridors"]):
        corridor_lines[(o, r)] = []
        # max_new_per_corridor (opcional): lineas nuevas permitidas, ademas de las
        # existentes (convencion del caso clasico de Garver); si no, el total es
        # max_per_corridor (convencion de Garces et al.)
        n_cand = data.get("max_new_per_corridor", data["max_per_corridor"] - n0)
        for n in range(n0 + n_cand):
            k += 1
            lines[k] = dict(o=o, r=r, b=data["base_mva"] / xpu, fmax=cap,
                            cost=cost * data["cost_unit"], existing=(n < n0),
                            corridor=(o, r), idx=n)
            corridor_lines[(o, r)].append(k)

    gblocks = {}
    for i, (bus, blocks) in enumerate(data["generators"], start=1):
        for b, (size, price) in enumerate(blocks, start=1):
            gblocks[(i, b)] = dict(bus=bus, size=size, price=price)

    dblocks, demands = {}, {}
    for j, (bus, blocks) in enumerate(data["demands"], start=1):
        demands[j] = dict(bus=bus, cU=data["shed_mult"] * blocks[0][1])
        for h, (size, price) in enumerate(blocks, start=1):
            dblocks[(j, h)] = dict(bus=bus, size=size, price=price)

    scen_list = scenarios if scenarios is not None else data["scenarios"]
    scen = {}
    for w, sc in enumerate(scen_list, start=1):
        # escenario = (peso, factores de demanda por barra, corredores fuera
        #              [, factores de disponibilidad por generador])
        wt, fac, out = sc[0], sc[1], sc[2]
        gfac = sc[3] if len(sc) > 3 else {}
        # 'out' contiene corredores (o, r): sale de servicio UNA linea existente
        out_k = set()
        for (o, r) in out:
            ex = [kk for kk in corridor_lines[(o, r)] if lines[kk]["existing"]]
            out_k.add(ex[0])
        scen[w] = dict(weight=wt, factor=fac, out=out_k, gen_factor=gfac)

    return System(buses=data["buses"], slack=data["slack"], lines=lines,
                  corridor_lines=corridor_lines, gblocks=gblocks,
                  dblocks=dblocks, demands=demands, scen=scen,
                  sigma=data["sigma"], crf=data["crf"], budget=data["budget"],
                  dmin_frac=data["dmin_frac"])


# ---------------------------------------------------------------------------
# Construccion del modelo
# ---------------------------------------------------------------------------
def build_model(S: System, mode="bilevel", fixed_x=None, Gamma=None, M=None,
                symmetry=True):
    """fixed_x: dict k->0/1 para fijar la inversion (evaluacion de planes)."""
    m = pyo.ConcreteModel()
    L = S.lines
    W = list(S.scen)
    cand = [k for k in L if not L[k]["existing"]]
    N = S.buses
    nonslack = [s for s in N if s != S.slack]

    # lineas activas por escenario (excluye contingencias)
    act = {w: [k for k in L if k not in S.scen[w]["out"]] for w in W}
    KW = [(k, w) for w in W for k in act[w]]
    KcW = [(k, w) for (k, w) in KW if not L[k]["existing"]]

    GB = list(S.gblocks)
    DB = list(S.dblocks)
    J = list(S.demands)

    if M is None:          # disyuntiva de angulo: |theta_o - theta_r| <= 2*pi
        M = 2 * math.pi * 1.001
    if Gamma is None:      # cota de |phi_k| (EUR/MWh)
        Gamma = 2 * max(d["cU"] for d in S.demands.values())

    # ---------------- variables del nivel superior ----------------
    m.x = pyo.Var(cand, domain=pyo.Binary)
    if fixed_x is not None:
        for k in cand:
            m.x[k].fix(fixed_x.get(k, 0))

    def xk(k):
        return 1 if L[k]["existing"] else m.x[k]

    # ---------------- variables primales ----------------
    m.g = pyo.Var(GB, W, domain=pyo.NonNegativeReals)
    m.d = pyo.Var(DB, W, domain=pyo.NonNegativeReals)
    m.r = pyo.Var(J, W, domain=pyo.NonNegativeReals)
    m.f = pyo.Var(KW, domain=pyo.Reals)
    m.th = pyo.Var(N, W, domain=pyo.Reals)

    # ---------------- nivel superior (2)-(4) ----------------
    inv = sum(L[k]["cost"] * m.x[k] for k in cand)
    m.budget = pyo.Constraint(expr=inv <= S.budget)
    if symmetry:   # x_{k,n+1} <= x_{k,n} en el mismo corredor
        m.sym = pyo.ConstraintList()
        for c, ks in S.corridor_lines.items():
            cks = [k for k in ks if not L[k]["existing"]]
            for a, b in zip(cks[:-1], cks[1:]):
                m.sym.add(m.x[b] <= m.x[a])

    def SW(w):  # bienestar social declarado por hora, escenario w (5)
        return (sum(S.dblocks[q]["price"] * m.d[q, w] for q in DB)
                - sum(S.gblocks[q]["price"] * m.g[q, w] for q in GB)
                - sum(S.demands[j]["cU"] * m.r[j, w] for j in J))
    m.SW = SW

    # ---------------- restricciones primales (6)-(19) ----------------
    m.bal = pyo.Constraint(N, W, rule=lambda m, s, w: (
        sum(m.g[q, w] for q in GB if S.gblocks[q]["bus"] == s)
        - sum(m.f[k, w] for k in act[w] if L[k]["o"] == s)
        + sum(m.f[k, w] for k in act[w] if L[k]["r"] == s)
        + sum(m.r[j, w] for j in J if S.demands[j]["bus"] == s)
        - sum(m.d[q, w] for q in DB if S.dblocks[q]["bus"] == s) == 0))

    m.flow = pyo.ConstraintList()
    for (k, w) in KW:
        lk = L[k]
        dth = m.th[lk["o"], w] - m.th[lk["r"], w]
        if lk["existing"]:                                    # (7)
            m.flow.add(m.f[k, w] == lk["b"] * dth)
        else:                                                 # (40)-(41)
            m.flow.add(m.f[k, w] <= lk["fmax"] * m.x[k])
            m.flow.add(m.f[k, w] >= -lk["fmax"] * m.x[k])
            m.flow.add(m.f[k, w] / lk["b"] - dth <= (1 - m.x[k]) * M)
            m.flow.add(m.f[k, w] / lk["b"] - dth >= -(1 - m.x[k]) * M)
    m.fmaxc = pyo.Constraint(KW, rule=lambda m, k, w: m.f[k, w] <= L[k]["fmax"])   # (8)
    m.fminc = pyo.Constraint(KW, rule=lambda m, k, w: m.f[k, w] >= -L[k]["fmax"])  # (9)
    m.gmaxc = pyo.Constraint(GB, W, rule=lambda m, i, b, w:
                             m.g[(i, b), w] <= S.gmax(i, b, w))                    # (10)
    m.dmaxc = pyo.Constraint(DB, W, rule=lambda m, j, h, w:
                             m.d[(j, h), w] <= S.dmax_jh(j, h, w))                 # (11)
    m.rmaxc = pyo.Constraint(J, W, rule=lambda m, j, w: m.r[j, w] <= S.dmax_j(j, w))  # (12)
    m.dminc = pyo.Constraint(J, W, rule=lambda m, j, w:
                             sum(m.d[q, w] for q in DB if q[0] == j) >= S.dmin_j(j, w))  # (13)
    m.thmax = pyo.Constraint(nonslack, W, rule=lambda m, s, w: m.th[s, w] <= math.pi)   # (14)
    m.thmin = pyo.Constraint(nonslack, W, rule=lambda m, s, w: m.th[s, w] >= -math.pi)  # (15)
    m.thref = pyo.Constraint(W, rule=lambda m, w: m.th[S.slack, w] == 0)                # (16)

    # ---------------- objetivo ----------------
    if mode in ("bilevel", "single"):
        m.obj = pyo.Objective(
            expr=S.sigma * sum(S.scen[w]["weight"] * SW(w) for w in W) - S.crf * inv,
            sense=pyo.maximize)
    elif mode == "central":
        # Modelo clasico centralizado (Garver, 1970; tesis sec. 6.1): demanda fija
        # igual a la oferta total de compra, sin racionamiento, minima inversion.
        for q in DB:
            for w in W:
                m.d[q, w].fix(S.dmax_jh(*q, w))
        for j in J:
            for w in W:
                m.r[j, w].fix(0)
        m.obj = pyo.Objective(expr=inv, sense=pyo.minimize)
    elif mode == "costmin":
        m.obj = pyo.Objective(
            expr=S.crf * inv + S.sigma * sum(
                S.scen[w]["weight"] * sum(S.demands[j]["cU"] * m.r[j, w] for j in J)
                for w in W),
            sense=pyo.minimize)
    else:
        raise ValueError(mode)

    if mode != "bilevel":
        return m

    # ---------------- variables duales (21)-(34) ----------------
    m.lam = pyo.Var(N, W, domain=pyo.Reals)
    m.phi = pyo.Var(KW, domain=pyo.Reals)
    m.phit = pyo.Var(KcW, domain=pyo.Reals)            # phi tilde, linealizacion
    m.phimax = pyo.Var(KW, domain=pyo.NonNegativeReals)
    m.phimin = pyo.Var(KW, domain=pyo.NonPositiveReals)
    m.vphi = pyo.Var(GB, W, domain=pyo.NonNegativeReals)   # varphi^max
    m.beta = pyo.Var(DB, W, domain=pyo.NonNegativeReals)
    m.alpha = pyo.Var(J, W, domain=pyo.NonNegativeReals)
    m.rho = pyo.Var(J, W, domain=pyo.NonPositiveReals)
    m.ximax = pyo.Var(nonslack, W, domain=pyo.NonNegativeReals)
    m.ximin = pyo.Var(nonslack, W, domain=pyo.NonPositiveReals)
    m.chi = pyo.Var(W, domain=pyo.Reals)

    def bphi(k, w):  # b_k * x_k * phi_k  linealizado
        if L[k]["existing"]:
            return L[k]["b"] * m.phi[k, w]
        return L[k]["b"] * (m.phi[k, w] - m.phit[k, w])

    # (22)-(25)
    m.d22 = pyo.Constraint(GB, W, rule=lambda m, i, b, w:
                           m.lam[S.gblocks[(i, b)]["bus"], w] + m.vphi[(i, b), w]
                           >= -S.gblocks[(i, b)]["price"])
    m.d23 = pyo.Constraint(DB, W, rule=lambda m, j, h, w:
                           -m.lam[S.dblocks[(j, h)]["bus"], w] + m.beta[(j, h), w]
                           + m.rho[j, w] >= S.dblocks[(j, h)]["price"])
    m.d24 = pyo.Constraint(J, W, rule=lambda m, j, w:
                           m.lam[S.demands[j]["bus"], w] + m.alpha[j, w]
                           >= -S.demands[j]["cU"])
    m.d25 = pyo.Constraint(KW, rule=lambda m, k, w:
                           -m.lam[L[k]["o"], w] + m.lam[L[k]["r"], w] + m.phi[k, w]
                           + m.phimax[k, w] + m.phimin[k, w] == 0)

    # (42)-(43): estacionariedad respecto a theta
    def d42(m, s, w):
        e = (-sum(bphi(k, w) for k in act[w] if L[k]["o"] == s)
             + sum(bphi(k, w) for k in act[w] if L[k]["r"] == s))
        if s == S.slack:
            return e + m.chi[w] == 0
        return e + m.ximax[s, w] + m.ximin[s, w] == 0
    m.d42 = pyo.Constraint(N, W, rule=d42)

    # (44)-(45)
    m.lin = pyo.ConstraintList()
    for (k, w) in KcW:
        m.lin.add(m.phi[k, w] - m.phit[k, w] <= m.x[k] * Gamma)
        m.lin.add(m.phi[k, w] - m.phit[k, w] >= -m.x[k] * Gamma)
        m.lin.add(m.phit[k, w] <= (1 - m.x[k]) * Gamma)
        m.lin.add(m.phit[k, w] >= -(1 - m.x[k]) * Gamma)

    # (35) dualidad fuerte
    def dual_obj(w):
        return (sum((m.phimax[k, w] - m.phimin[k, w]) * L[k]["fmax"] for k in act[w])
                + sum(m.vphi[q, w] * S.gmax(*q, w) for q in GB)
                + sum(m.beta[q, w] * S.dmax_jh(*q, w) for q in DB)
                + sum(m.alpha[j, w] * S.dmax_j(j, w) + m.rho[j, w] * S.dmin_j(j, w)
                      for j in J)
                + math.pi * sum(m.ximax[s, w] - m.ximin[s, w] for s in nonslack))
    m.dual_obj = dual_obj
    m.sd = pyo.Constraint(W, rule=lambda m, w: SW(w) == dual_obj(w))
    return m


# ---------------------------------------------------------------------------
# Solucion y reporte
# ---------------------------------------------------------------------------
DEFAULT_SOLVER = "appsi_highs"


def solve(m, solver=None, tee=False, time_limit=None, mip_gap=1e-6):
    """solver: 'gurobi' (requiere licencia, p. ej. academica) o 'appsi_highs'."""
    solver = solver or DEFAULT_SOLVER
    if solver in ("gurobi", "gurobi_persistent", "gurobi_direct"):
        opt = pyo.SolverFactory("gurobi_direct" if solver == "gurobi" else solver)
        if not opt.available(exception_flag=False):
            raise RuntimeError("Gurobi no esta disponible: instale gurobipy y active la licencia "
                               "(pip install gurobipy; grbgetkey <clave>).")
        opt.options["MIPGap"] = mip_gap
        # las restricciones big-M (41), (44)-(45) amplifican cualquier valor fraccionario
        # de x: se exige integralidad estricta
        opt.options["IntFeasTol"] = 1e-9
        if time_limit:
            opt.options["TimeLimit"] = time_limit
        try:
            res = opt.solve(m, tee=tee, load_solutions=True)
        except Exception as e:
            if "size-limited" in str(e) or "too large" in str(e).lower():
                raise RuntimeError(
                    "Gurobi esta usando la licencia restringida (maximo 2000 variables) y este "
                    "modelo no cabe. Active la licencia academica (grbgetkey <clave>, conectado a "
                    "la red de la universidad) y compruebe con: "
                    "python -c \"import gurobipy as gp; gp.Model()\"") from e
            raise
        tc = res.solver.termination_condition
        TC = pyo.TerminationCondition
        if tc in (TC.infeasible, TC.infeasibleOrUnbounded, TC.unbounded):
            raise RuntimeError(f"Gurobi: el modelo no tiene solucion optima ({tc}).")
        if hasattr(m, "x") and any(v.value is None for v in m.x.values() if not v.fixed):
            raise RuntimeError(f"Gurobi termino sin solucion factible ({tc}); "
                               "aumente el limite de tiempo.")
        return res
    opt = pyo.SolverFactory(solver)
    opt.highs_options["mip_rel_gap"] = mip_gap
    if time_limit:
        opt.config.time_limit = time_limit
    return opt.solve(m, tee=tee, load_solutions=True)


def plan_of(S, m):
    """Retorna {corredor: numero de lineas nuevas} y costo total (EUR)."""
    plan, cost = {}, 0.0
    for k, lk in S.lines.items():
        if not lk["existing"] and pyo.value(m.x[k]) > 0.5:
            plan[lk["corridor"]] = plan.get(lk["corridor"], 0) + 1
            cost += lk["cost"]
    return plan, cost


def plan_to_x(S, plan):
    """Convierte {corredor: n} en {k: 0/1}."""
    x = {}
    for c, ks in S.corridor_lines.items():
        cks = [k for k in ks if not S.lines[k]["existing"]]
        n = plan.get(c, 0)
        for i, k in enumerate(cks):
            x[k] = 1 if i < n else 0
    return x


def plan_str(plan):
    return ", ".join(f"{o}-{r}" + (f" ({n})" if n > 1 else "")
                     for (o, r), n in sorted(plan.items()))


def evaluate_plan(S, plan):
    """Despacho de mercado (LP) con el plan fijo. Retorna bienestar por
    escenario [EUR/ano], promedio ponderado, precios nodales y racionamiento."""
    m = build_model(S, mode="single", fixed_x=plan_to_x(S, plan))
    m.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)
    # se resuelve como LP (x fijas) para obtener duales
    for v in m.x.values():
        v.domain = pyo.Reals
    opt = pyo.SolverFactory("appsi_highs")
    opt.solve(m)
    out = {}
    for w in S.scen:
        sw = pyo.value(m.SW(w)) * S.sigma
        lam = {s: -m.dual[m.bal[s, w]] / S.sigma / S.scen[w]["weight"]
               for s in S.buses}
        shed = sum(pyo.value(m.r[j, w]) for j in S.demands)
        out[w] = dict(SW=sw, lam=lam, shed=shed)
    avg = sum(S.scen[w]["weight"] * out[w]["SW"] for w in S.scen)
    return avg, out
