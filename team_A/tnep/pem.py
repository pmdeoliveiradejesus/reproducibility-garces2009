"""Point Estimate Method de Hong (1998), esquemas 2m y 2m+1.

H. P. Hong, "An efficient point estimate method for probabilistic analysis",
Reliability Engineering and System Safety 59 (1998) 261-267.

Para m variables aleatorias independientes X_k con media mu_k, desviacion
sigma_k, coeficiente de asimetria l3_k y curtosis l4_k, el metodo evalua la
funcion en puntos x_{k,i} = mu_k + xi_{k,i} sigma_k (las demas variables en su
media) con pesos p_{k,i}. La suma de todos los pesos es 1.

  2m   : xi_{k,1,2} = l3/2 +- sqrt(m + (l3/2)^2)
         p_{k,1} = -xi_{k,2} / (m (xi_{k,1}-xi_{k,2})),  p_{k,2} = xi_{k,1} / (m (xi_{k,1}-xi_{k,2}))
  2m+1 : xi_{k,1,2} = l3/2 +- sqrt(l4 - 3 l3^2/4),  xi_{k,3} = 0
         p_{k,i} = (-1)^(3-i) / (xi_{k,i} (xi_{k,1}-xi_{k,2})),  i = 1, 2
         p_{k,3} = 1/m - 1/(l4 - l3^2)
         (los m puntos centrales coinciden: se agrupan en uno solo)
"""
import math

import numpy as np


def momentos(valores, probs):
    """media, desviacion, asimetria (l3) y curtosis (l4) de una distribucion discreta"""
    v = np.asarray(valores, float)
    p = np.asarray(probs, float)
    p = p / p.sum()
    mu = float((p * v).sum())
    sd = float(math.sqrt((p * (v - mu) ** 2).sum()))
    l3 = float((p * (v - mu) ** 3).sum() / sd ** 3) if sd > 0 else 0.0
    l4 = float((p * (v - mu) ** 4).sum() / sd ** 4) if sd > 0 else 3.0
    return mu, sd, l3, l4


def hong_2m(m, l3):
    r = math.sqrt(m + (l3 / 2) ** 2)
    x1, x2 = l3 / 2 + r, l3 / 2 - r
    return [(x1, -x2 / (m * (x1 - x2))), (x2, x1 / (m * (x1 - x2)))]


def hong_2m1(m, l3, l4):
    r = math.sqrt(l4 - 3 * l3 ** 2 / 4)
    x1, x2 = l3 / 2 + r, l3 / 2 - r
    p1 = 1 / (x1 * (x1 - x2))
    p2 = -1 / (x2 * (x1 - x2))
    p3 = 1 / m - 1 / (l4 - l3 ** 2)
    return [(x1, p1), (x2, p2), (0.0, p3)]


def puntos(vars_mom, esquema="2m+1"):
    """vars_mom: lista de (mu, sigma, l3, l4) por variable.
    Devuelve [(vector x, peso), ...] con los puntos centrales agrupados."""
    m = len(vars_mom)
    mus = [v[0] for v in vars_mom]
    out = []
    p_central = 0.0
    for k, (mu, sd, l3, l4) in enumerate(vars_mom):
        pts = hong_2m(m, l3) if esquema == "2m" else hong_2m1(m, l3, l4)
        for xi, p in pts:
            if xi == 0.0:
                p_central += p
                continue
            x = list(mus)
            x[k] = mu + xi * sd
            out.append((x, p))
    if esquema == "2m+1":
        out.append((list(mus), p_central))
    return out


def verificar(valores, probs, esquema):
    """Compara los momentos de la distribucion con los que reproduce el PEM (m = 1)."""
    mom = momentos(valores, probs)
    pts = puntos([mom], esquema)
    xs = np.array([x[0] for x, _ in pts])
    ps = np.array([p for _, p in pts])
    return mom, momentos(xs, ps) if (ps > 0).all() else None, list(zip(xs, ps))
