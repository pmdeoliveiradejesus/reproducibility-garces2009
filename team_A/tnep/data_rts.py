"""Datos del IEEE RTS de 24 barras segun Garces et al. (2009), Tablas VI, VII y IX,
y Garces Negrete (2010, tesis doctoral UNESP), Quadro A.3 (lineas y costos).
"""

# Quadro A.3 (tesis): (desde, hasta, reactancia pu, capacidad MW, costo 10^3 EUR, existentes)
CORRIDORS = [
    (1, 2, 0.0139, 175, 337.89, 1),
    (1, 3, 0.2112, 175, 6194.65, 1),
    (1, 5, 0.0845, 175, 2477.86, 1),
    (2, 4, 0.1267, 175, 3716.79, 1),
    (2, 6, 0.1920, 175, 5631.50, 1),
    (3, 9, 0.1190, 175, 3491.53, 1),
    (3, 24, 0.0839, 400, 9654.00, 1),
    (4, 9, 0.1037, 175, 3041.01, 1),
    (5, 10, 0.0883, 175, 2590.49, 1),
    (6, 10, 0.0605, 175, 1802.08, 1),
    (7, 8, 0.0614, 175, 1802.08, 1),
    (8, 9, 0.1651, 175, 4843.09, 1),
    (8, 10, 0.1651, 175, 4843.09, 1),
    (9, 11, 0.0839, 400, 9654.00, 1),
    (9, 12, 0.0839, 400, 9654.00, 1),
    (10, 11, 0.0839, 400, 9654.00, 1),
    (10, 12, 0.0839, 400, 9654.00, 1),
    (11, 13, 0.0476, 500, 6371.64, 1),
    (11, 14, 0.0418, 500, 5599.32, 1),
    (12, 13, 0.0476, 500, 6371.64, 1),
    (12, 23, 0.0966, 500, 12936.36, 1),
    (13, 23, 0.0865, 500, 11584.80, 1),
    (14, 16, 0.0389, 500, 5213.16, 1),
    (15, 16, 0.0173, 500, 2316.96, 1),
    (15, 21, 0.0490, 500, 6564.72, 2),
    (15, 24, 0.0519, 500, 6950.88, 1),
    (16, 17, 0.0259, 500, 3475.44, 1),
    (16, 19, 0.0231, 500, 3089.28, 1),
    (17, 18, 0.0144, 500, 1930.80, 1),
    (17, 22, 0.1053, 500, 14094.84, 1),
    (18, 21, 0.0259, 500, 3475.44, 2),
    (19, 20, 0.0396, 500, 5309.70, 2),
    (20, 23, 0.0216, 500, 2896.20, 2),
    (21, 22, 0.0678, 500, 9074.76, 1),
    # corredores nuevos (Fang y Hill, 2003)
    (1, 8, 0.1344, 175, 2450.00, 0),
    (2, 8, 0.1267, 175, 2310.00, 0),
    (6, 7, 0.1920, 175, 3500.00, 0),
    (13, 14, 0.0447, 500, 3720.00, 0),
    (14, 23, 0.0620, 500, 5160.00, 0),
    (16, 23, 0.0822, 500, 6840.00, 0),
    (19, 23, 0.0606, 500, 5040.00, 0),
]

# Tabla VI del articulo
GENERATORS = [
    (1, [(230, 95), (173, 97), (173, 98)]),
    (2, [(230, 96), (173, 99), (173, 100)]),
    (7, [(360, 96), (270, 98), (270, 100)]),
    (13, [(709, 80), (532, 82), (532, 85)]),
    (15, [(258, 82), (193.5, 84), (193.5, 86)]),
    (16, [(186, 77), (139.5, 79), (139.5, 80)]),
    (18, [(480, 73), (360, 76), (360, 78)]),
    (21, [(480, 74), (360, 76), (360, 78)]),
    (22, [(360, 79), (270, 81), (270, 83)]),
    (23, [(792, 78), (594, 80), (594, 82)]),
]

DEMANDS = [
    (1, [(259, 99), (32.5, 80), (32.5, 78)]),
    (2, [(233, 98), (29, 81), (29, 77)]),
    (3, [(432, 100), (54, 85), (54, 83)]),
    (4, [(178, 99), (22, 86), (22, 83)]),
    (5, [(171, 100), (21, 85), (21, 82)]),
    (6, [(326, 99), (41, 85), (41, 81)]),
    (7, [(300, 100), (37.5, 86), (37.5, 83)]),
    (8, [(411, 93), (51, 85), (51, 82)]),
    (9, [(420, 99), (52.5, 82), (52.5, 81)]),
    (10, [(468, 100), (58.5, 80), (58.5, 78)]),
    (13, [(636, 92), (79.5, 79), (79.5, 77)]),
    (14, [(466, 90), (58, 78), (58, 76)]),
    (15, [(761, 87), (95, 77), (95, 76)]),
    (16, [(240, 84), (30, 75), (30, 73)]),
    (18, [(799, 91), (100, 76), (100, 72)]),
    (19, [(435, 94), (54, 75), (54, 74)]),
    (20, [(307, 95), (38.5, 80), (38.5, 77)]),
]

BUSES = list(range(1, 25))
LOW = list(range(1, 11))       # barras 1-10
HIGH = list(range(11, 25))     # barras 11-24
NW, NE = [15, 16, 18], [13, 14, 19, 20]
SW, SE = [1, 3, 4, 5, 9], [2, 6, 7, 8, 10]


def fac(*pairs):
    """fac((1.1, LOW), (1.0, HIGH)) -> {barra: factor}"""
    d = {b: 1.0 for b in BUSES}
    for f, buses in pairs:
        for b in buses:
            d[b] = f
    return d


# Tabla VII: caso sin contingencias
SCENARIOS_NC = [
    (0.50, fac(), []),
    (0.25, fac((1.1, LOW), (1.0, HIGH)), []),
    (0.25, fac((1.0, LOW), (1.2, HIGH)), []),
]

# Tabla IX: caso multicontingencia (22 escenarios)
_w = 0.0357
SCENARIOS_MC = [
    (0.25, fac(), []),
    (_w, fac((1.1, SW)), []),
    (_w, fac((1.1, SE)), []),
    (_w, fac((1.2, NE)), []),
    (_w, fac((1.2, NW)), []),
    (_w, fac((1.1, LOW)), []),
    (_w, fac((1.1, SW), (1.2, NE)), []),
    (_w, fac((1.1, SW), (1.2, NW)), []),
    (_w, fac((1.1, SE), (1.2, NE)), []),
    (_w, fac((1.1, SE), (1.2, NW)), []),
    (_w, fac((1.2, HIGH)), []),
    (_w, fac((1.1, LOW), (1.2, NE)), []),
    (_w, fac((1.1, LOW), (1.2, NW)), []),
    (_w, fac((1.1, SW), (1.2, HIGH)), []),
    (_w, fac((1.1, SE), (1.2, HIGH)), []),
    (_w, fac((1.1, LOW), (1.2, HIGH)), []),
    (_w, fac(), [(11, 13)]),
    (_w, fac(), [(11, 14)]),
    (_w, fac(), [(12, 13)]),
    (_w, fac(), [(12, 23)]),
    (_w, fac(), [(14, 16)]),
    (_w, fac(), [(15, 24)]),
]


# ---------------------------------------------------------------------------
# Bloques sin redondear
# ---------------------------------------------------------------------------
# La Tabla VI publica los bloques redondeados. Cada generador y cada carga vale
# 3 veces su valor en el IEEE RTS, repartido 40/30/30 % (generadores) y
# 80/10/10 % (demandas); p. ej. la barra 1: 3 x 108 MW = 324 MW -> 259,2 / 32,4 /
# 32,4 MW, que la tabla imprime como 259 / 32,5 / 32,5. Con los bloques sin
# redondear, y el peso 0,0357 de la Tabla IX entendido como 0,75/21, el modelo
# reproduce al centimo de millon los bienestares de las Tablas VIII y X.
GEN_RTS = {1: 192, 2: 192, 7: 300, 13: 591, 15: 215, 16: 155, 18: 400, 21: 400,
           22: 300, 23: 660}                                   # MW, IEEE RTS
CARGA_RTS = {1: 108, 2: 97, 3: 180, 4: 74, 5: 71, 6: 136, 7: 125, 8: 171, 9: 175,
             10: 195, 13: 265, 14: 194, 15: 317, 16: 100, 18: 333, 19: 181, 20: 128}

GENERATORS_EXACT = [(b, [(3 * GEN_RTS[b] * f, p) for f, (_, p) in zip((0.4, 0.3, 0.3), bl)])
                    for b, bl in GENERATORS]
DEMANDS_EXACT = [(b, [(3 * CARGA_RTS[b] * f, p) for f, (_, p) in zip((0.8, 0.1, 0.1), bl)])
                 for b, bl in DEMANDS]
SCENARIOS_MC_EXACT = [((0.25 if i == 0 else 0.75 / 21),) + tuple(e[1:])
                      for i, e in enumerate(SCENARIOS_MC)]


def get_data(case="nc", exacto=False):
    """exacto=False: bloques y pesos tal como se publican (Tablas VI y IX).
    exacto=True : bloques sin redondear y pesos 0,75/21 (ver nota arriba)."""
    d = _get_data(case)
    if exacto:
        d["generators"], d["demands"] = GENERATORS_EXACT, DEMANDS_EXACT
        if case != "nc":
            d["scenarios"] = SCENARIOS_MC_EXACT
    return d


def _get_data(case="nc"):
    return dict(
        name="IEEE RTS 24 barras",
        buses=BUSES,
        slack=13,
        base_mva=100.0,
        corridors=CORRIDORS,
        max_per_corridor=3,
        generators=GENERATORS,
        demands=DEMANDS,
        scenarios=SCENARIOS_NC if case == "nc" else SCENARIOS_MC,
        sigma=8760.0,
        crf=0.10,
        budget=23e6 if case == "nc" else 30e6,
        dmin_frac=0.90,
        shed_mult=100.0,
        cost_unit=1e3,
    )
