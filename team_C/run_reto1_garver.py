# -*- coding: utf-8 -*-
"""Reto 1a - Validacion de Garces (2009) en el sistema Garver de 6 barras (Tablas IV y V)."""
import json
import sys

from tnep_bilevel import (evaluate_plan, plan_cost, plan_str, solve_costmin, solve_mpec,
                          solve_single_level)
from tnep_data import (GARCES_GARVER, GARCES_GARVER_CONT, Scenario, garver,
                       garver_contingency_scenarios, garver_scenarios)

M = 1e6
out = {}


def show(tag, r, ref=None):
    line = (f"{tag:<28} plan: {plan_str(r.plan):<28} inv={r.investment / M:6.2f} M EUR  "
            f"BS medio={r.sw_avg / M:9.2f} M EUR  cpu={r.cpu:6.2f}s  [{r.status}]")
    if ref:
        ok = r.plan == dict(sorted(ref["plan"].items()))
        line += f"  | Garces: inv={ref['inv']:.2f}, BS={ref.get('sw_avg', float('nan')):.2f}  " \
                f"{'COINCIDE' if ok else 'DIFIERE'}"
    print(line)
    sys.stdout.flush()


sysd = garver()
scen = garver_scenarios()

print("=" * 110)
print("TABLA IV - Garver, tres escenarios de demanda")
print("=" * 110)
r_sl = solve_single_level(sysd, scen)
show("Un nivel (equivalente)", r_sl, GARCES_GARVER["bilevel"])
r_mp = solve_mpec(sysd, scen, gamma_max=1000.0)
show("MPEC bilevel (Gamma=1e3)", r_mp, GARCES_GARVER["bilevel"])
r_mp2 = solve_mpec(sysd, scen, gamma_max=30000.0)
show("MPEC bilevel (Gamma=3e4)", r_mp2, GARCES_GARVER["bilevel"])
r_alt = solve_mpec(sysd, scen, gamma_max=30000.0, objective="shedding")
show("MPEC objetivo alterno (20)", r_alt)
print(f"   tamano MPEC: {r_mp.nvars} variables ({r_mp.nbin} binarias), {r_mp.ncons} restricciones;"
      f"  un nivel: {r_sl.nvars} variables, {r_sl.ncons} restricciones")
print("   BS por escenario (M EUR/ano):", [round(v / M, 2) for v in r_mp.sw])
out["bilevel"] = dict(plan=plan_str(r_mp.plan), inv=r_mp.investment / M, sw_avg=r_mp.sw_avg / M,
                      sw=[v / M for v in r_mp.sw], cpu_mpec=r_mp.cpu, cpu_sl=r_sl.cpu,
                      obj=r_mp.objective / M, nvars=r_mp.nvars, ncons=r_mp.ncons, nbin=r_mp.nbin,
                      sl_plan=plan_str(r_sl.plan), sl_sw=r_sl.sw_avg / M,
                      alt_plan=plan_str(r_alt.plan), alt_inv=r_alt.investment / M,
                      alt_sw=evaluate_plan(sysd, r_alt.plan, scen)["sw_avg"] / M)

print("\nMinimizacion de costos por escenario (se enumeran los optimos empatados)")
out["costmin"] = {}
for k, sc in enumerate(scen, start=1):
    ref = GARCES_GARVER[f"costmin{k}"]
    found, excl = [], []
    best = None
    while True:
        r = solve_costmin(sysd, sc, exclude=excl)
        if best is None:
            best = r.objective
        if r.objective > best * (1 + 1e-7) + 1.0:
            break
        ev = evaluate_plan(sysd, r.plan, scen)
        one = evaluate_plan(sysd, r.plan, [Scenario(1.0, sc.factor)])
        found.append(dict(plan=plan_str(r.plan), inv=r.investment / M, sw=one["sw_avg"] / M,
                          sw_avg=ev["sw_avg"] / M, shed=ev["shed"],
                          is_garces=r.plan == dict(sorted(ref["plan"].items()))))
        excl.append(r.plan)
        if len(found) > 12:
            break
    out["costmin"][k] = found
    print(f" Escenario {k}: costo optimo = {best / M:.4f} M EUR/ano; {len(found)} plan(es) optimo(s). "
          f"Garces: {plan_str(dict(sorted(ref['plan'].items())))}, inv={ref['inv']}, "
          f"BS={ref['sw']}, BS medio={ref['sw_avg']}")
    for f in found:
        print(f"    {f['plan']:<26} inv={f['inv']:6.2f}  BS(esc)={f['sw']:8.2f}  BS medio={f['sw_avg']:10.2f}"
              f"  racion.(MW)={[round(s, 1) for s in f['shed']]}  {'<= plan de Garces' if f['is_garces'] else ''}")
    sys.stdout.flush()

print("\nEvaluacion de los planes publicados con el despeje de mercado propio")
out["eval"] = {}
for key, ref in GARCES_GARVER.items():
    plan = dict(sorted(ref["plan"].items()))
    ev = evaluate_plan(sysd, plan, scen)
    out["eval"][key] = dict(plan=plan_str(plan), inv=plan_cost(sysd, plan) / M, sw_avg=ev["sw_avg"] / M,
                            sw=[v / M for v in ev["sw"]], shed=ev["shed"], ref=ref.get("sw_avg"))
    print(f"  {key:<10} {plan_str(plan):<26} inv={plan_cost(sysd, plan) / M:6.2f}  "
          f"BS medio={ev['sw_avg'] / M:10.2f} (Garces {ref.get('sw_avg')})  "
          f"BS esc={[round(v / M, 2) for v in ev['sw']]}  racion.={[round(s, 1) for s in ev['shed']]}")

print("\n" + "=" * 110)
print("TABLA V - Garver con contingencia simple (4 escenarios)")
print("=" * 110)
out["cont"] = {}
for line, ref in GARCES_GARVER_CONT.items():
    sc4 = garver_contingency_scenarios(line)
    r = solve_mpec(sysd, sc4, gamma_max=1000.0)
    r1 = solve_single_level(sysd, sc4)
    show(f"Sale {line[0]}-{line[1]} (MPEC)", r, ref)
    show(f"Sale {line[0]}-{line[1]} (un nivel)", r1, ref)
    out["cont"][f"{line[0]}-{line[1]}"] = dict(
        plan=plan_str(r.plan), inv=r.investment / M, sw_avg=r.sw_avg / M, cpu=r.cpu,
        sl_plan=plan_str(r1.plan), sl_inv=r1.investment / M, sl_sw=r1.sw_avg / M, sl_cpu=r1.cpu,
        ref_plan=plan_str(dict(sorted(ref["plan"].items()))), ref_inv=ref["inv"], ref_sw=ref["sw_avg"],
        match=r.plan == dict(sorted(ref["plan"].items())))

json.dump(out, open("resultados_garver.json", "w"), indent=1)
print("\nResultados guardados en resultados_garver.json")
