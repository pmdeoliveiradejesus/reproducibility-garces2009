"""
datos_bilevel.py — Lectura de la base de datos del modelo bilevel
=================================================================
Lee un libro Excel con las hojas descritas en construir_datos.py y devuelve un
objeto Sistema con todo expresado en MW, €/MWh y 10^3 €.

Cada corredor se expande en circuitos individuales k (como en Garcés et al.):
  * n_existentes circuitos ya construidos (x_k = 1, ecuación (3) del paper)
  * n_max - n_existentes circuitos candidatos (x_k binaria, ecuación (4))
Todos los circuitos de un corredor son idénticos.

Un escenario w tiene:
  peso δ(w), factor de demanda por barra (multiplica todos los bloques de la
  demanda de esa barra), y opcionalmente la salida de un circuito existente.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd


@dataclass
class Circuito:
    k: int
    i: int                 # barra de envío  o(k)
    j: int                 # barra de recibo r(k)
    B: float               # susceptancia [MW/rad] = Sbase / x
    fmax: float            # capacidad [MW]
    costo: float           # costo de inversión [10^3 €]
    existente: bool
    corredor: str          # "i-j"
    tipo: str = "ac"       # "ac" (flujo DC, 2a ley de Kirchhoff) o "dc" (HVDC: flujo controlable)


@dataclass
class Escenario:
    w: int
    peso: float
    coef: dict[int, float]                 # barra -> factor de demanda
    fuera: set[int] = field(default_factory=set)   # circuitos indisponibles
    disp: dict[tuple[int, int], float] = field(default_factory=dict)  # (barra, bloque) gen -> factor de Pmax
    grupo: int | None = None    # escenario "ω" al que pertenece (para el CVaR); None = él mismo
    prob: float | None = None   # probabilidad δ(ω) del grupo


@dataclass
class Sistema:
    nombre: str
    sbase: float
    barras: list[int]
    ref: int
    circ: dict[int, Circuito]
    gen: dict[tuple[int, int], tuple[float, float]]    # (barra, bloque) -> (Pmax, precio)
    dem: dict[tuple[int, int], tuple[float, float]]    # (barra, bloque) -> (Pmax base, precio)
    esc: dict[int, Escenario]
    sigma: float            # horas/año
    anualidad: float        # factor de recuperación de capital
    presupuesto: float      # [10^3 €]
    M: float                # big-M de ángulos (41)
    Gamma: float            # big-M de duales (44)-(45)
    theta_max: float
    frac_dmin: float
    mult_deslastre: float
    eolicas: dict = field(default_factory=dict)   # (barra, bloque) -> factor de viento de la barra
    coef_demanda: float = 1.0
    beta: float = 0.0       # factor de riesgo (CVaR); 0 = neutral al riesgo
    alfa: float = 0.95      # nivel de confianza del CVaR

    # ---------- utilidades ----------
    @property
    def candidatos(self):
        return [k for k, c in self.circ.items() if not c.existente]

    def barras_dem(self):
        return sorted({j for j, _ in self.dem})

    def gmax(self, w, i, b):
        return self.gen[i, b][0] * self.esc[w].disp.get((i, b), 1.0)

    def dmax(self, w, j, h):
        return self.dem[j, h][0] * self.esc[w].coef.get(j, 1.0)

    def dmin(self, w, j):
        return self.frac_dmin * sum(self.dmax(w, jj, h) for jj, h in self.dem if jj == j)

    def rmax(self, w, j):
        return sum(self.dmax(w, jj, h) for jj, h in self.dem if jj == j)

    def cU(self, j):
        """costo de deslastre = mult × precio del primer bloque de la demanda j"""
        return self.mult_deslastre * self.dem[j, 1][1]

    def activos(self, w):
        return [k for k in self.circ if k not in self.esc[w].fuera]

    def corredores(self):
        return list(dict.fromkeys(c.corredor for c in self.circ.values()))

    def con_escenarios(self, esc: dict[int, Escenario]) -> "Sistema":
        s = copy.copy(self)
        s.esc = esc
        return s


def cargar(ruta: str | Path) -> Sistema:
    """Lee el libro Excel. Hojas opcionales (modelo de Heydari):
      bloques  t, horas, nivel             bloques de la curva de duración de carga
      viento   escenario, t, intensidad    escenarios de viento ω (probabilidades iguales)
    Con 'bloques', cada condición operativa (t, ω) es un nivel inferior con peso N_t·δ(ω);
    la demanda de todas las barras se multiplica por coef_demanda × nivel_t y la potencia
    disponible de cada unidad eólica es intensidad_{t,ω} × factor_viento × P_MW."""
    x = pd.read_excel(ruta, sheet_name=None)
    p = dict(zip(x["parametros"]["parametro"], x["parametros"]["valor"]))
    sb = float(p["Sbase_MVA"])

    circ, k = {}, 0
    for r in x["lineas"].itertuples():
        nombre = f"{int(r.desde)}-{int(r.hasta)}"
        tipo = str(getattr(r, "tipo", "ac")).strip().lower() if not pd.isna(getattr(r, "tipo", "ac")) else "ac"
        B = sb / r.x_pu if (not pd.isna(r.x_pu) and r.x_pu > 0) else 0.0
        for n in range(int(r.n_max)):
            k += 1
            circ[k] = Circuito(k, int(r.desde), int(r.hasta), B, float(r.Pmax_MW),
                               float(r.costo_k), n < int(r.n_existentes), nombre, tipo)

    gen = {(int(r.barra), int(r.bloque)): (float(r.P_MW), float(r.precio)) for r in x["generacion"].itertuples()}
    dem = {(int(r.barra), int(r.bloque)): (float(r.P_MW), float(r.precio)) for r in x["demanda"].itertuples()}
    barras = sorted({c.i for c in circ.values()} | {c.j for c in circ.values()} | {i for i, _ in gen}
                    | {j for j, _ in dem})

    esc = {}
    if "bloques" in x:
        esc = _condiciones(x, p)
    else:
        coef = x["coef_demanda"]
        for r in x["escenarios"].itertuples():
            w = int(r.escenario)
            cw = {int(b): float(c) for b, c in zip(coef.barra[coef.escenario == w], coef.coef[coef.escenario == w])}
            esc[w] = Escenario(w, float(r.peso), cw)
            cont = "" if pd.isna(r.contingencia) else str(r.contingencia).strip()
            if cont:
                esc[w].fuera = {sacar_circuito(circ, cont)}

    return Sistema(nombre=str(p["nombre"]), sbase=sb, barras=barras, ref=int(p["barra_ref"]), circ=circ,
                   gen=gen, dem=dem, esc=esc, sigma=float(p["sigma_h"]), anualidad=float(p["factor_anualidad"]),
                   presupuesto=float(p["presupuesto_k"]), M=float(p["M_rad"]), Gamma=float(p["Gamma"]),
                   theta_max=float(p["theta_max_rad"]), frac_dmin=float(p["fraccion_dmin"]),
                   mult_deslastre=float(p["mult_deslastre"]),
                   beta=float(p.get("beta", 0) or 0), alfa=float(p.get("alfa", 0.95) or 0.95),
                   eolicas=_eolicas(x), coef_demanda=float(p.get("coef_demanda", 1.0)))


def _eolicas(x):
    g = x["generacion"]
    if "eolica" not in g:
        return {}
    g = g[g.eolica == 1]
    return {(int(r.barra), int(r.bloque)): float(getattr(r, "factor_viento", 1.0)) for r in g.itertuples()}


def condiciones(s: "Sistema", bloques, viento=None) -> dict[int, Escenario]:
    """Construye las condiciones operativas (niveles inferiores) a partir de:
       bloques: lista de (horas, nivel de carga en pu del pico)
       viento:  {t: [(probabilidad, intensidad), ...]} con t = 1..len(bloques); None = sin viento
    Cada condición tiene peso = horas × probabilidad (con sigma = 1 el bienestar queda anual)."""
    esc, w = {}, 0
    for t, (horas, nivel) in enumerate(bloques, start=1):
        for o, (pr, it) in enumerate((viento or {}).get(t, [(1.0, 0.0)]), start=1):
            w += 1
            e = Escenario(w, horas * pr, {}, set(), {g: it * f for g, f in s.eolicas.items()}, grupo=o, prob=pr)
            e.coef = _CoefTodas(s.coef_demanda * nivel)
            e.t = t
            esc[w] = e
    return esc


def _condiciones(x, p) -> dict[int, Escenario]:
    bl = x["bloques"]
    coef = float(p.get("coef_demanda", 1.0))
    eol = x["generacion"]
    eol = eol[eol.get("eolica", 0) == 1] if "eolica" in eol else eol.iloc[0:0]
    fac = {(int(r.barra), int(r.bloque)): float(getattr(r, "factor_viento", 1.0)) for r in eol.itertuples()}
    if "viento" in x and len(fac):
        vi = x["viento"]
        omegas = sorted(vi.escenario.unique())
        inten = {(int(r.escenario), int(r.t)): float(r.intensidad) for r in vi.itertuples()}
    else:
        omegas, inten = [1], {}
    prob = 1.0 / len(omegas)
    esc, w = {}, 0
    for o in omegas:
        for r in bl.itertuples():
            w += 1
            t = int(r.t)
            disp = {g: inten.get((o, t), 1.0) * f for g, f in fac.items()}
            esc[w] = Escenario(w, float(r.horas) * prob, {}, set(), disp, grupo=int(o), prob=prob)
            esc[w].coef = _CoefTodas(coef * float(r.nivel))
            esc[w].t = t
    return esc


class _CoefTodas(dict):
    """Factor de demanda igual para todas las barras."""
    def __init__(self, v):
        super().__init__()
        self.v = v

    def get(self, k, default=None):
        return self.v


def sacar_circuito(circ: dict[int, Circuito], corredor: str) -> int:
    """Primer circuito existente del corredor 'i-j' (el que sale de servicio)."""
    i, j = (int(v) for v in corredor.split("-"))
    for k, c in circ.items():
        if c.existente and {c.i, c.j} == {i, j}:
            return k
    raise ValueError(f"el corredor {corredor} no tiene circuitos existentes")
