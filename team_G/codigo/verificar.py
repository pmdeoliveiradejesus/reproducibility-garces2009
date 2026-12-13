"""
verificar.py — pruebas rápidas de que el código reproduce los resultados clave (menos de 1 minuto con HiGHS).
Uso:  python verificar.py [--solver auto|gurobi|highs]
"""
import argparse
import sys
from pathlib import Path

import numpy as np

import reto2 as R
import tnep_bilevel as T
from datos_bilevel import cargar
from tnep_bilevel import resolver_bilevel, x_de_plan

DATOS = Path(__file__).resolve().parent.parent / "datos"
fallas = []


def chequear(nombre, cond, detalle=""):
    print(f"[{'OK' if cond else 'FALLA'}] {nombre} {detalle}", flush=True)
    if not cond:
        fallas.append(nombre)


def cerca(a, b, tol):
    return abs(a - b) <= tol


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="auto", choices=["auto", "gurobi", "highs"])
    T.SOLVER = ap.parse_args().solver

    # 1. Garver binivel (Tabla IV) y equivalencia KKT = un nivel
    s = cargar(DATOS / "garver6_bilevel.xlsx")
    k = resolver_bilevel(s, modo="kkt")
    u = resolver_bilevel(s, modo="unico")
    chequear("Garver binivel: plan", k["texto_ac"] == "2-3, 3-5, 4-6 (3)", k["texto_ac"])
    chequear("Garver binivel: inversión y bienestar", cerca(k["inversion_M"], 25.10, 0.005) and
             cerca(k["sw_prom_M"], 292.71, 0.01), f"{k['inversion_M']:.2f} / {k['sw_prom_M']:.2f}")
    chequear("Garver: objetivo KKT = un nivel", cerca(k["objetivo"], u["objetivo"], 1e-4),
             f"{k['objetivo']:.4f} / {u['objetivo']:.4f}")

    # 2. Tabla X: el plan de un nivel certifica en el MILP KKT con x fijo
    s = cargar(DATOS / "ieee24_multicont.xlsx")
    x = x_de_plan(s, "3-9, 6-10, 7-8 (2), 10-11, 11-13, 13-14")
    a = resolver_bilevel(s, modo="unico", x_fijo=x)
    b = resolver_bilevel(s, modo="kkt", x_fijo=x)
    chequear("RTS multicontingencia: KKT con x fijo = un nivel", cerca(a["objetivo"], b["objetivo"], 1e-3),
             f"{b['objetivo']:.4f} / {a['objetivo']:.4f}")
    chequear("RTS multicontingencia: pesos suman 1", cerca(sum(e.peso for e in s.esc.values()), 1, 1e-9))

    # 3. Los cuatro planes de Heydari (Tabla 4)
    for n in (1, 2, 3, 4):
        s = R.caso(n)
        r = resolver_bilevel(s, modo="unico", gap=1e-6)
        p = R.PAPER_T4[n]
        chequear(f"Heydari caso {n}: plan", r["texto_ac"] == p[1] and r["texto_dc"] == p[2],
                 f"{r['texto_ac']} | {r['texto_dc']} | {r['inversion_M']:.1f} M$")

    # 4. PEM: pesos y momentos de cada bloque
    curva = R.curva_horaria()
    for t in range(1, 6):
        xs = curva.viento_pu[curva.bloque_heydari == t].values
        mu, sd, l3, l4 = R.momentos(xs)
        for esq, m in (("2m+1", 1), ("2m", 1)):
            pts, w3 = R.hong(mu, sd, l3, l4, m, esq)
            w = np.array([p[0] for p in pts] + [w3]); v = np.array([p[1] for p in pts] + [mu])
            z = (v - mu) / sd
            ok = cerca(w.sum(), 1, 1e-9) and cerca(w @ v, mu, 1e-9) and cerca(w @ z ** 2, 1, 1e-9) and \
                cerca(w @ z ** 3, l3, 1e-9) and (esq == "2m" or cerca(w @ z ** 4, l4, 1e-9))
            chequear(f"PEM {esq} bloque {t}: pesos y momentos", ok)

    # 5. Segmentación de la curva: conserva la energía
    c = curva.carga_pu.values
    for met in ("optimo", "igual", "pico"):
        bl = R.segmentar(c, 6, met)
        chequear(f"Segmentación {met}: horas y energía", sum(h for h, _ in bl) == len(c) and
                 cerca(sum(h * l for h, l in bl), c.sum(), 1e-6))

    print(f"\n{'Todo bien' if not fallas else f'{len(fallas)} fallas: {fallas}'}")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
