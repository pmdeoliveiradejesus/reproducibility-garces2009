"""Evaluador independiente del mercado de nivel inferior de Garces et al. (2009),
ecuaciones (5)-(19).

No usa tnep/model.py ni Pyomo: arma el LP en forma matricial y lo resuelve con
scipy (HiGHS). Diferencias de implementacion respecto al modelo principal:

  * formulacion en angulos (sin variables de flujo): g + r - d - B(n) theta = 0;
  * lineas paralelas agregadas por corredor (n lineas identicas);
  * limite de flujo por linea como limite de diferencia angular.

Dado un plan (numero total de lineas por corredor) entrega, por escenario, el
bienestar social declarado, el racionamiento y los precios nodales. Como el
objetivo del nivel superior depende solo de esos bienestares y de la inversion,
evaluar un plan con este LP da su valor binivel exacto, sin dualidad ni big-M.
"""
import math

import numpy as np
from scipy.optimize import linprog


class Mercado:
    def __init__(self, data):
        self.buses = list(data["buses"])
        self.ib = {b: i for i, b in enumerate(self.buses)}
        self.slack = self.ib[data["slack"]]
        self.corr = [(self.ib[o], self.ib[r], data["base_mva"] / x, cap, cost * data["cost_unit"], n0)
                     for (o, r, x, cap, cost, n0) in data["corridors"]]
        self.nombres = [f"{o}-{r}" for (o, r, *_ ) in data["corridors"]]
        self.n0 = np.array([c[5] for c in self.corr])
        if "max_new_per_corridor" in data:
            self.max_new = np.array([data["max_new_per_corridor"]] * len(self.corr))
        else:
            self.max_new = data["max_per_corridor"] - self.n0
        self.costo = np.array([c[4] for c in self.corr])
        self.gen = [(self.ib[bus], i, size, price)
                    for i, (bus, blocks) in enumerate(data["generators"], start=1)
                    for (size, price) in blocks]
        self.dem = [(self.ib[bus], j, size, price)
                    for j, (bus, blocks) in enumerate(data["demands"])
                    for (size, price) in blocks]
        self.dem_bus = [self.ib[bus] for (bus, _) in data["demands"]]
        self.dem_tot = [sum(s for s, _ in blocks) for (_, blocks) in data["demands"]]
        self.cU = [data["shed_mult"] * blocks[0][1] for (_, blocks) in data["demands"]]
        self.dmin_frac = data["dmin_frac"]
        self.sigma, self.crf, self.budget = data["sigma"], data["crf"], data["budget"]
        self.escenarios = data["scenarios"]
        self._cache = {}

    # ------------------------------------------------------------------
    def despacho(self, tot, fac, gfac=None, solo_racionamiento=False):
        """tot: lineas totales por corredor; fac: {barra: factor de demanda};
        gfac: {indice de generador (desde 1): disponibilidad}.
        Devuelve (bienestar por hora, racionamiento MW, precios nodales).
        solo_racionamiento=True: minimiza solo el costo de racionamiento (modelo de
        minimo costo del articulo) y devuelve (-costo de racionamiento, MW, duales)."""
        gfac = gfac or {}
        nb, nG, nD, nJ = len(self.buses), len(self.gen), len(self.dem), len(self.dem_bus)
        nv = nG + nD + nJ + nb
        iG, iD, iR, iT = 0, nG, nG + nD, nG + nD + nJ
        fbus = [fac.get(b, 1.0) for b in self.buses]

        c = np.zeros(nv)
        lo, hi = np.zeros(nv), np.zeros(nv)
        Aeq = np.zeros((nb, nv))
        for k, (bus, i, size, price) in enumerate(self.gen):
            c[iG + k] = price
            hi[iG + k] = size * gfac.get(i, 1.0)
            Aeq[bus, iG + k] = 1.0
        Aub, bub = [], []
        dmin_rows = np.zeros((nJ, nv))
        for k, (bus, j, size, price) in enumerate(self.dem):
            c[iD + k] = -price
            hi[iD + k] = size * fbus[bus]
            Aeq[bus, iD + k] = -1.0
            dmin_rows[j, iD + k] = -1.0
        for j, bus in enumerate(self.dem_bus):
            c[iR + j] = self.cU[j]
            hi[iR + j] = self.dem_tot[j] * fbus[bus]
            Aeq[bus, iR + j] = 1.0
            Aub.append(dmin_rows[j])
            bub.append(-self.dmin_frac * self.dem_tot[j] * fbus[bus])
        for k, (o, r, b, cap, _, _) in enumerate(self.corr):
            n = tot[k]
            if n <= 0:
                continue
            Aeq[o, iT + o] -= n * b
            Aeq[o, iT + r] += n * b
            Aeq[r, iT + r] -= n * b
            Aeq[r, iT + o] += n * b
            row = np.zeros(nv)
            row[iT + o], row[iT + r] = b, -b
            Aub.append(row); bub.append(cap)
            Aub.append(-row); bub.append(cap)
        lo[iT:], hi[iT:] = -math.pi, math.pi
        lo[iT + self.slack] = hi[iT + self.slack] = 0.0

        if solo_racionamiento:
            c[:iR] = 0.0
        res = linprog(c, A_ub=np.array(Aub), b_ub=np.array(bub), A_eq=Aeq, b_eq=np.zeros(nb),
                      bounds=np.column_stack([lo, hi]), method="highs")
        if res.status != 0:
            raise RuntimeError(f"LP sin solucion optima: {res.message}")
        return -res.fun, float(res.x[iR:iT].sum()), np.array(res.eqlin.marginals)

    # ------------------------------------------------------------------
    def total(self, nuevas, fuera=()):
        """lineas totales por corredor = existentes + nuevas - contingencias"""
        tot = self.n0 + np.asarray(nuevas)
        for (o, r) in fuera:
            tot = tot.copy()
            tot[self.nombres.index(f"{o}-{r}")] -= 1
        return tot

    def sw_escenario(self, nuevas, esc):
        fac, fuera = esc[1], esc[2]
        gfac = esc[3] if len(esc) > 3 else {}
        tot = self.total(nuevas, fuera)
        key = (tuple(tot), tuple(sorted(fac.items())), tuple(sorted(gfac.items())))
        if key not in self._cache:
            self._cache[key] = self.despacho(tot, fac, gfac)
        return self._cache[key]

    def evaluar(self, nuevas, escenarios=None):
        """Devuelve dict con inversion, bienestar promedio anual, objetivo y detalle."""
        escenarios = escenarios or self.escenarios
        det = [self.sw_escenario(nuevas, e) for e in escenarios]
        esw = self.sigma * sum(e[0] * d[0] for e, d in zip(escenarios, det))
        inv = float(np.dot(self.costo, nuevas))
        return dict(inv=inv, esw=esw, obj=esw - self.crf * inv, detalle=det)

    # ------------------------------------------------------------------
    def plan_a_vector(self, plan):
        """{(o, r): n nuevas} -> vector por corredor"""
        v = np.zeros(len(self.corr), dtype=int)
        for (o, r), n in plan.items():
            v[self.nombres.index(f"{o}-{r}")] = n
        return v

    def vector_a_texto(self, v):
        return ", ".join(f"{self.nombres[k]}" + (f" ({int(n)})" if n > 1 else "")
                         for k, n in enumerate(v) if n > 0) or "ninguna"
