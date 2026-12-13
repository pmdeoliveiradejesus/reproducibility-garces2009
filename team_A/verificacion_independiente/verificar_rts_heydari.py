"""Verificacion independiente de los planes del IEEE RTS de 24 barras (Garces et
al., 2009, Tablas VIII y X) y de Garver en Heydari y Barforoushi (2024, Tabla 4,
casos 1 y 2), con el LP de mercado de despacho.py (sin MILP, dualidad ni big-M).

Para cada caso:
  1. evalua el plan publicado y lo compara con el bienestar publicado;
  2. recorre su vecindad (agregar una linea, quitar una linea, o cambiar una
     linea por otra, dentro del presupuesto y del maximo por corredor) y
     comprueba que ningun vecino tiene mejor objetivo.

El paso 2 es una condicion necesaria de optimalidad; la optimalidad global la
dan los MILP de validar_rts24.py y validar_heydari.py.

Uso:  python verificar_rts_heydari.py
Salida: ../resultados/independiente_rts_heydari.csv
"""
import csv
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from despacho import Mercado                              # noqa: E402
from tnep.data_rts import get_data as rts                 # noqa: E402
from tnep.data_heydari import get_data as heydari         # noqa: E402

CASOS = [
    ("RTS24 sin contingencias (datos sin redondear)", rts("nc", True),
     {(6, 10): 1, (10, 11): 1, (11, 13): 1, (14, 23): 1}, 742.59, 1e6, "MEUR"),
    ("RTS24 sin contingencias (Tabla VI redondeada)", rts("nc", False),
     {(6, 10): 1, (10, 11): 1, (11, 13): 1, (14, 23): 1}, 742.59, 1e6, "MEUR"),
    ("RTS24 multicontingencia (datos sin redondear)", rts("mc", True),
     {(3, 9): 1, (6, 10): 1, (7, 8): 2, (10, 11): 1, (11, 13): 1, (13, 14): 1}, 717.97, 1e6, "MEUR"),
    ("RTS24 multicontingencia (Tablas VI y IX redondeadas)", rts("mc", False),
     {(3, 9): 1, (6, 10): 1, (7, 8): 2, (10, 11): 1, (11, 13): 1, (13, 14): 1}, 717.97, 1e6, "MEUR"),
    ("Heydari caso 1 (Garver, termicas)", heydari(1),
     {(2, 6): 4, (3, 5): 3}, 462.64, 1e6, "M$"),
    ("Heydari caso 2 (Garver, termicas + eolica)", heydari(2),
     {(2, 6): 4, (3, 5): 2, (4, 6): 2, (5, 6): 2}, 527.62, 1e6, "M$"),
]


def vecinos(M, v):
    """agregar, quitar o cambiar una linea, respetando maximos y presupuesto"""
    out = []
    K = len(v)
    for a in range(K):                      # agregar
        if v[a] < M.max_new[a]:
            u = v.copy(); u[a] += 1; out.append(("+" + M.nombres[a], u))
    for q in range(K):                      # quitar
        if v[q] > 0:
            u = v.copy(); u[q] -= 1; out.append(("-" + M.nombres[q], u))
            for a in range(K):              # cambiar
                if a != q and v[a] < M.max_new[a]:
                    w = u.copy(); w[a] += 1
                    out.append((f"-{M.nombres[q]} +{M.nombres[a]}", w))
    return [(n, u) for n, u in out if float(np.dot(M.costo, u)) <= M.budget + 1e-6]


def main():
    filas = []
    for nombre, data, plan, sw_pub, esc, unidad in CASOS:
        t = time.time()
        M = Mercado(data)
        v = M.plan_a_vector(plan)
        r = M.evaluar(v)
        V = vecinos(M, v)
        mejor_n, mejor_obj = None, -1e30
        for n, u in V:
            o = M.evaluar(u)["obj"]
            if o > mejor_obj:
                mejor_n, mejor_obj = n, o
        ventaja = (r["obj"] - mejor_obj) / esc
        print(f"{nombre}: inv {r['inv']/esc:.2f} | SW {r['esw']/esc:.2f} (publicado {sw_pub}) "
              f"| obj {r['obj']/esc:.4f} | {len(V)} vecinos, mejor vecino '{mejor_n}' "
              f"queda {ventaja:.4f} {unidad}/ano por debajo | {time.time()-t:.0f} s", flush=True)
        filas.append([nombre, M.vector_a_texto(v), round(r["inv"] / esc, 2), round(r["esw"] / esc, 2),
                      sw_pub, round(r["esw"] / esc - sw_pub, 2), round(r["obj"] / esc, 4), len(V),
                      mejor_n, round(ventaja, 4), "Si" if ventaja > 0 else "NO"])
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resultados",
                       "independiente_rts_heydari.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Caso", "Plan publicado", "Inversion", "Bienestar (LP independiente)",
                    "Bienestar publicado", "Diferencia", "Objetivo", "Vecinos evaluados",
                    "Mejor vecino", "Ventaja del plan publicado sobre el mejor vecino",
                    "Plan publicado es optimo local"])
        w.writerows(filas)


if __name__ == "__main__":
    main()
