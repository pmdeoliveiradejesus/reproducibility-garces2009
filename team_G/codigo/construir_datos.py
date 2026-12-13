"""
construir_datos.py — Arma las bases de datos (Excel) del modelo bilevel
=======================================================================
Fuente única de los datos: Garcés, Conejo, García-Bertrand y Romero (2009),
"A Bilevel Approach to Transmission Expansion Planning Within a Market
Environment", IEEE Trans. Power Syst. 24(3), Tablas I-III y VI-IX, y la tesis
de Garcés (UNESP, 2010), Quadro A.3 (líneas del IEEE RTS).

Genera en ../datos/:
  garver6_bilevel.xlsx   Garver 6 barras: 3 escenarios de demanda (Tabla III)
  ieee24_bilevel.xlsx    IEEE RTS 24 barras: 3 escenarios (Tabla VII)
  ieee24_multicont.xlsx  IEEE RTS 24 barras: 22 escenarios con contingencias (Tabla IX)

Hojas de cada libro (mismo formato para cualquier sistema):
  parametros  nombre, Sbase_MVA, barra_ref, sigma_h, factor_anualidad, presupuesto_k,
              M_rad, Gamma, theta_max_rad, fraccion_dmin, mult_deslastre
  lineas      desde, hasta, x_pu, Pmax_MW, costo_k (por circuito), n_existentes, n_max
  generacion  barra, bloque, P_MW, precio
  demanda     barra, bloque, P_MW, precio
  escenarios  escenario, peso, contingencia ("i-j" = sale un circuito existente; vacío = ninguna)
  coef_demanda escenario, barra, coef   (factor que multiplica los bloques de demanda)
"""
from pathlib import Path

import pandas as pd

DATOS = Path(__file__).resolve().parent.parent / "datos"


def _bloques(tabla):
    filas = []
    for barra, (tam, pre) in tabla.items():
        for h, (p, c) in enumerate(zip(tam, pre), start=1):
            filas.append(dict(barra=barra, bloque=h, P_MW=p, precio=c))
    return pd.DataFrame(filas)


def _coef(escenarios_coef, barras):
    """escenarios_coef: {w: {barra: coef}} (barras no listadas -> 1)."""
    return pd.DataFrame([dict(escenario=w, barra=b, coef=c.get(b, 1.0))
                         for w, c in escenarios_coef.items() for b in barras])


def _guardar(archivo, par, lineas, gen, dem, esc, coef):
    with pd.ExcelWriter(DATOS / archivo) as xw:
        pd.DataFrame(list(par.items()), columns=["parametro", "valor"]).to_excel(xw, sheet_name="parametros", index=False)
        lineas.to_excel(xw, sheet_name="lineas", index=False)
        gen.to_excel(xw, sheet_name="generacion", index=False)
        dem.to_excel(xw, sheet_name="demanda", index=False)
        esc.to_excel(xw, sheet_name="escenarios", index=False)
        coef.to_excel(xw, sheet_name="coef_demanda", index=False)
    print("escrito", DATOS / archivo)


PARAM_COMUNES = dict(Sbase_MVA=100, sigma_h=8760, factor_anualidad=0.10, M_rad=1000, Gamma=1000,
                     theta_max_rad=3.14159265, fraccion_dmin=0.90, mult_deslastre=100)


# ---------------------------------------------------------------------------
# Garver 6 barras (Tablas I, II y III)
# ---------------------------------------------------------------------------
def garver():
    tabla1 = [  # desde, hasta, x, Pmax, costo [10^3 EUR]
        (1, 2, 0.40, 100, 7723.20), (1, 3, 0.38, 100, 7337.04), (1, 4, 0.60, 80, 11584.80),
        (1, 5, 0.20, 100, 3861.60), (1, 6, 0.68, 70, 13129.44), (2, 3, 0.20, 100, 3861.60),
        (2, 4, 0.40, 100, 7723.20), (2, 5, 0.31, 100, 5985.48), (2, 6, 0.30, 100, 5792.40),
        (3, 4, 0.59, 82, 11391.72), (3, 5, 0.20, 100, 3861.60), (3, 6, 0.48, 100, 9267.84),
        (4, 5, 0.63, 75, 12164.04), (4, 6, 0.30, 100, 5792.40), (5, 6, 0.61, 78, 11777.88)]
    existentes = {(1, 2), (1, 4), (1, 5), (2, 3), (2, 4), (3, 5)}       # red base de Garver (Fig. 1)
    lineas = pd.DataFrame([dict(desde=i, hasta=j, x_pu=x, Pmax_MW=p, costo_k=c,
                                n_existentes=int((i, j) in existentes), n_max=3)
                           for i, j, x, p, c in tabla1])
    gen = _bloques({1: ([60, 45, 45], [60, 65, 68]),
                    3: ([144, 108, 108], [65, 68, 70]),
                    6: ([240, 180, 180], [70, 75, 80])})
    dem = _bloques({1: ([72, 4, 4], [112.5, 82, 80]),
                    2: ([216, 12, 12], [115, 75, 72]),
                    3: ([36, 2, 2], [120, 80, 70]),
                    4: ([144, 8, 8], [110, 85, 75]),
                    5: ([216, 12, 12], [112, 80, 76])})
    barras = range(1, 7)
    coefs = {1: {}, 2: {2: 1.2, 5: 1.2}, 3: {1: 1.4, 4: 1.4}}
    par = dict(nombre="Garver 6 barras - bilevel (Garces et al., 2009)", barra_ref=1,
               presupuesto_k=30000, **PARAM_COMUNES)
    esc = pd.DataFrame(dict(escenario=[1, 2, 3], peso=[0.50, 0.25, 0.25], contingencia=["", "", ""]))
    _guardar("garver6_bilevel.xlsx", par, lineas, gen, dem, esc, _coef(coefs, barras))


# ---------------------------------------------------------------------------
# IEEE RTS 24 barras (tesis Quadro A.3; paper Tablas VI, VII y IX)
# ---------------------------------------------------------------------------
RTS_LINEAS = [  # desde, hasta, Pmax, x, costo [10^3 EUR], n existentes
    (1, 2, 175, 0.0139, 337.89, 1), (1, 3, 175, 0.2112, 6194.65, 1), (1, 5, 175, 0.0845, 2477.86, 1),
    (2, 4, 175, 0.1267, 3716.79, 1), (2, 6, 175, 0.1920, 5631.50, 1), (3, 9, 175, 0.1190, 3491.53, 1),
    (3, 24, 400, 0.0839, 9654.00, 1), (4, 9, 175, 0.1037, 3041.01, 1), (5, 10, 175, 0.0883, 2590.49, 1),
    (6, 10, 175, 0.0605, 1802.08, 1), (7, 8, 175, 0.0614, 1802.08, 1), (8, 9, 175, 0.1651, 4843.09, 1),
    (8, 10, 175, 0.1651, 4843.09, 1), (9, 11, 400, 0.0839, 9654.00, 1), (9, 12, 400, 0.0839, 9654.00, 1),
    (10, 11, 400, 0.0839, 9654.00, 1), (10, 12, 400, 0.0839, 9654.00, 1), (11, 13, 500, 0.0476, 6371.64, 1),
    (11, 14, 500, 0.0418, 5599.32, 1), (12, 13, 500, 0.0476, 6371.64, 1), (12, 23, 500, 0.0966, 12936.36, 1),
    (13, 23, 500, 0.0865, 11584.80, 1), (14, 16, 500, 0.0389, 5213.16, 1), (15, 16, 500, 0.0173, 2316.96, 1),
    (15, 21, 500, 0.0490, 6564.72, 2), (15, 24, 500, 0.0519, 6950.88, 1), (16, 17, 500, 0.0259, 3475.44, 1),
    (16, 19, 500, 0.0231, 3089.28, 1), (17, 18, 500, 0.0144, 1930.80, 1), (17, 22, 500, 0.1053, 14094.84, 1),
    (18, 21, 500, 0.0259, 3475.44, 2), (19, 20, 500, 0.0396, 5309.70, 2), (20, 23, 500, 0.0216, 2896.20, 2),
    (21, 22, 500, 0.0678, 9074.76, 1),
    # corredores nuevos
    (1, 8, 175, 0.1344, 2450.00, 0), (2, 8, 175, 0.1267, 2310.00, 0), (6, 7, 175, 0.1920, 3500.00, 0),
    (13, 14, 500, 0.0447, 3720.00, 0), (14, 23, 500, 0.0620, 5160.00, 0), (16, 23, 500, 0.0822, 6840.00, 0),
    (19, 23, 500, 0.0606, 5040.00, 0)]

RTS_GEN = {1: ([230, 173, 173], [95, 97, 98]), 2: ([230, 173, 173], [96, 99, 100]),
           7: ([360, 270, 270], [96, 98, 100]), 13: ([709, 532, 532], [80, 82, 85]),
           15: ([258, 193.5, 193.5], [82, 84, 86]), 16: ([186, 139.5, 139.5], [77, 79, 80]),
           18: ([480, 360, 360], [73, 76, 78]), 21: ([480, 360, 360], [74, 76, 78]),
           22: ([360, 270, 270], [79, 81, 83]), 23: ([792, 594, 594], [78, 80, 82])}

RTS_DEM = {1: ([259, 32.5, 32.5], [99, 80, 78]), 2: ([233, 29, 29], [98, 81, 77]),
           3: ([432, 54, 54], [100, 85, 83]), 4: ([178, 22, 22], [99, 86, 83]),
           5: ([171, 21, 21], [100, 85, 82]), 6: ([326, 41, 41], [99, 85, 81]),
           7: ([300, 37.5, 37.5], [100, 86, 83]), 8: ([411, 51, 51], [93, 85, 82]),
           9: ([420, 52.5, 52.5], [99, 82, 81]), 10: ([468, 58.5, 58.5], [100, 80, 78]),
           13: ([636, 79.5, 79.5], [92, 79, 77]), 14: ([466, 58, 58], [90, 78, 76]),
           15: ([761, 95, 95], [87, 77, 76]), 16: ([240, 30, 30], [84, 75, 73]),
           18: ([799, 100, 100], [91, 76, 72]), 19: ([435, 54, 54], [94, 75, 74]),
           20: ([307, 38.5, 38.5], [95, 80, 77])}

# zonas de crecimiento de la demanda (Sección IV-B)
NO, NE = [15, 16, 18], [13, 14, 19, 20]
SO, SE = [1, 3, 4, 5, 9], [2, 6, 7, 8, 10]


def _zonas(**z):
    """_zonas(SO=1.1, NE=1.2) -> {barra: coef}"""
    nombres = dict(NO=NO, NE=NE, SO=SO, SE=SE)
    return {b: c for k, c in z.items() for b in nombres[k]}


def rts():
    lineas = pd.DataFrame([dict(desde=i, hasta=j, x_pu=x, Pmax_MW=p, costo_k=c, n_existentes=n, n_max=3)
                           for i, j, p, x, c, n in RTS_LINEAS])
    gen, dem = _bloques(RTS_GEN), _bloques(RTS_DEM)
    barras = range(1, 25)

    # Tabla VII: sin contingencias
    coefs = {1: {}, 2: {b: 1.1 for b in range(1, 11)}, 3: {b: 1.2 for b in range(11, 25)}}
    esc = pd.DataFrame(dict(escenario=[1, 2, 3], peso=[0.50, 0.25, 0.25], contingencia=["", "", ""]))
    par = dict(nombre="IEEE RTS 24 barras - bilevel sin contingencias (Garces et al., 2009)", barra_ref=13,
               presupuesto_k=23000, **PARAM_COMUNES)
    _guardar("ieee24_bilevel.xlsx", par, lineas, gen, dem, esc, _coef(coefs, barras))

    # Tabla IX: 16 escenarios de demanda + 6 contingencias
    coefs = {1: {}, 2: _zonas(SO=1.1), 3: _zonas(SE=1.1), 4: _zonas(NE=1.2), 5: _zonas(NO=1.2),
             6: _zonas(SO=1.1, SE=1.1), 7: _zonas(SO=1.1, NE=1.2), 8: _zonas(SO=1.1, NO=1.2),
             9: _zonas(SE=1.1, NE=1.2), 10: _zonas(SE=1.1, NO=1.2), 11: _zonas(NE=1.2, NO=1.2),
             12: _zonas(SO=1.1, SE=1.1, NE=1.2), 13: _zonas(SO=1.1, SE=1.1, NO=1.2),
             14: _zonas(SO=1.1, NE=1.2, NO=1.2), 15: _zonas(SE=1.1, NE=1.2, NO=1.2),
             16: _zonas(SO=1.1, SE=1.1, NE=1.2, NO=1.2)}
    cont = ["11-13", "11-14", "12-13", "12-23", "14-16", "15-24"]
    for k in range(6):
        coefs[17 + k] = {}
    # La Tabla IX da 0,0357 para los 21 escenarios restantes: es 0,75/21 = 1/28 redondeado (con 0,0357
    # los pesos sumarían 0,9997). Se usa el valor exacto.
    esc = pd.DataFrame(dict(escenario=list(range(1, 23)), peso=[0.25] + [0.75 / 21] * 21,
                            contingencia=[""] * 16 + cont))
    par = dict(par, nombre="IEEE RTS 24 barras - bilevel multicontingencia (Garces et al., 2009)",
               presupuesto_k=30000)
    _guardar("ieee24_multicont.xlsx", par, lineas, gen, dem, esc, _coef(coefs, barras))


# ---------------------------------------------------------------------------
# Heydari y Barforoushi (2024), EPSR 229:110182 — Garver con HVAC/HVDC y viento
# ---------------------------------------------------------------------------
# Líneas HVAC y HVDC: repositorio GP-UTP citado como [41] por Heydari
# (academia.utp.edu.co/planeamiento, "HVAC-HVDC Garver 6 buses"). Costos en M$.
GARVER_AC = [  # desde, hasta, x, Pmax, costo_M$, n0
    (1, 2, 0.40, 100, 40, 1), (1, 3, 0.38, 100, 38, 0), (1, 4, 0.60, 80, 60, 1), (1, 5, 0.20, 100, 20, 1),
    (1, 6, 0.68, 70, 68, 0), (2, 3, 0.20, 100, 20, 1), (2, 4, 0.40, 100, 40, 1), (2, 5, 0.31, 100, 31, 0),
    (2, 6, 0.30, 100, 30, 0), (3, 4, 0.59, 82, 59, 0), (3, 5, 0.20, 100, 20, 1), (3, 6, 0.48, 100, 48, 0),
    (4, 5, 0.63, 75, 63, 0), (4, 6, 0.30, 100, 30, 0), (5, 6, 0.61, 78, 61, 0)]
GARVER_DC = [  # desde, hasta, Pmax, costo_M$
    (1, 2, 100, 64.6), (1, 3, 100, 62.6), (1, 4, 80, 80.6), (1, 5, 100, 44.6), (1, 6, 70, 86.4),
    (2, 3, 100, 44.6), (2, 4, 100, 64.6), (2, 5, 100, 55.6), (2, 6, 100, 54.6), (3, 4, 82, 80.0),
    (3, 5, 100, 44.6), (3, 6, 100, 72.6), (4, 5, 75, 82.5), (4, 6, 100, 54.6), (5, 6, 78, 81.1)]

# Curva de duración de carga y de viento (Fig. 2 de Heydari, digitalizada): 5 bloques
BLOQUES = [(1, 1000, 0.914), (2, 3000, 0.774), (3, 3000, 0.635), (4, 1000, 0.480), (5, 760, 0.335)]
INTENSIDAD = {  # t -> 6 intensidades de viento (pu de la capacidad instalada), de mayor a menor
    1: [0.469, 0.356, 0.265, 0.199, 0.131, 0.067],
    2: [0.474, 0.335, 0.260, 0.192, 0.126, 0.060],
    3: [0.422, 0.297, 0.235, 0.180, 0.122, 0.067],
    4: [0.515, 0.403, 0.301, 0.224, 0.144, 0.074],
    5: [0.508, 0.401, 0.322, 0.226, 0.117, 0.042]}


def heydari(caso):
    """Casos de la Tabla 2 de Heydari: 1 térmico; 2 + eólica; 3 + candidatos HVDC; 4 + riesgo (CVaR)."""
    filas = [dict(desde=i, hasta=j, x_pu=x, Pmax_MW=p, costo_k=1000 * c, n_existentes=n, n_max=4, tipo="ac")
             for i, j, x, p, c, n in GARVER_AC]
    if caso >= 3:
        filas += [dict(desde=i, hasta=j, x_pu=None, Pmax_MW=p, costo_k=1000 * c, n_existentes=0, n_max=2, tipo="dc")
                  for i, j, p, c in GARVER_DC]
    lineas = pd.DataFrame(filas)
    # bloques de Garcés (Tabla II) con los precios de la Tabla 3 de Heydari (= 1,1 × Garcés)
    gen = _bloques({1: ([60, 45, 45], [66, 71.5, 74.8]),
                    3: ([144, 108, 108], [71.5, 74.8, 77]),
                    6: ([240, 180, 180], [77, 82.5, 88])})
    gen["eolica"], gen["factor_viento"] = 0, 1.0
    if caso == 1:      # unidades térmicas de 500 MW en las barras 4 y 6
        extra = pd.DataFrame([dict(barra=b, bloque=h, P_MW=p, precio=c, eolica=0, factor_viento=1.0)
                              for b, h0 in [(4, 0), (6, 3)]
                              for h, p, c in zip(range(h0 + 1, h0 + 4), [200, 150, 150], [71.5, 76, 80])])
    else:              # parques eólicos de 500 MW (oferta a precio cero); en la barra 6 el viento es 10 % mayor
        extra = pd.DataFrame([dict(barra=4, bloque=1, P_MW=500, precio=0.0, eolica=1, factor_viento=1.0),
                              dict(barra=6, bloque=4, P_MW=500, precio=0.0, eolica=1, factor_viento=1.1)])
    gen = pd.concat([gen, extra], ignore_index=True)
    dem = _bloques({1: ([72, 4, 4], [123.75, 90.2, 88]),
                    2: ([216, 12, 12], [126.5, 82.5, 79.2]),
                    3: ([36, 2, 2], [132, 88, 77]),
                    4: ([144, 8, 8], [121, 93.5, 82.5]),
                    5: ([216, 12, 12], [123.2, 88, 83.6])})
    bloques = pd.DataFrame(BLOQUES, columns=["t", "horas", "nivel"])
    viento = pd.DataFrame([dict(escenario=o + 1, t=t, intensidad=v[o]) for t, v in INTENSIDAD.items()
                           for o in range(6)])
    r, n = 0.10, 25
    par = dict(nombre=f"Garver HVAC/HVDC con viento - caso {caso} (Heydari y Barforoushi, 2024)",
               Sbase_MVA=100, barra_ref=1, sigma_h=1, factor_anualidad=r * (1 + r) ** n / ((1 + r) ** n - 1),
               presupuesto_k=400000, M_rad=1000, Gamma=10000, theta_max_rad=3.14159265, fraccion_dmin=0.90,
               mult_deslastre=10, coef_demanda=2.2, beta=5 if caso == 4 else 0, alfa=0.8)
    with pd.ExcelWriter(DATOS / f"heydari_garver_caso{caso}.xlsx") as xw:
        pd.DataFrame(list(par.items()), columns=["parametro", "valor"]).to_excel(xw, sheet_name="parametros", index=False)
        lineas.to_excel(xw, sheet_name="lineas", index=False)
        gen.to_excel(xw, sheet_name="generacion", index=False)
        dem.to_excel(xw, sheet_name="demanda", index=False)
        bloques.to_excel(xw, sheet_name="bloques", index=False)
        viento.to_excel(xw, sheet_name="viento", index=False)
    print("escrito", DATOS / f"heydari_garver_caso{caso}.xlsx")


if __name__ == "__main__":
    DATOS.mkdir(exist_ok=True)
    garver()
    rts()
    for c in (1, 2, 3, 4):
        heydari(c)
