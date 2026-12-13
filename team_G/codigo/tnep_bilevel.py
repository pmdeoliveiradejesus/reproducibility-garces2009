"""
tnep_bilevel.py — TNEP bilevel de Garcés, Conejo, García-Bertrand y Romero (2009)
==================================================================================
Nivel superior (planificador):
    max  σ Σ_w δ(w) SW(w)  −  Σ_k c_k x_k                                  (1)
    s.a. Σ_k c_k x_k ≤ c_max (2),  x_k = 1 existentes (3),  x_k ∈ {0,1} (4)
Nivel inferior (un despacho de mercado por escenario w):
    SW(w) = max Σ λD d − Σ λG g − Σ cU r                                     (5)
    s.a. balance nodal (6), flujo DC f = B x Δθ (7), límites (8)-(19)

Reformulación (Sección II-C/D del paper): cada nivel inferior es un LP, así que
se reemplaza por sus restricciones primales + duales + igualdad de dualidad fuerte.
Los productos x_k·Δθ (7) y x_k·φ_k (26)-(27) se linealizan con big-M:
    (40)-(41) con M      y     (42)-(45) con Γ.
El resultado es un MILP.

Modos de resolver_bilevel():
  modo="kkt"    MILP del paper (primal + dual + dualidad fuerte).
  modo="unico"  Problema de un solo nivel equivalente (Sección II-B): como los objetivos
                de ambos niveles "apuntan en la misma dirección", basta maximizar (1)
                sujeto a las restricciones primales. Sirve de verificación cruzada.
x_fijo={k: 0/1} fija el plan -> despacho de mercado (LP) para evaluar el bienestar.

resolver_costo_min(): enfoque de mínimo costo del paper (inversión + deslastre,
un escenario a la vez).

Unidades: potencias en MW, precios en €/MWh, costos de líneas en 10^3 €.
El objetivo se expresa en M€/año: σ·SW/1e6 − anualidad·costo·1e3/1e6.
"""
from __future__ import annotations

import time

import pyomo.environ as pe

from datos_bilevel import Sistema

# ---------------------------------------------------------------------------
# Solver: Gurobi si hay licencia completa; si no, HiGHS (libre)
# ---------------------------------------------------------------------------
SOLVER = "auto"          # "auto" | "gurobi" | "highs"


class ErrorSolver(RuntimeError):
    """El solver terminó sin un óptimo (infactible, no acotado, error) o sin solución factible."""


def _es_limite_gurobi(e):
    """Errores de Gurobi que justifican pasar a HiGHS: falta de licencia o licencia limitada en tamaño."""
    txt = f"{type(e).__module__} {e}".lower()
    return any(c in txt for c in ("size-limited", "license", "licence", "no executable", "not available",
                                  "gurobipy", "no module"))


def resolver(m, solver=None, tiempo=None, gap=1e-6, log=False):
    """Resuelve m con Gurobi (gurobi_direct) o HiGHS (appsi_highs).
    En modo "auto" solo se pasa a HiGHS si Gurobi falla por licencia o tamaño; cualquier otro error se propaga.
    Guarda en m: _solver, _tiempo, _estado ("optimal" o "maxTimeLimit") y _gap (brecha relativa final).
    Lanza ErrorSolver si la corrida no termina en un óptimo, salvo que haya llegado al límite de tiempo
    con una solución factible (entonces se reporta la brecha)."""
    solver = solver or SOLVER
    orden = ["gurobi", "highs"] if solver == "auto" else [solver]
    for i, nombre in enumerate(orden):
        try:
            if nombre == "gurobi":
                opt = pe.SolverFactory("gurobi_direct")
                opt.options["MIPGap"] = gap
                if tiempo:
                    opt.options["TimeLimit"] = tiempo
                if not log:
                    opt.options["OutputFlag"] = 0
            else:
                opt = pe.SolverFactory("appsi_highs")
                opt.config.mip_gap = gap
                if tiempo:
                    opt.config.time_limit = tiempo
                opt.config.stream_solver = log
            t0 = time.time()
            res = opt.solve(m, load_solutions=False)
            dt = time.time() - t0
        except Exception as e:
            if nombre == "gurobi" and i + 1 < len(orden) and _es_limite_gurobi(e):
                continue
            raise
        estado = str(res.solver.termination_condition)
        if estado not in ("optimal", "maxTimeLimit"):
            raise ErrorSolver(f"{nombre}: terminó con estado '{estado}'")
        try:
            if nombre == "gurobi":
                m.solutions.load_from(res)
            else:
                opt.load_vars()
        except Exception as e:
            raise ErrorSolver(f"{nombre}: sin solución factible ({estado})") from e
        lb, ub = res.problem.lower_bound, res.problem.upper_bound
        try:
            g = abs(ub - lb) / max(1e-9, abs(ub), abs(lb))
        except TypeError:
            g = float("nan")
        m._solver, m._tiempo, m._estado, m._gap = nombre, dt, estado, g
        if estado != "optimal":
            print(f"    [aviso] {nombre} llegó al límite de tiempo: brecha {g:.2%}", flush=True)
        return res
    raise ErrorSolver("ningún solver disponible")


# ---------------------------------------------------------------------------
# Restricciones primales de los niveles inferiores (6)-(19), comunes a todos los modos
# ---------------------------------------------------------------------------
def _primal(m, s: Sistema, W):
    C = s.circ
    m.W = pe.Set(initialize=W)
    m.WK = pe.Set(dimen=2, initialize=[(w, k) for w in W for k in s.activos(w)])
    m.WG = pe.Set(dimen=3, initialize=[(w, i, b) for w in W for (i, b) in s.gen])
    m.WD = pe.Set(dimen=3, initialize=[(w, j, h) for w in W for (j, h) in s.dem])
    m.WJ = pe.Set(dimen=2, initialize=[(w, j) for w in W for j in s.barras_dem()])
    m.WS = pe.Set(dimen=2, initialize=[(w, n) for w in W for n in s.barras])

    m.g = pe.Var(m.WG, bounds=lambda m, w, i, b: (0, s.gmax(w, i, b)))                 # (10),(17)
    m.d = pe.Var(m.WD, bounds=lambda m, w, j, h: (0, s.dmax(w, j, h)))                  # (11),(19)
    m.r = pe.Var(m.WJ, bounds=lambda m, w, j: (0, s.rmax(w, j)))                        # (12),(18)
    m.f = pe.Var(m.WK, bounds=lambda m, w, k: (-C[k].fmax, C[k].fmax))                 # (8)-(9)
    m.th = pe.Var(m.WS, bounds=(-s.theta_max, s.theta_max))                            # (14)-(15)
    for w in W:
        m.th[w, s.ref].fix(0.0)                                                         # (16)

    def bal(m, w, n):                                                                   # (6)
        return (sum(m.g[w, i, b] for (i, b) in s.gen if i == n)
                - sum(m.f[w, k] for k in s.activos(w) if C[k].i == n)
                + sum(m.f[w, k] for k in s.activos(w) if C[k].j == n)
                + (m.r[w, n] if n in s.barras_dem() else 0)
                == sum(m.d[w, j, h] for (j, h) in s.dem if j == n))
    m.bal = pe.Constraint(m.WS, rule=bal)

    m.dmin = pe.Constraint(m.WJ, rule=lambda m, w, j:                                  # (13)
                           sum(m.d[w, j, h] for (jj, h) in s.dem if jj == j) >= s.dmin(w, j))

    def flujo_exist(m, w, k):                                                           # (7) existentes
        c = C[k]
        if not c.existente or c.tipo == "dc":     # HVDC: el flujo no depende de los ángulos
            return pe.Constraint.Skip
        return m.f[w, k] == c.B * (m.th[w, c.i] - m.th[w, c.j])
    m.flujo = pe.Constraint(m.WK, rule=flujo_exist)

    def cap_x(m, w, k, lado):                                                           # (40)
        if C[k].existente:
            return pe.Constraint.Skip
        e = m.f[w, k] - C[k].fmax * m.x[k] if lado > 0 else -m.f[w, k] - C[k].fmax * m.x[k]
        return e <= 0
    m.cap_x = pe.Constraint(m.WK, [1, -1], rule=cap_x)

    def disy(m, w, k, lado):                                                            # (41)
        c = C[k]
        if c.existente or c.tipo == "dc":
            return pe.Constraint.Skip
        e = m.f[w, k] / c.B - (m.th[w, c.i] - m.th[w, c.j])
        return (e if lado > 0 else -e) <= s.M * (1 - m.x[k])
    m.disy = pe.Constraint(m.WK, [1, -1], rule=disy)


def _bienestar(m, s: Sistema, w):
    """SW(w) en €/h, ecuación (5)."""
    return (sum(s.dem[j, h][1] * m.d[w, j, h] for (j, h) in s.dem)
            - sum(s.gen[i, b][1] * m.g[w, i, b] for (i, b) in s.gen)
            - sum(s.cU(j) * m.r[w, j] for j in s.barras_dem()))


# ---------------------------------------------------------------------------
# Restricciones duales (22)-(34) y dualidad fuerte (35), linealizadas (42)-(45)
# ---------------------------------------------------------------------------
def _dual(m, s: Sistema, W, Gamma):
    C = s.circ
    nr = [n for n in s.barras if n != s.ref]
    m.WSnr = pe.Set(dimen=2, initialize=[(w, n) for w in W for n in nr])
    m.lam = pe.Var(m.WS)                                       # λ_s(w)   (28) libre
    m.phi = pe.Var(m.WK)                                       # φ_k(w)   (29) libre
    m.phimax = pe.Var(m.WK, within=pe.NonNegativeReals)        # φ^max ≥ 0
    m.phimin = pe.Var(m.WK, within=pe.NonPositiveReals)        # φ^min ≤ 0
    m.vphi = pe.Var(m.WG, within=pe.NonNegativeReals)          # ϕ^max_ib ≥ 0  (30)
    m.beta = pe.Var(m.WD, within=pe.NonNegativeReals)          # β^max_jh ≥ 0  (31)
    m.alfa = pe.Var(m.WJ, within=pe.NonNegativeReals)          # α^max_j ≥ 0   (32)
    m.rho = pe.Var(m.WJ, within=pe.NonPositiveReals)           # ρ_j ≤ 0       (32)
    m.ximax = pe.Var(m.WSnr, within=pe.NonNegativeReals)       # ξ^max ≥ 0     (33)
    m.ximin = pe.Var(m.WSnr, within=pe.NonPositiveReals)       # ξ^min ≤ 0     (33)
    m.z = pe.Var(m.WK)                                         # z = x_k φ_k (= φ − φ^-)

    # En la convención del paper λ_s = −(precio marginal nodal).
    m.d_g = pe.Constraint(m.WG, rule=lambda m, w, i, b:                                  # (22)
                          m.lam[w, i] + m.vphi[w, i, b] >= -s.gen[i, b][1])
    m.d_d = pe.Constraint(m.WD, rule=lambda m, w, j, h:                                  # (23)
                          -m.lam[w, j] + m.beta[w, j, h] + m.rho[w, j] >= s.dem[j, h][1])
    m.d_r = pe.Constraint(m.WJ, rule=lambda m, w, j:                                     # (24)
                          m.lam[w, j] + m.alfa[w, j] >= -s.cU(j))
    def d_f(m, w, k):                                                                    # (25)
        e = -m.lam[w, C[k].i] + m.lam[w, C[k].j] + m.phi[w, k]
        if C[k].tipo == "dc":       # HVDC (Heydari): f = x·f^a, los límites están sobre f^a
            return e == 0
        return e + m.phimax[w, k] + m.phimin[w, k] == 0
    m.d_f = pe.Constraint(m.WK, rule=d_f)
    m.d_fa = pe.Constraint(m.WK, rule=lambda m, w, k: (                                  # (64) Heydari
        -m.z[w, k] + m.phimax[w, k] + m.phimin[w, k] == 0) if C[k].tipo == "dc" else pe.Constraint.Skip)

    def d_th(m, w, n):                                                                   # (42)
        ac = [k for k in s.activos(w) if C[k].tipo == "ac"]
        return (-sum(C[k].B * m.z[w, k] for k in ac if C[k].i == n)
                + sum(C[k].B * m.z[w, k] for k in ac if C[k].j == n)
                + m.ximax[w, n] + m.ximin[w, n] == 0)
    m.d_th = pe.Constraint(m.WSnr, rule=d_th)
    # (43) para la barra de referencia: χ_s es libre, la restricción siempre se cumple.

    def lin_z(m, w, k, cual):                                                            # (44)-(45)
        if C[k].existente:
            return m.z[w, k] == m.phi[w, k] if cual == 0 else pe.Constraint.Skip
        x = m.x[k]
        return {0: m.z[w, k] <= Gamma * x, 1: -m.z[w, k] <= Gamma * x,
                2: m.phi[w, k] - m.z[w, k] <= Gamma * (1 - x),
                3: -(m.phi[w, k] - m.z[w, k]) <= Gamma * (1 - x)}[cual]
    m.lin_z = pe.Constraint(m.WK, [0, 1, 2, 3], rule=lin_z)

    def dualidad(m, w):                                                                  # (35)
        dual = (sum((m.phimax[w, k] - m.phimin[w, k]) * C[k].fmax for k in s.activos(w))
                + sum(m.vphi[w, i, b] * s.gmax(w, i, b) for (i, b) in s.gen)
                + sum(m.beta[w, j, h] * s.dmax(w, j, h) for (j, h) in s.dem)
                + sum(m.alfa[w, j] * s.rmax(w, j) + m.rho[w, j] * s.dmin(w, j) for j in s.barras_dem())
                + sum(s.theta_max * (m.ximax[w, n] - m.ximin[w, n]) for n in nr))
        return _bienestar(m, s, w) == dual
    m.dualidad = pe.Constraint(m.W, rule=dualidad)


# ---------------------------------------------------------------------------
# Modelos
# ---------------------------------------------------------------------------
def _inversion(m, s):
    return sum(s.circ[k].costo * m.x[k] for k in s.candidatos)          # 10^3 €


def _variables_inversion(m, s, x_fijo=None, simetria=True):
    m.K1 = pe.Set(initialize=s.candidatos)
    m.x = pe.Var(m.K1, within=pe.Binary)
    if x_fijo is not None:
        for k in s.candidatos:
            m.x[k].fix(round(x_fijo.get(k, 0)))
    elif simetria:   # circuitos de un mismo corredor son idénticos: se construyen en orden
        pares = []
        for corr in s.corredores():
            ks = [k for k in s.candidatos if s.circ[k].corredor == corr]
            pares += list(zip(ks[:-1], ks[1:]))
        m.sim = pe.Constraint(pares, rule=lambda m, a, b: m.x[a] >= m.x[b])
    m.presupuesto = pe.Constraint(expr=_inversion(m, s) <= s.presupuesto)       # (2)


def resolver_bilevel(s: Sistema, modo="kkt", x_fijo=None, Gamma=None, solver=None, tiempo=None,
                     gap=1e-6, log=False, desempate=False):
    """Devuelve un dict con el plan, la inversión y el bienestar.
    desempate=True: segunda pasada que, con el objetivo fijo en su óptimo (tolerancia 1e-6 relativa),
    minimiza la inversión; así el plan reportado no depende del solver cuando hay óptimos alternativos."""
    W = list(s.esc)
    m = pe.ConcreteModel(s.nombre)
    _variables_inversion(m, s, x_fijo)
    _primal(m, s, W)
    if modo == "kkt":
        _dual(m, s, W, s.Gamma if Gamma is None else Gamma)
    sw_anual = sum(s.esc[w].peso * _bienestar(m, s, w) for w in W) * s.sigma / 1e6        # M€
    inv_anual = s.anualidad * _inversion(m, s) / 1e3                                     # M€
    m.obj = pe.Objective(expr=sw_anual - inv_anual + _cvar(m, s, W, inv_anual), sense=pe.maximize)   # (1)
    res = resolver(m, solver, tiempo, gap, log)
    if desempate and x_fijo is None:
        z, t1 = pe.value(m.obj), m._tiempo
        m.fija_obj = pe.Constraint(expr=m.obj.expr >= z - 1e-6 * max(1.0, abs(z)))
        m.obj.deactivate()
        m.obj_inv = pe.Objective(expr=_inversion(m, s), sense=pe.minimize)
        res = resolver(m, solver, tiempo, gap, log)
        m.obj_inv.deactivate()
        m.obj.activate()
        m._tiempo += t1
    return _resultado(m, s, W, res, modo)


def grupos(s: Sistema, W):
    """{ω: [condiciones w]} — en Heydari cada ω agrupa sus bloques de la curva de duración."""
    g = {}
    for w in W:
        g.setdefault(s.esc[w].grupo if s.esc[w].grupo is not None else w, []).append(w)
    return g


def _cvar(m, s: Sistema, W, inv_anual):
    """Término de riesgo de Heydari (1)-(2) y (8): β [η − 1/(1−α) Σ_ω δ(ω) S(ω)], en M€ (o M$)."""
    if not s.beta:
        return 0
    G = grupos(s, W)
    for o, ws in G.items():   # el CVaR exige que cada ω tenga la misma probabilidad en todos los bloques
        ps = {round(s.esc[w].prob if s.esc[w].prob is not None else -1, 12) for w in ws}
        assert len(ps) == 1, f"CVaR: el escenario ω={o} tiene probabilidades distintas por bloque ({ps}); " \
                             "no es válido con representaciones como el PEM"
    prob = {o: (s.esc[ws[0]].prob if s.esc[ws[0]].prob is not None else s.esc[ws[0]].peso) for o, ws in G.items()}
    m.eta = pe.Var()
    m.S = pe.Var(list(G), within=pe.NonNegativeReals)
    # beneficio del escenario ω: bienestar anual de sus bloques − inversión anualizada
    def benef(o):
        return sum(s.esc[w].peso / prob[o] * _bienestar(m, s, w) for w in G[o]) * s.sigma / 1e6 - inv_anual
    m.riesgo = pe.Constraint(list(G), rule=lambda m, o: m.eta - benef(o) <= m.S[o])    # (2)
    m._benef = benef
    return s.beta * (m.eta - sum(prob[o] * m.S[o] for o in G) / (1 - s.alfa))


def resolver_costo_min(s: Sistema, w: int, x_fijo=None, solver=None, tiempo=None, gap=1e-6, log=False):
    """Mínimo costo para el escenario w: min inversión anualizada + costo anual de deslastre,
    sujeto a (2)-(4) y (6)-(19)."""
    m = pe.ConcreteModel(f"{s.nombre} costo-min w={w}")
    _variables_inversion(m, s, x_fijo)
    _primal(m, s, [w])
    deslastre = s.sigma * sum(s.cU(j) * m.r[w, j] for j in s.barras_dem()) / 1e6
    m.obj = pe.Objective(expr=s.anualidad * _inversion(m, s) / 1e3 + deslastre, sense=pe.minimize)
    res = resolver(m, solver, tiempo, gap, log)
    return _resultado(m, s, [w], res, "costo_min")


def optimos_costo_min(s: Sistema, w: int, max_n=20, tol=1e-6, solver=None):
    """Enumera todos los planes óptimos de mínimo costo del escenario w con cortes de exclusión
    (cada plan encontrado se prohíbe y se vuelve a resolver hasta que el costo sube).
    Con los circuitos de un corredor ordenados (simetría), cada plan aparece una sola vez."""
    m = pe.ConcreteModel(f"{s.nombre} costo-min w={w} (enumeración)")
    _variables_inversion(m, s)
    _primal(m, s, [w])
    deslastre = s.sigma * sum(s.cU(j) * m.r[w, j] for j in s.barras_dem()) / 1e6
    m.obj = pe.Objective(expr=s.anualidad * _inversion(m, s) / 1e3 + deslastre, sense=pe.minimize)
    m.cortes = pe.ConstraintList()
    out, mejor = [], None
    while len(out) < max_n:
        try:
            res = resolver(m, solver)
        except ErrorSolver:
            break
        v = pe.value(m.obj)
        if mejor is None:
            mejor = v
        if v > mejor + tol * max(1.0, abs(mejor)):
            break
        out.append(_resultado(m, s, [w], res, "costo_min"))
        on = [k for k in s.candidatos if out[-1]["x"][k]]
        m.cortes.add(sum(1 - m.x[k] for k in on) + sum(m.x[k] for k in s.candidatos if k not in on) >= 1)
    return out


def _resultado(m, s, W, res, modo):
    x = {k: (round(pe.value(m.x[k])) if m.x[k].value is not None else 0) for k in s.candidatos}
    plan_ac, plan_dc = {}, {}
    for k, v in x.items():
        if v:
            d = plan_dc if s.circ[k].tipo == "dc" else plan_ac
            d[s.circ[k].corredor] = d.get(s.circ[k].corredor, 0) + 1
    sw = {w: pe.value(_bienestar(m, s, w)) * s.sigma / 1e6 for w in W}
    out = dict(modo=modo, x=x, plan=plan_ac, plan_ac=plan_ac, plan_dc=plan_dc,
               texto_ac=texto_plan(plan_ac), texto_dc=texto_plan(plan_dc) if plan_dc else "—",
               inversion_M=sum(s.circ[k].costo for k, v in x.items() if v) / 1e3,
               sw_M=sw, sw_prom_M=sum(s.esc[w].peso * sw[w] for w in W),
               deslastre_MW={w: sum(pe.value(m.r[w, j]) for j in s.barras_dem()) for w in W},
               objetivo=pe.value(m.obj), solver=m._solver, tiempo_s=m._tiempo,
               estado=m._estado, gap=m._gap)
    if hasattr(m, "eta"):
        out["cvar_M"] = pe.value(m.eta) - sum(
            (s.esc[ws[0]].prob or 0) * pe.value(m.S[o]) for o, ws in grupos(s, W).items()) / (1 - s.alfa)
    if modo == "kkt":
        out["lmp"] = {(w, n): -pe.value(m.lam[w, n]) for (w, n) in m.WS}
    out["flujos"] = {(w, k): pe.value(m.f[w, k]) for (w, k) in m.WK}
    out["gen"] = {(w, i, b): pe.value(m.g[w, i, b]) for (w, i, b) in m.WG}
    out["dem"] = {(w, j, h): pe.value(m.d[w, j, h]) for (w, j, h) in m.WD}
    return out


def _leer_plan(texto):
    plan = {}
    for parte in (texto or "").split(","):
        parte = parte.strip()
        if not parte or parte == "—":
            continue
        n = int(parte.split("(")[1].rstrip(")")) if "(" in parte else 1
        plan[parte.split(" ")[0]] = n
    return plan


def x_de_plan(s: Sistema, texto: str, texto_dc: str = "") -> dict[int, int]:
    """'2-3, 4-6 (3)' -> {k: 0/1} sobre los circuitos candidatos HVAC (en orden dentro de cada corredor);
    texto_dc da, con el mismo formato, los circuitos HVDC."""
    plan = {"ac": _leer_plan(texto), "dc": _leer_plan(texto_dc)}
    x, usados = {}, {}
    for k in s.candidatos:
        c, tp = s.circ[k].corredor, s.circ[k].tipo
        usados[c, tp] = usados.get((c, tp), 0) + 1
        x[k] = int(usados[c, tp] <= plan[tp].get(c, 0))
    return x


def texto_plan(plan: dict) -> str:
    def clave(c):
        a, b = c.split("-")
        return int(a), int(b)
    return ", ".join(f"{c}" + (f" ({n})" if n > 1 else "") for c, n in sorted(plan.items(), key=lambda t: clave(t[0])))
