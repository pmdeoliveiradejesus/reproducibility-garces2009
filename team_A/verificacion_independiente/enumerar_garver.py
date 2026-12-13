"""Verificacion independiente de las Tablas IV y V de Garces et al. (2009) por
enumeracion exhaustiva: se recorren TODOS los planes de expansion de Garver que
caben en el presupuesto (2752) y cada uno se evalua con el LP de mercado de
despacho.py. No interviene la reformulacion MILP (ni dualidad ni big-M).

Uso:  python enumerar_garver.py
Salida: ../resultados/independiente_garver.csv
"""
import csv
import itertools
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from despacho import Mercado                      # noqa: E402
from tnep.data_garver import get_data, SCENARIOS  # noqa: E402

ART_IV = ("2-3, 3-5, 4-6 (3)", 25.10, 292.71)
ART_V = {(1, 2): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71), (1, 4): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71),
         (1, 5): ("1-5, 2-3, 3-5, 4-6 (3)", 28.96, 292.72), (2, 3): ("2-3, 3-5, 4-6 (3)", 25.10, 292.53),
         (2, 4): ("2-3, 3-5, 4-6 (3)", 25.10, 292.71), (3, 5): ("2-3, 3-5 (2), 4-6 (3)", 28.96, 292.70)}
ART_CMIN = {1: ("2-3, 2-6 (2), 3-5", 19.31), 2: ("2-3, 3-5, 4-6 (3)", 25.10), 3: ("2-6, 3-5, 4-6 (2)", 21.24)}


def planes(M):
    """todos los vectores de lineas nuevas dentro del presupuesto"""
    out = []

    def rec(k, v, resto):
        if k == len(M.costo):
            out.append(np.array(v))
            return
        for n in range(M.max_new[k] + 1):
            if n * M.costo[k] <= resto + 1e-6:
                rec(k + 1, v + [n], resto - n * M.costo[k])
    rec(0, [], M.budget)
    return out


def mejores(M, P, escenarios):
    vals = sorted(((M.evaluar(v, escenarios)["obj"], i) for i, v in enumerate(P)), reverse=True)
    return vals


def main():
    M = Mercado(get_data())
    P = planes(M)
    filas = []
    print(f"Planes dentro del presupuesto: {len(P)}")

    # ---------------- Tabla IV: binivel con 3 escenarios ----------------
    t = time.time()
    vals = mejores(M, P, SCENARIOS)
    (o1, i1), (o2, i2) = vals[0], vals[1]
    r = M.evaluar(P[i1], SCENARIOS)
    print(f"Tabla IV  mejor: {M.vector_a_texto(P[i1])} | inv {r['inv']/1e6:.2f} | SW {r['esw']/1e6:.2f} "
          f"| obj {o1/1e6:.4f} | 2o mejor: {M.vector_a_texto(P[i2])} (obj {o2/1e6:.4f}) | {time.time()-t:.0f} s")
    filas.append(["Tabla IV binivel", ART_IV[0], ART_IV[1], ART_IV[2], M.vector_a_texto(P[i1]),
                  round(r["inv"] / 1e6, 2), round(r["esw"] / 1e6, 2), round(o1 / 1e6, 4),
                  M.vector_a_texto(P[i2]), round((o1 - o2) / 1e6, 4)])

    # ---------------- Tabla V: una contingencia simple ----------------
    base = {b: 1 for b in range(1, 6)}
    for cont, art in ART_V.items():
        esc = [(0.40, SCENARIOS[0][1], []), (0.25, SCENARIOS[1][1], []),
               (0.25, SCENARIOS[2][1], []), (0.10, base, [cont])]
        vals = mejores(M, P, esc)
        (o1, i1), (o2, i2) = vals[0], vals[1]
        r = M.evaluar(P[i1], esc)
        print(f"Tabla V {cont}  mejor: {M.vector_a_texto(P[i1])} | inv {r['inv']/1e6:.2f} | SW {r['esw']/1e6:.2f} "
              f"| 2o: {M.vector_a_texto(P[i2])} (dif {(o1-o2)/1e6:.4f})")
        filas.append([f"Tabla V, linea {cont[0]}-{cont[1]} fuera", art[0], art[1], art[2],
                      M.vector_a_texto(P[i1]), round(r["inv"] / 1e6, 2), round(r["esw"] / 1e6, 2),
                      round(o1 / 1e6, 4), M.vector_a_texto(P[i2]), round((o1 - o2) / 1e6, 4)])

    # ---------------- minimo costo por escenario: todos los optimos ----------------
    for w, sc in enumerate(SCENARIOS, start=1):
        costo = []
        for v in P:
            rac = -M.despacho(M.total(v), sc[1], solo_racionamiento=True)[0]   # EUR/h
            costo.append(M.crf * float(np.dot(M.costo, v)) + M.sigma * rac)
        costo = np.array(costo)
        opt = costo.min()
        emp = [i for i in range(len(P)) if costo[i] <= opt + 1e-3]
        nombres = [M.vector_a_texto(P[i]) for i in emp]
        print(f"Minimo costo esc. {w}: {len(emp)} plan(es) optimo(s), inv "
              f"{np.dot(M.costo, P[emp[0]])/1e6:.2f}: {nombres} | articulo: {ART_CMIN[w][0]}")
        filas.append([f"Minimo costo esc. {w}", ART_CMIN[w][0], ART_CMIN[w][1], "",
                      " | ".join(nombres), round(float(np.dot(M.costo, P[emp[0]])) / 1e6, 2), "", "",
                      f"{len(emp)} optimos empatados", ""])

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resultados", "independiente_garver.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Caso", "Plan articulo", "Inv. art. [MEUR]", "SW art. [MEUR]", "Mejor plan (enumeracion)",
                    "Inversion [MEUR]", "SW promedio [MEUR]", "Objetivo [MEUR]", "Segundo mejor plan",
                    "Ventaja sobre el segundo [MEUR/ano]"])
        w.writerows(filas)


if __name__ == "__main__":
    main()
