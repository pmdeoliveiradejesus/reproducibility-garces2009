# -*- coding: utf-8 -*-
"""
Datos de los sistemas de prueba del Proyecto 4.

Fuente: Garces, Conejo, Garcia-Bertrand y Romero (2009), IEEE Trans. Power Syst. 24(3),
        Tablas I-III (Garver) y VI-VII, IX (IEEE RTS-24);
        Garces Negrete (2010), tesis UNESP Ilha Solteira, Quadro A.3 (lineas del RTS-24).

Unidades: potencia en MW, reactancia en p.u. (base 100 MVA), costos de linea en miles
de euros (10^3 EUR), precios en EUR/MWh.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass
class System:
    name: str
    buses: List[int]
    # corredor: (i, j, reactancia p.u., capacidad MW, costo 10^3 EUR, n0 lineas existentes)
    corridors: List[Tuple[int, int, float, float, float, int]]
    # generadores: barra -> (tamanos de bloque MW, precios de oferta EUR/MWh)
    gens: Dict[int, Tuple[List[float], List[float]]]
    # demandas: barra -> (tamanos de bloque MW, precios de compra EUR/MWh)
    dems: Dict[int, Tuple[List[float], List[float]]]
    ref_bus: int
    max_lines: int = 3            # maximo de lineas (existentes + nuevas) por corredor
    budget: float = 30000.0       # presupuesto de inversion (10^3 EUR)
    dmin_frac: float = 0.90       # consumo minimo = 90 % de la oferta de compra total
    shed_factor: float = 100.0    # costo de racionamiento = 100 x precio del primer bloque
    sigma: float = 8760.0         # horas/ano: hace comparable bienestar horario e inversion anual
    crf: float = 0.10             # anualizacion de Garces (el CRF exacto a 25 anos y 10 % es 0.1102)
    base_mva: float = 100.0


@dataclass
class Scenario:
    weight: float
    factor: Dict[int, float] = field(default_factory=dict)   # barra -> factor de demanda
    outage: Tuple[Tuple[int, int], ...] = ()                  # corredores con 1 linea existente fuera
    name: str = ""
    gen_factor: Dict[int, float] = field(default_factory=dict)  # barra -> factor de capacidad

    def f(self, bus):
        return self.factor.get(bus, 1.0)

    def gf(self, bus):
        return self.gen_factor.get(bus, 1.0)


# --------------------------------------------------------------------------- Garver
def garver() -> System:
    corridors = [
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
    gens = {
        1: ([60, 45, 45], [60, 65, 68]),
        3: ([144, 108, 108], [65, 68, 70]),
        6: ([240, 180, 180], [70, 75, 80]),
    }
    dems = {
        1: ([72, 4, 4], [112.5, 82, 80]),
        2: ([216, 12, 12], [115, 75, 72]),
        3: ([36, 2, 2], [120, 80, 70]),
        4: ([144, 8, 8], [110, 85, 75]),
        5: ([216, 12, 12], [112, 80, 76]),
    }
    return System("Garver-6", [1, 2, 3, 4, 5, 6], corridors, gens, dems, ref_bus=1,
                  budget=30000.0)


def garver_scenarios() -> List[Scenario]:
    """Tabla III de Garces (2009)."""
    return [
        Scenario(0.50, {}, name="E1: base"),
        Scenario(0.25, {2: 1.2, 5: 1.2}, name="E2: +20% barras 2,5"),
        Scenario(0.25, {1: 1.4, 4: 1.4}, name="E3: +40% barras 1,4"),
    ]


def garver_contingency_scenarios(line: Tuple[int, int]) -> List[Scenario]:
    """Tabla V: tres escenarios originales (peso de E1 reducido a 0,40) + contingencia."""
    sc = garver_scenarios()
    sc[0].weight = 0.40
    sc.append(Scenario(0.10, {}, outage=(line,), name=f"E4: sale {line[0]}-{line[1]}"))
    return sc


# --------------------------------------------------------------------------- IEEE RTS-24
def rts24() -> System:
    corridors = [
        (1, 2, 0.0139, 175, 337.89, 1), (1, 3, 0.2112, 175, 6194.65, 1),
        (1, 5, 0.0845, 175, 2477.86, 1), (2, 4, 0.1267, 175, 3716.79, 1),
        (2, 6, 0.1920, 175, 5631.50, 1), (3, 9, 0.1190, 175, 3491.53, 1),
        (3, 24, 0.0839, 400, 9654.00, 1), (4, 9, 0.1037, 175, 3041.01, 1),
        (5, 10, 0.0883, 175, 2590.49, 1), (6, 10, 0.0605, 175, 1802.08, 1),
        (7, 8, 0.0614, 175, 1802.08, 1), (8, 9, 0.1651, 175, 4843.09, 1),
        (8, 10, 0.1651, 175, 4843.09, 1), (9, 11, 0.0839, 400, 9654.00, 1),
        (9, 12, 0.0839, 400, 9654.00, 1), (10, 11, 0.0839, 400, 9654.00, 1),
        (10, 12, 0.0839, 400, 9654.00, 1), (11, 13, 0.0476, 500, 6371.64, 1),
        (11, 14, 0.0418, 500, 5599.32, 1), (12, 13, 0.0476, 500, 6371.64, 1),
        (12, 23, 0.0966, 500, 12936.36, 1), (13, 23, 0.0865, 500, 11584.80, 1),
        (14, 16, 0.0389, 500, 5213.16, 1), (15, 16, 0.0173, 500, 2316.96, 1),
        (15, 21, 0.0490, 500, 6564.72, 2), (15, 24, 0.0519, 500, 6950.88, 1),
        (16, 17, 0.0259, 500, 3475.44, 1), (16, 19, 0.0231, 500, 3089.28, 1),
        (17, 18, 0.0144, 500, 1930.80, 1), (17, 22, 0.1053, 500, 14094.84, 1),
        (18, 21, 0.0259, 500, 3475.44, 2), (19, 20, 0.0396, 500, 5309.70, 2),
        (20, 23, 0.0216, 500, 2896.20, 2), (21, 22, 0.0678, 500, 9074.76, 1),
        # corredores nuevos (Fang y Hill, 2003)
        (1, 8, 0.1344, 175, 2450.00, 0), (2, 8, 0.1267, 175, 2310.00, 0),
        (6, 7, 0.1920, 175, 3500.00, 0), (13, 14, 0.0447, 500, 3720.00, 0),
        (14, 23, 0.0620, 500, 5160.00, 0), (16, 23, 0.0822, 500, 6840.00, 0),
        (19, 23, 0.0606, 500, 5040.00, 0),
    ]
    gens = {
        1: ([230, 173, 173], [95, 97, 98]),
        2: ([230, 173, 173], [96, 99, 100]),
        7: ([360, 270, 270], [96, 98, 100]),
        13: ([709, 532, 532], [80, 82, 85]),
        15: ([258, 193.5, 193.5], [82, 84, 86]),
        16: ([186, 139.5, 139.5], [77, 79, 80]),
        18: ([480, 360, 360], [73, 76, 78]),
        21: ([480, 360, 360], [74, 76, 78]),
        22: ([360, 270, 270], [79, 81, 83]),
        23: ([792, 594, 594], [78, 80, 82]),
    }
    dems = {
        1: ([259, 32.5, 32.5], [99, 80, 78]), 2: ([233, 29, 29], [98, 81, 77]),
        3: ([432, 54, 54], [100, 85, 83]), 4: ([178, 22, 22], [99, 86, 83]),
        5: ([171, 21, 21], [100, 85, 82]), 6: ([326, 41, 41], [99, 85, 81]),
        7: ([300, 37.5, 37.5], [100, 86, 83]), 8: ([411, 51, 51], [93, 85, 82]),
        9: ([420, 52.5, 52.5], [99, 82, 81]), 10: ([468, 58.5, 58.5], [100, 80, 78]),
        13: ([636, 79.5, 79.5], [92, 79, 77]), 14: ([466, 58, 58], [90, 78, 76]),
        15: ([761, 95, 95], [87, 77, 76]), 16: ([240, 30, 30], [84, 75, 73]),
        18: ([799, 100, 100], [91, 76, 72]), 19: ([435, 54, 54], [94, 75, 74]),
        20: ([307, 38.5, 38.5], [95, 80, 77]),
    }
    return System("IEEE RTS-24", list(range(1, 25)), corridors, gens, dems, ref_bus=13,
                  budget=23000.0)


def rts24_scenarios() -> List[Scenario]:
    """Tabla VII de Garces (2009): caso sin contingencias."""
    south = {b: 1.1 for b in range(1, 11)}
    north = {b: 1.2 for b in range(11, 25)}
    return [
        Scenario(0.50, {}, name="E1: base"),
        Scenario(0.25, south, name="E2: +10% sur (1-10)"),
        Scenario(0.25, north, name="E3: +20% norte (11-24)"),
    ]


def rts24_multicontingency_scenarios() -> List[Scenario]:
    """Tabla IX de Garces (2009): 16 escenarios de demanda + 6 de contingencia."""
    SW, SE = [1, 3, 4, 5, 9], [2, 6, 7, 8, 10]
    NE, NW = [13, 14, 19, 20], [15, 16, 18]
    S, N = list(range(1, 11)), list(range(11, 25))

    def fac(*groups):
        d = {}
        for buses, v in groups:
            for b in buses:
                d[b] = v
        return d

    w = 0.0357
    sc = [Scenario(0.25, {}, name="1")]
    defs = [
        fac((SW, 1.1)), fac((SE, 1.1)), fac((NE, 1.2)), fac((NW, 1.2)), fac((S, 1.1)),
        fac((SW, 1.1), (NE, 1.2)), fac((SW, 1.1), (NW, 1.2)),
        fac((SE, 1.1), (NE, 1.2)), fac((SE, 1.1), (NW, 1.2)),
        fac((N, 1.2)), fac((S, 1.1), (NE, 1.2)), fac((S, 1.1), (NW, 1.2)),
        fac((SW, 1.1), (N, 1.2)), fac((SE, 1.1), (N, 1.2)), fac((S, 1.1), (N, 1.2)),
    ]
    for k, d in enumerate(defs):
        sc.append(Scenario(w, d, name=str(k + 2)))
    for k, ln in enumerate([(11, 13), (11, 14), (12, 13), (12, 23), (14, 16), (15, 24)]):
        sc.append(Scenario(w, {}, outage=(ln,), name=str(17 + k)))
    return sc


# Resultados publicados (para validacion) -------------------------------------------
GARCES_GARVER = {
    "bilevel": dict(plan={(3, 5): 1, (2, 3): 1, (4, 6): 3}, inv=25.10, sw_avg=292.71),
    "costmin1": dict(plan={(3, 5): 1, (2, 3): 1, (2, 6): 2}, inv=19.31, sw=275.60, sw_avg=-2613.02),
    "costmin2": dict(plan={(3, 5): 1, (2, 3): 1, (4, 6): 3}, inv=25.10, sw=291.50, sw_avg=292.71),
    "costmin3": dict(plan={(3, 5): 1, (2, 6): 1, (4, 6): 2}, inv=21.24, sw=286.62, sw_avg=-423.57),
    "basico": dict(plan={(3, 5): 1, (4, 6): 3}, inv=21.24, sw_avg=-507.84),
}
GARCES_GARVER_CONT = {
    (1, 2): dict(plan={(2, 3): 1, (3, 5): 1, (4, 6): 3}, inv=25.10, sw_avg=292.71),
    (1, 4): dict(plan={(2, 3): 1, (3, 5): 1, (4, 6): 3}, inv=25.10, sw_avg=292.71),
    (1, 5): dict(plan={(1, 5): 1, (2, 3): 1, (3, 5): 1, (4, 6): 3}, inv=28.96, sw_avg=292.72),
    (2, 3): dict(plan={(2, 3): 1, (3, 5): 1, (4, 6): 3}, inv=25.10, sw_avg=292.53),
    (2, 4): dict(plan={(2, 3): 1, (3, 5): 1, (4, 6): 3}, inv=25.10, sw_avg=292.71),
    (3, 5): dict(plan={(2, 3): 1, (3, 5): 2, (4, 6): 3}, inv=28.96, sw_avg=292.70),
}
GARCES_RTS = {
    "bilevel": dict(plan={(6, 10): 1, (10, 11): 1, (11, 13): 1, (14, 23): 1}, inv=22.99, sw_avg=742.59),
    "costmin1": dict(plan={(6, 7): 1, (7, 8): 1, (13, 14): 1}, inv=9.02, sw=587.83, sw_avg=-2430.44),
    "costmin2": dict(plan={(6, 7): 2, (7, 8): 1, (2, 8): 1, (11, 13): 1}, inv=17.48, sw=606.54, sw_avg=687.17),
    "costmin3": dict(plan={(6, 10): 1, (7, 8): 2, (13, 14): 1}, inv=9.13, sw=621.62, sw_avg=-1399.75),
    "multicont": dict(plan={(3, 9): 1, (6, 10): 1, (7, 8): 2, (10, 11): 1, (11, 13): 1, (13, 14): 1},
                      inv=28.64, sw_avg=717.97),
}
