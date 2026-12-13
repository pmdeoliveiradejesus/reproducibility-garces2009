"""Datos del sistema de Garver de 6 barras, segun Garces et al. (2009),
IEEE Trans. Power Syst. 24(3):1513-1522, Tablas I, II y III.
"""

# Tabla I: (desde, hasta, reactancia [pu], capacidad [MW], costo [10^3 EUR], lineas existentes)
CORRIDORS = [
    (1, 2, 0.40, 100, 7723.20, 1),
    (1, 3, 0.38, 100, 7337.04, 0),
    (1, 4, 0.60, 80, 11584.80, 1),
    (1, 5, 0.20, 100, 3861.60, 1),
    (1, 6, 0.68, 70, 13129.44, 0),
    (2, 3, 0.20, 100, 3861.60, 1),
    (2, 4, 0.40, 100, 7723.20, 1),
    (2, 5, 0.31, 100, 5985.48, 0),
    (2, 6, 0.30, 100, 5792.40, 0),
    (3, 4, 0.59, 82, 11391.72, 0),
    (3, 5, 0.20, 100, 3861.60, 1),
    (3, 6, 0.48, 100, 9267.84, 0),
    (4, 5, 0.63, 75, 12164.04, 0),
    (4, 6, 0.30, 100, 5792.40, 0),
    (5, 6, 0.61, 78, 11777.88, 0),
]

# Tabla II: generadores (barra, [(tamano MW, precio EUR/MWh), ...])
GENERATORS = [
    (1, [(60, 60), (45, 65), (45, 68)]),
    (3, [(144, 65), (108, 68), (108, 70)]),
    (6, [(240, 70), (180, 75), (180, 80)]),
]

# Tabla II: demandas (barra, [(tamano MW, precio EUR/MWh), ...])
DEMANDS = [
    (1, [(72, 112.5), (4, 82), (4, 80)]),
    (2, [(216, 115), (12, 75), (12, 72)]),
    (3, [(36, 120), (2, 80), (2, 70)]),
    (4, [(144, 110), (8, 85), (8, 75)]),
    (5, [(216, 112), (12, 80), (12, 76)]),
]

# Tabla III: (peso, {barra: factor de demanda}, lineas fuera de servicio)
SCENARIOS = [
    (0.50, {1: 1, 2: 1, 3: 1, 4: 1, 5: 1}, []),
    (0.25, {1: 1, 3: 1, 4: 1, 2: 1.2, 5: 1.2}, []),
    (0.25, {2: 1, 3: 1, 5: 1, 1: 1.4, 4: 1.4}, []),
]


def get_data():
    return dict(
        name="Garver 6 barras",
        buses=[1, 2, 3, 4, 5, 6],
        slack=1,
        base_mva=100.0,
        corridors=CORRIDORS,
        max_per_corridor=3,
        generators=GENERATORS,
        demands=DEMANDS,
        scenarios=SCENARIOS,
        sigma=8760.0,        # horas/ano
        crf=0.10,            # factor de recuperacion de capital
        budget=30e6,         # EUR
        dmin_frac=0.90,      # demanda minima = 90% de la oferta total de compra
        shed_mult=100.0,     # costo de racionamiento = 100 x precio del primer bloque
        cost_unit=1e3,       # los costos de la Tabla I estan en 10^3 EUR
    )
