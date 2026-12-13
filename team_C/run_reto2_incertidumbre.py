# -*- coding: utf-8 -*-
"""
Reto 2 - Incertidumbre en el TNEP bilevel de Garces sobre el sistema Garver.

Fuentes de incertidumbre:
  l      nivel horario de carga (curva de duracion del IEEE RTS, p.u. del pico)
  e_j    error de pronostico de la demanda de cada barra, N(0, 10 %), independientes

Metodos comparados: (1) segmentacion de la curva de duracion, (2) Point Estimate Method de Hong
(1998), (3) Monte Carlo + reduccion de escenarios. Todos los planes se evaluan fuera de muestra con
la misma simulacion de Monte Carlo. El caso con viento y riesgo esta en run_reto2_heydari.py.
"""
import json
import sys
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from incertidumbre import (hong_pem, kmeans_reduce, ldc_blocks, moments, pem_stats,
                           rts_hourly_load)
from tnep_bilevel import (clear_market, plan_cost, plan_str, solve_mpec, solve_single_level)
from tnep_data import GARCES_GARVER, Scenario, garver

M = 1e6
SIG = 0.10                     # desviacion del error de pronostico por barra
DBUS = [1, 2, 3, 4, 5]
NMC = 1500                     # muestras de evaluacion fuera de muestra
rng = np.random.default_rng(2026)
out = {}
sysd = garver()
load = rts_hourly_load()
out["ldc"] = dict(hours=len(load), load_factor=float(load.mean()), min=float(load.min()),
                  moments=[float(v) for v in moments(load)])
print(f"Curva de carga RTS: {len(load)} h, factor de carga = {load.mean():.3f}, minimo = {load.min():.3f}")


def scen(weight, ell, eps=None, cf=None, wind_bus=None, name=""):
    eps = np.zeros(len(DBUS)) if eps is None else eps
    fac = {b: float(ell * (1 + e)) for b, e in zip(DBUS, eps)}
    gf = {wind_bus: float(cf)} if wind_bus is not None else {}
    return Scenario(float(weight), fac, name=name, gen_factor=gf)


# ------------------------------------------------------------------ muestra de referencia
mc_ell = rng.choice(load, NMC)
mc_eps = np.clip(rng.normal(0, SIG, (NMC, len(DBUS))), -3 * SIG, 3 * SIG)
_cache = {}


def mc_eval(plan, system=sysd, ells=mc_ell, epss=mc_eps, cfs=None, wind_bus=None, tag=""):
    key = (tag, tuple(sorted(plan.items())))
    if key in _cache:
        return _cache[key]
    sw, shed, lmp, curt = [], [], [], []
    for k in range(len(ells)):
        s = scen(1.0, ells[k], epss[k], None if cfs is None else cfs[k], wind_bus)
        mk = clear_market(system, plan, s)
        sw.append(mk.sw); shed.append(mk.shed)
        lmp.append(np.mean([mk.lmp[b] for b in DBUS]))
        if wind_bus is not None:
            avail = sum(system.gens[wind_bus][0]) * cfs[k]
            curt.append(avail - mk.gen_bus[wind_bus])
    sw, shed, lmp = np.array(sw), np.array(shed), np.array(lmp)
    inv = plan_cost(system, plan)
    res = dict(plan=plan_str(plan), inv=inv / M, sw=system.sigma * sw.mean() / M,
               sw_se=system.sigma * sw.std() / np.sqrt(len(sw)) / M,
               net=(system.sigma * sw.mean() - system.crf * inv) / M,
               eens=float(shed.mean() * 8760), p_shed=float((shed > 1e-6).mean()),
               lmp=float(lmp.mean()), lmp_p95=float(np.quantile(lmp, 0.95)),
               sw_h_mean=float(sw.mean()), sw_h_std=float(sw.std()),
               shed_mean=float(shed.mean()), shed_std=float(shed.std()), lmp_std=float(lmp.std()))
    if curt:
        res["curt"] = float(np.sum(curt) / max(1e-9, np.sum(sum(system.gens[wind_bus][0]) * cfs)))
    _cache[key] = res
    return res


def report(tag, plan, cpu=None, nscen=None, extra=""):
    ev = mc_eval(plan)
    print(f"  {tag:<34} {plan_str(plan):<34} inv={ev['inv']:6.2f}  BS={ev['sw']:7.2f}  neto={ev['net']:7.2f}  "
          f"ENS={ev['eens']:8.0f} MWh  P(rac)={100 * ev['p_shed']:5.2f}%  LMP={ev['lmp']:7.1f} {extra}")
    sys.stdout.flush()
    d = dict(ev); d.update(tag=tag, cpu=cpu, nscen=nscen)
    return d


# ================================================================== 0) planes de referencia
print("\n[0] Planes de referencia, evaluados fuera de muestra (Monte Carlo, N = %d)" % NMC)
out["plans"] = []
g_plan = dict(sorted(GARCES_GARVER["bilevel"]["plan"].items()))
out["plans"].append(report("Garces 2009 (3 escenarios)", g_plan, nscen=3))
out["plans"].append(report("Sin expansion", {}, nscen=0))

# ================================================================== 1) curva de duracion
print("\n[1] Segmentacion de la curva de duracion")
ldc_cases = [("LDC K=1 (pico, hipotesis de Garces)", [(1.0, 1.0)]),
             ("LDC K=1 (media)", ldc_blocks(load, 1)),
             ("LDC K=3", ldc_blocks(load, 3)),
             ("LDC K=5", ldc_blocks(load, 5)),
             ("LDC K=10", ldc_blocks(load, 10)),
             ("LDC K=3 + bloque de punta (20 h)", ldc_blocks(load, 3, peak_hours=20)),
             ("LDC K=5 + bloque de punta (20 h)", ldc_blocks(load, 5, peak_hours=20))]
out["ldc_cases"] = {}
for tag, blocks in ldc_cases:
    sc = [scen(w, l) for l, w in blocks]
    r = solve_single_level(sysd, sc, time_limit=600)
    d = report(tag, r.plan, r.cpu, len(sc))
    d["blocks"] = blocks; d["model_sw"] = r.sw_avg / M
    out["plans"].append(d); out["ldc_cases"][tag] = d

# precision de la LDC para estimar el bienestar anual de un plan fijo (sin error de pronostico)
grid = np.linspace(load.min(), 1.0, 140)
sw_grid = np.array([clear_market(sysd, g_plan, scen(1, l)).sw for l in grid])
exact = float(np.interp(load, grid, sw_grid).mean()) * 8760 / M
out["ldc_accuracy"] = dict(exact=exact, K={})
print(f"  Bienestar anual 'exacto' del plan de Garces sobre las 8736 h: {exact:.2f} M EUR")
for K in [1, 2, 3, 5, 10, 20]:
    est = sum(w * clear_market(sysd, g_plan, scen(1, l)).sw for l, w in ldc_blocks(load, K)) * 8760 / M
    out["ldc_accuracy"]["K"][K] = est
    print(f"    K={K:<3} estimado={est:8.2f}  error={100 * (est - exact) / exact:+.3f} %")

# ================================================================== 2) PEM de Hong
print("\n[2] Point Estimate Method (Hong, 1998): m = 6 variables (l, e_1..e_5)")
mu_l, sd_l, l3, l4 = moments(load)
MU = [mu_l] + [0.0] * 5; SD = [sd_l] + [SIG] * 5
L3 = [l3] + [0.0] * 5; L4 = [l4] + [3.0] * 5
out["pem"] = dict(moments_l=[mu_l, sd_l, l3, l4])
print(f"  momentos de l: media={mu_l:.4f} sd={sd_l:.4f} asimetria={l3:.3f} curtosis={l4:.3f}")
pem_sets = {}
for scheme in ["2m", "2m+1"]:
    P, W = hong_pem(MU, SD, L3, L4, scheme)
    pem_sets[scheme] = (P, W)
    print(f"  esquema {scheme}: {len(W)} concentraciones, pesos en [{W.min():.3f}, {W.max():.3f}], "
          f"l en [{P[:, 0].min():.3f}, {P[:, 0].max():.3f}]")
    out["pem"][scheme] = dict(n=len(W), wmin=float(W.min()), wmax=float(W.max()),
                              lmin=float(P[:, 0].min()), lmax=float(P[:, 0].max()),
                              points=P.round(4).tolist(), weights=W.round(5).tolist())

# 2a) estimacion de momentos para planes fijos: PEM vs Monte Carlo
print("  Estimacion de momentos (plan fijo): PEM vs Monte Carlo")
out["pem"]["estim"] = {}
weak = dict(sorted(GARCES_GARVER["costmin1"]["plan"].items()))
for pname, plan in [("Plan de Garces", g_plan), ("Plan min-costo E1", weak)]:
    ref = mc_eval(plan)
    row = dict(mc=dict(sw=(ref["sw_h_mean"], ref["sw_h_std"]), shed=(ref["shed_mean"], ref["shed_std"]),
                       lmp=(ref["lmp"], ref["lmp_std"])))
    for scheme, (P, W) in pem_sets.items():
        mk = [clear_market(sysd, plan, scen(1, p[0], p[1:])) for p in P]
        row[scheme] = dict(sw=pem_stats(np.array([k.sw for k in mk]), W),
                           shed=pem_stats(np.array([k.shed for k in mk]), W),
                           lmp=pem_stats(np.array([np.mean([k.lmp[b] for b in DBUS]) for k in mk]), W))
    out["pem"]["estim"][pname] = row
    print(f"   {pname}:")
    for q, unit in [("sw", "EUR/h"), ("shed", "MW"), ("lmp", "EUR/MWh")]:
        print(f"     {q:<5} media/desv  MC={row['mc'][q][0]:10.2f}/{row['mc'][q][1]:9.2f}   "
              f"2m={row['2m'][q][0]:10.2f}/{row['2m'][q][1]:9.2f}   "
              f"2m+1={row['2m+1'][q][0]:10.2f}/{row['2m+1'][q][1]:9.2f}  {unit}")

# 2b) planeamiento con las concentraciones como escenarios
print("  Planeamiento con concentraciones PEM como escenarios")
P, W = pem_sets["2m"]
r = solve_single_level(sysd, [scen(w, p[0], p[1:]) for p, w in zip(P, W)], time_limit=600)
out["plans"].append(report("PEM 2m (12 esc., un nivel)", r.plan, r.cpu, len(W)))
P, W = pem_sets["2m+1"]
sc13 = [scen(w, p[0], p[1:]) for p, w in zip(P, W)]
t0 = time.time()
r_mp = solve_mpec(sysd, sc13, gamma_max=30000.0, time_limit=900, mip_gap=1e-5)
out["plans"].append(report("PEM 2m+1 (13 esc., MPEC)", r_mp.plan, r_mp.cpu, len(W),
                           extra=f"[{r_mp.status[:20]}, gap={r_mp.gap:.1e}]"))
r_sl = solve_single_level(sysd, sc13, time_limit=600)
d = report("PEM 2m+1 (13 esc., un nivel: INVALIDO)", r_sl.plan, r_sl.cpu, len(W))
d["model_obj"] = r_sl.objective / M; d["shed_central"] = float(r_sl.shed[-1])
out["plans"].append(d)
out["pem"]["neg_weight"] = dict(w0=float(W[-1]), mpec_obj=r_mp.objective / M, sl_obj=r_sl.objective / M,
                                sl_shed_central=float(r_sl.shed[-1]), mpec_shed_central=float(r_mp.shed[-1]),
                                mpec_plan=plan_str(r_mp.plan), sl_plan=plan_str(r_sl.plan),
                                mpec_status=r_mp.status, mpec_gap=r_mp.gap, mpec_cpu=r_mp.cpu)
print(f"   peso central w0 = {W[-1]:.3f}; objetivo MPEC = {r_mp.objective / M:.2f}; objetivo un nivel = "
      f"{r_sl.objective / M:.2f} (racionamiento ficticio en el escenario central: {r_sl.shed[-1]:.1f} MW)")

# ================================================================== 3) Monte Carlo + reduccion
print("\n[3] Monte Carlo + reduccion de escenarios (k-medias)")
big = np.column_stack([rng.choice(load, 4000), np.clip(rng.normal(0, SIG, (4000, 5)), -3 * SIG, 3 * SIG)])
for S in [5, 10, 20, 40]:
    C, pr = kmeans_reduce(big, S, seed=1)
    r = solve_single_level(sysd, [scen(w, c[0], c[1:]) for c, w in zip(C, pr)], time_limit=900)
    out["plans"].append(report(f"MC + k-medias, S={S}", r.plan, r.cpu, S,
                               extra=f"[l max={C[:, 0].max():.2f}]"))

# hibrido: bloques de la LDC x concentraciones PEM del error de pronostico
print("\n[4] Hibrido: LDC (K=3 + punta) x PEM 2m sobre el error de pronostico")
Pe, We = hong_pem([0.0] * 5, [SIG] * 5, [0.0] * 5, [3.0] * 5, "2m")
blocks = ldc_blocks(load, 3, peak_hours=20)
hyb = [scen(wb * we, l, pe) for l, wb in blocks for pe, we in zip(Pe, We)]
r = solve_single_level(sysd, hyb, time_limit=900, mip_gap=1e-5)
out["plans"].append(report("Hibrido LDC x PEM (30 esc.)", r.plan, r.cpu, len(hyb),
                           extra=f"[{r.status[:12]}, gap={r.gap:.1e}]"))
json.dump(out, open("resultados_reto2.json", "w"), indent=1)

# ================================================================== figura de la LDC
INK, MUTED, SURF = "#0b0b0b", "#898781", "#fcfcfb"
fig, ax = plt.subplots(figsize=(7.6, 4.2), facecolor=SURF)
ax.set_facecolor(SURF)
ldc = np.sort(load)[::-1]; h = np.arange(len(ldc))
ax.plot(h, ldc, color=MUTED, lw=1.2, label="Curva de duraci\u00f3n (8736 h)")
for (K, pk, col, lab) in [(3, 0, "#2a78d6", "K = 3 bloques"), (5, 20, "#eb6834", "K = 5 con bloque de punta")]:
    x0 = 0; xs, ys = [], []
    for l, w in ldc_blocks(load, K, peak_hours=pk):
        xs += [x0, x0 + w * len(ldc)]; ys += [l, l]; x0 += w * len(ldc)
    ax.plot(xs, ys, color=col, lw=2, label=lab)
ax.set_xlabel("Horas del a\u00f1o (ordenadas)", color=INK); ax.set_ylabel("Carga (p.u. del pico)", color=INK)
ax.set_title("Curva de duraci\u00f3n de carga del IEEE RTS y su segmentaci\u00f3n", loc="left", fontsize=11, color=INK)
ax.grid(axis="y", color="#e1e0d9", lw=0.6); ax.legend(frameon=False, fontsize=9)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
ax.tick_params(colors=MUTED, labelsize=8)
fig.tight_layout(); fig.savefig("fig_ldc.png", dpi=170, facecolor=SURF)
print("\nResultados en resultados_reto2.json; figura fig_ldc.png")
