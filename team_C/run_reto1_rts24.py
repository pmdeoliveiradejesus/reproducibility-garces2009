# -*- coding: utf-8 -*-
"""Reto 1b - Validacion de Garces (2009) en el IEEE RTS-24 (Tablas VIII y X; Quadro 6.9 de la tesis).

Uso:  python run_reto1_rts24.py [base] [costmin] [cont] [multi]
"""
import json
import os
import sys

from tnep_bilevel import (evaluate_plan, plan_cost, plan_str, solve_costmin, solve_mpec,
                          solve_single_level)
from tnep_data import (GARCES_RTS, Scenario, rts24, rts24_multicontingency_scenarios,
                       rts24_scenarios)

M = 1e6
what = set(sys.argv[1:]) or {"base", "costmin", "cont", "multi"}
FILE = "resultados_rts24.json"
out = json.load(open(FILE)) if os.path.exists(FILE) else {}


def srt(p):
    return dict(sorted(p.items()))


def show(tag, r, ref=None):
    line = (f"{tag:<26} plan: {plan_str(r.plan):<44} inv={r.investment / M:6.2f}  "
            f"BS medio={r.sw_avg / M:8.2f}  cpu={r.cpu:7.1f}s gap={r.gap:.1e} [{r.status[:30]}]")
    if ref:
        line += f" | Garces inv={ref['inv']:.2f} BS={ref.get('sw_avg')} " \
                f"{'COINCIDE' if r.plan == srt(ref['plan']) else 'DIFIERE'}"
    print(line); sys.stdout.flush()


def pack(r):
    return dict(plan=plan_str(r.plan), inv=r.investment / M, sw_avg=r.sw_avg / M, cpu=r.cpu,
                gap=r.gap, status=r.status, obj=r.objective / M, nvars=r.nvars, ncons=r.ncons,
                nbin=r.nbin, sw=[v / M for v in r.sw], shed=[float(s) for s in r.shed])


sysd = rts24()
scen = rts24_scenarios()

if "base" in what:
    print("=" * 120 + "\nTABLA VIII - RTS-24 sin contingencias (presupuesto 23 M EUR)\n" + "=" * 120)
    r1 = solve_single_level(sysd, scen, time_limit=1800)
    show("Un nivel (equivalente)", r1, GARCES_RTS["bilevel"])
    out["sl"] = pack(r1)
    r2 = solve_mpec(sysd, scen, gamma_max=1000.0, time_limit=3600)
    show("MPEC bilevel (Gamma=1e3)", r2, GARCES_RTS["bilevel"])
    out["mpec"] = pack(r2)
    print("\nEvaluacion de los planes publicados con el despeje de mercado propio")
    out["eval"] = {}
    for key in ["bilevel", "costmin1", "costmin2", "costmin3"]:
        ref = GARCES_RTS[key]
        ev = evaluate_plan(sysd, srt(ref["plan"]), scen)
        out["eval"][key] = dict(plan=plan_str(srt(ref["plan"])), inv=plan_cost(sysd, ref["plan"]) / M,
                                sw_avg=ev["sw_avg"] / M, sw=[v / M for v in ev["sw"]],
                                shed=[float(s) for s in ev["shed"]], ref=ref["sw_avg"], ref_inv=ref["inv"])
        print(f"  {key:<9} {plan_str(srt(ref['plan'])):<34} inv={plan_cost(sysd, ref['plan']) / M:6.2f} "
              f"BS medio={ev['sw_avg'] / M:9.2f} (Garces {ref['sw_avg']})  "
              f"BS esc={[round(v / M, 2) for v in ev['sw']]} racion.={[round(float(s), 1) for s in ev['shed']]}")
    json.dump(out, open(FILE, "w"), indent=1)

if "costmin" in what:
    print("\nMinimizacion de costos por escenario (optimos empatados)")
    out["costmin"] = {}
    for k, sc in enumerate(scen, start=1):
        ref = GARCES_RTS[f"costmin{k}"]
        found, excl, best = [], [], None
        while len(found) < 8:
            r = solve_costmin(sysd, sc, exclude=excl, time_limit=900)
            if r.status != "optimo":
                print("   ", r.status); break
            best = r.objective if best is None else best
            if r.objective > best * (1 + 1e-7) + 1.0:
                break
            ev = evaluate_plan(sysd, r.plan, scen)
            one = evaluate_plan(sysd, r.plan, [Scenario(1.0, sc.factor)])
            found.append(dict(plan=plan_str(r.plan), inv=r.investment / M, sw=one["sw_avg"] / M,
                              sw_avg=ev["sw_avg"] / M, shed=[float(s) for s in ev["shed"]],
                              is_garces=r.plan == srt(ref["plan"]), cpu=r.cpu))
            excl.append(r.plan)
        out["costmin"][str(k)] = found
        print(f" Escenario {k}: costo optimo={best / M:.4f} M EUR/ano; {len(found)} optimo(s). Garces: "
              f"{plan_str(srt(ref['plan']))}, inv={ref['inv']}, BS={ref['sw']}, BS medio={ref['sw_avg']}")
        for f in found:
            print(f"    {f['plan']:<34} inv={f['inv']:6.2f} BS(esc)={f['sw']:8.2f} BS medio={f['sw_avg']:10.2f} "
                  f"racion.={[round(s, 1) for s in f['shed']]} cpu={f['cpu']:.1f}s"
                  f" {'<= plan de Garces' if f['is_garces'] else ''}")
        sys.stdout.flush()
        json.dump(out, open(FILE, "w"), indent=1)

if "cont" in what:
    print("\n" + "=" * 120 + "\nQUADRO 6.9 (tesis) - RTS-24 con contingencia simple (4 escenarios)\n" + "=" * 120)
    ref69 = {(11, 13): ("6-10, 10-11, 11-13, 14-23", 22.99, 740.39),
             (11, 14): ("6-10, 10-11, 11-13, 14-23", 22.99, 740.24),
             (12, 13): ("6-10, 10-11, 11-13, 14-23", 22.99, 740.00),
             (12, 23): ("5-10, 6-10, 7-8 (2), 10-11, 14-23", 22.81, 713.02),
             (14, 16): ("6-10, 7-8, 10-12, 13-14, 14-16", 22.19, 725.42),
             (15, 24): ("3-9, 6-10, 7-8 (2), 10-12, 13-14", 22.27, 711.89)}
    out["cont"] = {}
    for line, (rp, rinv, rsw) in ref69.items():
        sc4 = rts24_scenarios()
        sc4[0].weight = 0.40
        sc4.append(Scenario(0.10, {}, outage=(line,), name=f"sale {line}"))
        r = solve_single_level(sysd, sc4, time_limit=1200)
        show(f"Sale {line[0]}-{line[1]}", r)
        print(f"{'':<26} Garces: {rp:<44} inv={rinv:6.2f}  BS medio={rsw:8.2f}  "
              f"{'COINCIDE' if plan_str(r.plan) == rp else 'DIFIERE'}")
        d = pack(r); d.update(ref_plan=rp, ref_inv=rinv, ref_sw=rsw, match=plan_str(r.plan) == rp)
        out["cont"][f"{line[0]}-{line[1]}"] = d
        json.dump(out, open(FILE, "w"), indent=1)

if "multi" in what:
    print("\n" + "=" * 120 + "\nTABLA X - RTS-24 multicontingencia (22 escenarios, presupuesto 30 M EUR)\n" + "=" * 120)
    sysd.budget = 30000.0
    sc22 = rts24_multicontingency_scenarios()
    print("  suma de pesos =", round(sum(s.weight for s in sc22), 4))
    ref = GARCES_RTS["multicont"]
    ev = evaluate_plan(sysd, srt(ref["plan"]), sc22)
    print(f"  Plan de Garces evaluado: inv={plan_cost(sysd, ref['plan']) / M:.2f} "
          f"BS medio={ev['sw_avg'] / M:.2f} (Garces {ref['sw_avg']}); racion. max={max(ev['shed']):.1f} MW")
    out["multi_eval"] = dict(inv=plan_cost(sysd, ref["plan"]) / M, sw_avg=ev["sw_avg"] / M,
                             obj=(ev["sw_avg"] - sysd.crf * plan_cost(sysd, ref["plan"])) / M,
                             shed=[float(s) for s in ev["shed"]])
    r = solve_single_level(sysd, sc22, time_limit=2400, mip_gap=1e-5)
    show("Un nivel, 22 escenarios", r, ref)
    out["multi"] = pack(r)
    json.dump(out, open(FILE, "w"), indent=1)
print("\nResultados en", FILE)
