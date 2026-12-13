"""Datos del caso de Garver en Heydari y Barforoushi (2024), Electric Power
Systems Research 229:110182, Sec. 4.1.1, Tabla 3 y Fig. 2.

  * Bloques de oferta y demanda: tamanos de Garces et al. (2009); precios de la
    Tabla 3 de Heydari (= precios de Garces x 1,1).
  * Factor de demanda 2,2 sobre la curva de duracion de carga (5 bloques).
  * Racionamiento: 10 x precio del primer bloque. Demanda minima: 90 %.
  * CRF: 10 % y 25 anos. Presupuesto: 400 M$. Costos de lineas: Garver (M$).
  * Caso 1: termicas adicionales en las barras 4 y 6 (200/150/150 MW a
    71,5/76/80 $/MWh). Caso 2: parques eolicos de 500 MW en las barras 4 y 6,
    oferta a precio cero; intensidad en la barra 6 = 1,1 x barra 4.
  * Curva de duracion de carga y 6 intensidades de viento por bloque: Fig. 2
    de Heydari, digitalizada (datos_heydari/fig2_digitalizada.json).
"""
import json
import os

from tnep.data_garver import CORRIDORS

COSTOS_GARVER = [40, 38, 60, 20, 68, 20, 40, 31, 30, 59, 20, 48, 63, 30, 61]   # M$

GEN_TERMICAS = [
    (1, [(60, 66.0), (45, 71.5), (45, 74.8)]),
    (3, [(144, 71.5), (108, 74.8), (108, 77.0)]),
    (6, [(240, 77.0), (180, 82.5), (180, 88.0)]),
]
TERMICAS_CASO1 = [
    (4, [(200, 71.5), (150, 76.0), (150, 80.0)]),
    (6, [(200, 71.5), (150, 76.0), (150, 80.0)]),
]
EOLICAS = [(4, [(500, 0.0)]), (6, [(500, 0.0)])]

DEMANDAS = [
    (1, [(72, 123.75), (4, 90.2), (4, 88.0)]),
    (2, [(216, 126.5), (12, 82.5), (12, 79.2)]),
    (3, [(36, 132.0), (2, 88.0), (2, 77.0)]),
    (4, [(144, 121.0), (8, 93.5), (8, 82.5)]),
    (5, [(216, 123.2), (12, 88.0), (12, 83.6)]),
]

FACTOR_DEMANDA = 2.2
_FIG2 = os.path.join(os.path.dirname(__file__), "..", "datos_heydari", "fig2_digitalizada.json")


def bloques_fig2():
    """[(horas, carga_pu, [6 intensidades de viento pu]), ...]"""
    r = json.load(open(_FIG2))
    return [(b["horas"], b["carga"][0], b["viento"]) for b in r["bloques"]]


def crf(i=0.10, n=25):
    return i * (1 + i) ** n / ((1 + i) ** n - 1)


def escenarios(con_viento, bloques=None, viento_bus6=1.1):
    """Escenarios (peso [h], factor de demanda por barra, [], disponibilidad por
    generador). Sin viento: un escenario por bloque. Con viento: 6 por bloque,
    de igual peso (horas del bloque / 6)."""
    bloques = bloques or bloques_fig2()
    sc = []
    n_ter = len(GEN_TERMICAS)
    for horas, carga, viento in bloques:
        fac = {b: FACTOR_DEMANDA * carga for b in range(1, 7)}
        if not con_viento:
            sc.append((horas, fac, [], {}))
        else:
            for wv in viento:
                gf = {n_ter + 1: wv, n_ter + 2: min(1.0, viento_bus6 * wv)}
                sc.append((horas / len(viento), fac, [], gf))
    return sc


def get_data(caso=1, max_por_corredor=4, convencion="total"):
    """caso 1: solo termicas; caso 2: termicas + eolicas.
    convencion 'total': max_por_corredor lineas en total (existentes + nuevas);
    'nuevas': max_por_corredor lineas nuevas ademas de las existentes."""
    corr = [(o, r, x, cap, c, n0) for (o, r, x, cap, _, n0), c in zip(CORRIDORS, COSTOS_GARVER)]
    gens = GEN_TERMICAS + (TERMICAS_CASO1 if caso == 1 else EOLICAS)
    d = dict(
        name=f"Garver - Heydari (2024), caso {caso}",
        buses=[1, 2, 3, 4, 5, 6], slack=1, base_mva=100.0,
        corridors=corr, max_per_corridor=max_por_corredor,
        generators=gens, demands=DEMANDAS,
        scenarios=escenarios(con_viento=(caso == 2)),
        sigma=1.0,                 # los pesos de escenario ya estan en horas
        crf=crf(), budget=400e6, dmin_frac=0.90, shed_mult=10.0, cost_unit=1e6,
    )
    if convencion == "nuevas":
        d["max_new_per_corridor"] = max_por_corredor
    return d


# ---------------------------------------------------------------------------
# Metodologia 2: Point Estimate Method de Hong (1998)
# ---------------------------------------------------------------------------
def escenarios_pem(caso, esquema="2m+1", modo="bloques", viento_bus6=1.1):
    """Escenarios generados con el PEM de Hong a partir de los momentos de la
    distribucion discreta de Heydari (Fig. 2 digitalizada).

    caso 1 (sin viento): variable aleatoria = nivel de carga (5 bloques,
            probabilidad = horas/8760) -> 2 (2m) o 3 (2m+1) puntos.
    caso 2, modo 'bloques': se conservan los 5 bloques de carga y el PEM
            representa el viento de cada bloque (m = 1) -> 10 o 15 escenarios.
    caso 2, modo 'global': PEM conjunto de carga y viento anuales (m = 2,
            supuestos independientes) -> 4 o 5 escenarios.
    Peso de cada escenario = probabilidad PEM x horas."""
    from tnep import pem
    B = bloques_fig2()
    T = sum(b[0] for b in B)
    n_ter = len(GEN_TERMICAS)
    gf = lambda wv: {n_ter + 1: max(0.0, wv), n_ter + 2: min(1.0, max(0.0, viento_bus6 * wv))}
    dem = lambda l: {b: FACTOR_DEMANDA * l for b in range(1, 7)}
    mom_carga = pem.momentos([b[1] for b in B], [b[0] for b in B])
    sc = []
    if caso == 1:
        for (x, p) in pem.puntos([mom_carga], esquema):
            sc.append((p * T, dem(x[0]), [], {}))
    elif modo == "bloques":
        for horas, carga, viento in B:
            mom_w = pem.momentos(viento, [1] * len(viento))
            for (x, p) in pem.puntos([mom_w], esquema):
                sc.append((p * horas, dem(carga), [], gf(x[0])))
    else:   # global
        vals, pr = [], []
        for horas, carga, viento in B:
            for wv in viento:
                vals.append(wv); pr.append(horas / len(viento))
        mom_w = pem.momentos(vals, pr)
        for (x, p) in pem.puntos([mom_carga, mom_w], esquema):
            sc.append((p * T, dem(x[0]), [], gf(x[1])))
    return sc
