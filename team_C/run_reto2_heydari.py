# -*- coding: utf-8 -*-
"""
Reto 2 (continuacion) - Caso tipo Heydari y Barforoushi (2024) sobre Garver:
TNEP bilevel estocastico con parque eolico, bloques de tiempo y aversion al riesgo (CVaR).

Estudio de sensibilidad propio, aparte de la validacion de la Tabla 4 (heydari2024.py): compara
medidas de riesgo (CVaR del bienestar y CVaR del racionamiento). La ubicacion y el tamano del parque,
la distribucion del viento y los escenarios son SUPUESTOS propios; del articulo se toman solo las
hipotesis generales (consumo minimo 90 %, racionamiento = 10 x precio de compra, bloques de tiempo N_t).
"""
import json
import sys

import numpy as np

from incertidumbre import kmeans_reduce, ldc_blocks, rts_hourly_load, wind_cf
from tnep_bilevel import clear_market, plan_cost, plan_str, solve_mpec, solve_single_level
from tnep_data import Scenario, garver

M = 1e6
DBUS = [1, 2, 3, 4, 5]
WBUS, WCAP = 4, 300.0          # parque eolico supuesto: 300 MW en la barra 4
NMC = 1500
rng = np.random.default_rng(7)
load = rts_hourly_load()

hsys = garver()
hsys.gens[WBUS] = ([WCAP], [0.0])            # oferta eolica a costo variable nulo
hsys.shed_factor = 10.0                      # racionamiento = 10 x precio de compra

speed = 8.0 * rng.weibull(2.0, 6000)         # viento Weibull(k = 2, c = 8 m/s)
cf_all = wind_cf(speed)
growth = np.clip(rng.normal(1.0, 0.08, 6000), 0.76, 1.24)    # crecimiento global de la demanda
C, pr = kmeans_reduce(np.column_stack([cf_all, growth]), 6, seed=3)
blocks = ldc_blocks(load, 3, peak_hours=20)  # bloques de tiempo t con N_t horas
out = dict(wind_bus=WBUS, wind_cap=WCAP, cf_mean=float(cf_all.mean()), blocks=blocks,
           omega=[dict(cf=float(c[0]), growth=float(c[1]), prob=float(p)) for c, p in zip(C, pr)], cases=[])
print(f"Factor de planta medio = {cf_all.mean():.3f}")
print("Escenarios omega (cf, crecimiento, prob):",
      [(round(float(c[0]), 2), round(float(c[1]), 2), round(float(p), 2)) for c, p in zip(C, pr)])
print("Bloques de tiempo (nivel, peso):", [(round(l, 3), round(w, 4)) for l, w in blocks])


def scen(weight, ell, cf):
    return Scenario(float(weight), {b: float(ell) for b in DBUS}, gen_factor={WBUS: float(cf)})


def build(with_wind=True, stochastic=True):
    sc, groups = [], []
    omega = list(zip(C, pr)) if stochastic else [((float(cf_all.mean()), 1.0), 1.0)]
    for g, (c, p) in enumerate(omega):
        for l, wb in blocks:
            sc.append(scen(wb * p, l * c[1], c[0] if with_wind else 0.0))
            groups.append(g)
    return sc, groups


# muestra comun de evaluacion fuera de muestra
h_ell = rng.choice(load, NMC) * rng.choice(growth, NMC)
h_cf = rng.choice(cf_all, NMC)


def evaluate(plan, with_wind=True):
    sw, shed, lmp, used, avail = [], [], [], 0.0, 0.0
    for k in range(NMC):
        cf = h_cf[k] if with_wind else 0.0
        mk = clear_market(hsys, plan, scen(1.0, h_ell[k], cf))
        sw.append(mk.sw); shed.append(mk.shed); lmp.append(np.mean([mk.lmp[b] for b in DBUS]))
        used += mk.gen_bus[WBUS]; avail += WCAP * cf
    sw, shed, lmp = np.array(sw), np.array(shed), np.array(lmp)
    inv = plan_cost(hsys, plan)
    return dict(inv=inv / M, sw=8760 * sw.mean() / M, net=(8760 * sw.mean() - hsys.crf * inv) / M,
                eens=float(8760 * shed.mean()), p_shed=float((shed > 1e-6).mean()),
                lmp=float(lmp.mean()), curt=float(1 - used / avail) if avail > 0 else 0.0)


def in_sample(plan, sc, groups):
    """LMP medio, racionamiento anual esperado y CVaR(0.8) de su costo dentro del modelo."""
    mk = [clear_market(hsys, plan, s) for s in sc]
    w = np.array([s.weight for s in sc])
    lmp = float(sum(wi * np.mean([k.lmp[b] for b in DBUS]) for wi, k in zip(w, mk)))
    cost = {}
    for s, k, g in zip(sc, mk, groups):
        pg = sum(x.weight for x, gg in zip(sc, groups) if gg == g)
        c = sum(r * hsys.shed_factor * hsys.dems[b][1][0] for b, r in k.shed_bus.items())
        cost[g] = cost.get(g, 0.0) + 8760 * s.weight / pg * c
    pg = {g: sum(x.weight for x, gg in zip(sc, groups) if gg == g) for g in cost}
    order = sorted(cost, key=lambda g: -cost[g]); tail, acc = 0.0, 0.0
    for g in order:                                   # CVaR discreto con alfa = 0.8
        take = min(pg[g], 0.2 - acc); tail += take * cost[g]; acc += take
        if acc >= 0.2 - 1e-12:
            break
    return lmp, float(8760 * sum(wi * k.shed for wi, k in zip(w, mk))), tail / 0.2 / M


def run(tag, r, sc, groups, with_wind=True):
    ev = evaluate(r.plan, with_wind)
    lmp_in, ens_in, cvar_in = in_sample(r.plan, sc, groups)
    ev.update(tag=tag, plan=plan_str(r.plan), cpu=r.cpu, status=r.status, lmp_in=lmp_in, ens_in=ens_in,
              cvar_shed_in=cvar_in)
    out["cases"].append(ev)
    print(f"{tag:<44} {plan_str(r.plan):<30} inv={ev['inv']:6.2f} BS={ev['sw']:7.2f} neto={ev['net']:7.2f} "
          f"ENS={ev['eens']:6.0f} MWh LMP={ev['lmp']:6.1f} (modelo {lmp_in:5.1f}) vertim.={100 * ev['curt']:5.2f}% "
          f"CVaR rac.={cvar_in:6.2f} M EUR  [{r.status[:8]}, {r.cpu:.0f}s]")
    sys.stdout.flush()


sc0, g0 = build(False, False)
run("H0 sin viento, determinista", solve_single_level(hsys, sc0, time_limit=600), sc0, g0, False)
sc1, g1 = build(True, False)
run("H1 con viento, determinista", solve_single_level(hsys, sc1, time_limit=600), sc1, g1)
sc2, g2 = build(True, True)
run("H2 estocastico neutral al riesgo (un nivel)", solve_single_level(hsys, sc2, time_limit=900), sc2, g2)
run("H2 estocastico neutral al riesgo (MPEC)", solve_mpec(hsys, sc2, gamma_max=5000.0, time_limit=900,
                                                             mip_gap=1e-5), sc2, g2)
for beta in [0.5, 0.9]:
    r = solve_single_level(hsys, sc2, time_limit=900,
                           risk=dict(beta=beta, alpha=0.8, groups=g2, measure="welfare"))
    run(f"H3 CVaR del bienestar, beta={beta}", r, sc2, g2)
for beta in [1.0, 5.0, 20.0]:
    r = solve_mpec(hsys, sc2, gamma_max=5000.0, time_limit=900, mip_gap=1e-5,
                   risk=dict(beta=beta, alpha=0.8, groups=g2, measure="shed"))
    run(f"H4 CVaR del racionamiento, beta={beta} (MPEC)", r, sc2, g2)

json.dump(out, open("resultados_heydari.json", "w"), indent=1)
print("\nResultados en resultados_heydari.json")
