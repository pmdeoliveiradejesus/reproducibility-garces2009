# -*- coding: utf-8 -*-
"""
Herramientas de modelado de incertidumbre para el TNEP bilevel (Reto 2):

  1) Segmentacion de la curva de duracion de carga (LDC) en K bloques.
  2) Point Estimate Method de Hong (1998), esquemas 2m y 2m+1.
  3) Monte Carlo + reduccion de escenarios (k-medias), como referencia.
"""
import math
from typing import List, Tuple

import numpy as np

# ------------------------------------------------------------------ modelo de carga IEEE RTS
# Tablas 2-4 del IEEE Reliability Test System (1979/1996): pico semanal (% del pico anual),
# pico diario (% del semanal) y carga horaria (% del pico diario) por estacion.
WEEK = [86.2, 90.0, 87.8, 83.4, 88.0, 84.1, 83.2, 80.6, 74.0, 73.7, 71.5, 72.7, 70.4, 75.0, 72.1,
        80.0, 75.4, 83.7, 87.0, 88.0, 85.6, 81.1, 90.0, 88.7, 89.6, 86.1, 75.5, 81.6, 80.1, 88.0,
        72.2, 77.6, 80.0, 72.9, 72.6, 70.5, 78.0, 69.5, 72.4, 72.4, 74.3, 74.4, 80.0, 88.1, 88.5,
        90.9, 94.0, 89.0, 94.2, 97.0, 100.0, 95.2]
DAY = [93, 100, 98, 96, 94, 77, 75]
HOUR = {
    ("inv", "lab"): [67, 63, 60, 59, 59, 60, 74, 86, 95, 96, 96, 95, 95, 95, 93, 94, 99, 100, 100, 96, 91, 83, 73, 63],
    ("inv", "fin"): [78, 72, 68, 66, 64, 65, 66, 70, 80, 88, 90, 91, 90, 88, 87, 87, 91, 100, 99, 97, 94, 92, 87, 81],
    ("ver", "lab"): [64, 60, 58, 56, 56, 58, 64, 76, 87, 95, 99, 100, 99, 100, 100, 97, 96, 96, 93, 92, 92, 93, 87, 72],
    ("ver", "fin"): [74, 70, 66, 65, 64, 62, 62, 66, 81, 86, 91, 93, 93, 92, 91, 91, 92, 94, 95, 95, 100, 93, 88, 80],
    ("pri", "lab"): [63, 62, 60, 58, 59, 65, 72, 85, 95, 99, 100, 99, 93, 92, 90, 88, 90, 92, 96, 98, 96, 90, 80, 70],
    ("pri", "fin"): [75, 73, 69, 66, 65, 65, 68, 74, 83, 89, 92, 94, 91, 90, 90, 86, 85, 88, 92, 100, 97, 95, 90, 85],
}


def rts_hourly_load() -> np.ndarray:
    """Carga horaria (8736 h) en p.u. del pico anual."""
    out = []
    for w in range(52):
        season = "inv" if (w < 8 or w >= 43) else ("ver" if 17 <= w < 30 else "pri")
        for d in range(7):
            prof = HOUR[(season, "lab" if d < 5 else "fin")]
            out += [WEEK[w] / 100 * DAY[d] / 100 * h / 100 for h in prof]
    return np.array(out)


# ------------------------------------------------------------------ 1) curva de duracion
def ldc_blocks(load: np.ndarray, K: int, peak_hours: int = 0) -> List[Tuple[float, float]]:
    """Segmenta la LDC en K bloques (nivel, peso). Los cortes minimizan la varianza dentro de
    cada bloque (k-medias 1-D sobre la curva ordenada) y el nivel es la media del bloque, de modo
    que se conserva la energia. Si peak_hours > 0, el primer bloque se reserva a las horas de
    punta y toma el valor maximo (bloque de punta 'conservador')."""
    ldc = np.sort(load)[::-1]
    n = len(ldc)
    blocks = []
    if peak_hours:
        blocks.append((float(ldc[0]), peak_hours / n))
        ldc, K = ldc[peak_hours:], K - 1
    if K <= 0:
        return blocks
    cent = np.quantile(ldc, (np.arange(K) + 0.5) / K)[::-1]
    for _ in range(200):
        lab = np.argmin(np.abs(ldc[:, None] - cent[None]), axis=1)
        new = np.array([ldc[lab == k].mean() if np.any(lab == k) else cent[k] for k in range(K)])
        if np.allclose(new, cent):
            break
        cent = new
    for k in range(K):
        blocks.append((float(cent[k]), float(np.sum(lab == k)) / n))
    return blocks


# ------------------------------------------------------------------ 2) PEM de Hong
def moments(sample: np.ndarray):
    mu, sd = sample.mean(), sample.std()
    z = (sample - mu) / sd
    return mu, sd, float((z ** 3).mean()), float((z ** 4).mean())


def hong_pem(mu, sd, lam3, lam4, scheme="2m+1"):
    """Concentraciones de Hong (1998). Devuelve (puntos [n, m], pesos [n]).
    Esquema 2m:   xi_lk = lam3/2 +- sqrt(m + (lam3/2)^2),  w_lk = (-1)^k xi_l,3-k / (m (xi_l1 - xi_l2))
    Esquema 2m+1: xi_lk = lam3/2 +- sqrt(lam4 - 3 lam3^2/4),
                  w_lk = (-1)^(3-k) / (xi_lk (xi_l1 - xi_l2)),  w_0 = 1 - sum w_lk  (punto en la media)."""
    mu, sd = np.asarray(mu, float), np.asarray(sd, float)
    m = len(mu)
    pts, wts = [], []
    for l in range(m):
        if scheme == "2m":
            r = math.sqrt(m + (lam3[l] / 2) ** 2)
            xi = (lam3[l] / 2 + r, lam3[l] / 2 - r)
            w = (-xi[1] / (m * (xi[0] - xi[1])), xi[0] / (m * (xi[0] - xi[1])))
        else:
            r = math.sqrt(lam4[l] - 0.75 * lam3[l] ** 2)
            xi = (lam3[l] / 2 + r, lam3[l] / 2 - r)
            w = (1 / (xi[0] * (xi[0] - xi[1])), -1 / (xi[1] * (xi[0] - xi[1])))
        for k in range(2):
            p = mu.copy(); p[l] = mu[l] + xi[k] * sd[l]
            pts.append(p); wts.append(w[k])
    if scheme != "2m":
        pts.append(mu.copy()); wts.append(1.0 - sum(wts))
    return np.array(pts), np.array(wts)


def pem_stats(values: np.ndarray, weights: np.ndarray):
    mean = float(weights @ values)
    var = float(weights @ values ** 2) - mean ** 2
    return mean, math.sqrt(max(var, 0.0))


# ------------------------------------------------------------------ 3) Monte Carlo + reduccion
def kmeans_reduce(samples: np.ndarray, S: int, seed=0, iters=100):
    """Reduce una nube de muestras [n, m] a S escenarios (centroides) con probabilidad igual a
    la fraccion de muestras asignadas (k-medias con inicializacion k-means++)."""
    rng = np.random.default_rng(seed)
    sd = samples.std(axis=0); sd[sd == 0] = 1.0
    Z = samples / sd
    cent = [Z[rng.integers(len(Z))]]
    for _ in range(S - 1):
        d2 = np.min(((Z[:, None, :] - np.array(cent)[None]) ** 2).sum(axis=2), axis=1)
        cent.append(Z[rng.choice(len(Z), p=d2 / d2.sum())])
    cent = np.array(cent)
    for _ in range(iters):
        lab = np.argmin(((Z[:, None, :] - cent[None]) ** 2).sum(axis=2), axis=1)
        new = np.array([Z[lab == k].mean(axis=0) if np.any(lab == k) else cent[k] for k in range(S)])
        if np.allclose(new, cent):
            break
        cent = new
    prob = np.array([(lab == k).mean() for k in range(S)])
    return cent * sd, prob


# ------------------------------------------------------------------ viento (caso tipo Heydari)
def wind_cf(speed, v_in=3.0, v_r=12.0, v_out=25.0):
    """Curva de potencia simplificada (cubica entre arranque y nominal)."""
    s = np.asarray(speed, float)
    cf = np.where((s >= v_in) & (s < v_r), (s ** 3 - v_in ** 3) / (v_r ** 3 - v_in ** 3), 0.0)
    return np.where((s >= v_r) & (s <= v_out), 1.0, cf)
