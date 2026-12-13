# -*- coding: utf-8 -*-
"""Validacion de la Tabla 4 de Heydari y Barforoushi (2024), sistema Garver, casos 1-4.

Uso:  python run_heydari2024.py [1 2 3 4] [mpec]
"""
import json
import os
import sys

from heydari2024 import CASES, PAPER, evaluate, pstr, solve

args = [a for a in sys.argv[1:]]
which = [int(a) for a in args if a.isdigit()] or [1, 2, 3, 4]
FILE = "resultados_heydari2024.json"
out = json.load(open(FILE)) if os.path.exists(FILE) else {}

ROWS = [("obj", "Objetivo nivel superior (M$)"), ("sw", "Bienestar social esperado (M$)"),
        ("inv", "Inversion total (M$)"), ("fossil", "Energia fosil esperada (GWh)"),
        ("wind", "Energia eolica esperada (GWh)"), ("cons", "Consumo esperado (GWh)"),
        ("lmp", "LMP medio ($/MWh)"), ("lmp_sd", "Desv. estandar LMP ($/MWh)"), ("cvar", "CVaR (M$)")]


def show(c, r, ev, tag):
    ref = PAPER[c]
    ac, dc = r["plan"]
    same = ac == dict(sorted(ref["ac"].items())) and dc == dict(sorted(ref["dc"].items()))
    print(f"\n=== Caso {CASES[c].name}  [{tag}; {r['status'][:10]}, gap={r['gap']:.1e}, {r['cpu']:.0f} s, "
          f"{r['nvars']} var, {r['nbin']} bin, {r['ncons']} restr.]")
    print(f"  HVAC propio : {pstr(ac):<40} articulo: {pstr(dict(sorted(ref['ac'].items())))}")
    print(f"  HVDC propio : {pstr(dc):<40} articulo: {pstr(dict(sorted(ref['dc'].items())))}"
          f"   -> {'COINCIDE' if same else 'DIFIERE'}")
    ev = dict(ev)
    if CASES[c].beta > 0:
        ev["obj"] = ev["obj"] + CASES[c].beta * ev["cvar"]
    for k, lab in ROWS:
        if k in ref:
            dif = f"{100 * (ev[k] - ref[k]) / ref[k]:+6.2f} %" if ref[k] else "   -"
            print(f"  {lab:<34} propio={ev[k]:10.2f}   articulo={ref[k]:10.2f}   dif={dif}")
    print(f"  racionamiento esperado = {ev['shed']:.2f} GWh; LMP ponderado por horas = {ev['lmp_h']:.2f} "
          f"(desv. {ev['lmp_h_sd']:.2f}); objetivo del solver = {r['obj']:.2f} M$")
    sys.stdout.flush()
    return ev, same


for c in which:
    case = CASES[c]
    r = solve(case, time_limit=1500)
    ev, same = show(c, r, evaluate(case, r["plan"]), "un nivel")
    out[str(c)] = dict(ac=pstr(r["plan"][0]), dc=pstr(r["plan"][1]), match=same, cpu=r["cpu"],
                       status=r["status"], gap=r["gap"], solver_obj=r["obj"], nvars=r["nvars"],
                       nbin=r["nbin"], ncons=r["ncons"], **ev)
    # plan publicado evaluado con el modelo propio
    ref = PAPER[c]
    pub = (dict(sorted(ref["ac"].items())), dict(sorted(ref["dc"].items())))
    evp = evaluate(case, pub)
    if case.beta > 0:
        evp["obj"] += case.beta * evp["cvar"]
    out[str(c) + "_pub"] = evp
    print(f"  Plan PUBLICADO evaluado aqui: objetivo={evp['obj']:.2f} (art. {ref['obj']}), BS={evp['sw']:.2f} "
          f"(art. {ref['sw']}), inv={evp['inv']:.1f}, LMP={evp['lmp']:.1f}/{evp['lmp_sd']:.1f}, "
          f"fosil={evp['fossil']:.1f}, eolica={evp['wind']:.1f}, consumo={evp['cons']:.1f}, CVaR={evp['cvar']:.2f}")
    json.dump(out, open(FILE, "w"), indent=1)
    if "mpec" in args:
        rm = solve(case, mpec=True, time_limit=1500)
        if "plan" in rm:
            evm, samem = show(c, rm, evaluate(case, rm["plan"]), "MPEC")
            out[str(c) + "_mpec"] = dict(ac=pstr(rm["plan"][0]), dc=pstr(rm["plan"][1]), cpu=rm["cpu"],
                                         status=rm["status"], gap=rm["gap"], solver_obj=rm["obj"],
                                         same_as_single=rm["plan"] == r["plan"], **evm)
        else:
            print("  MPEC:", rm["status"]); out[str(c) + "_mpec"] = dict(status=rm["status"], cpu=rm["cpu"])
        json.dump(out, open(FILE, "w"), indent=1)
print("\nResultados en", FILE)
