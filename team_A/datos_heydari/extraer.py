"""Digitaliza la Fig. 2 de Heydari y Barforoushi (2024).

Uso:
  pdfimages -f 8 -l 8 -png <articulo>.pdf fig     # extrae la imagen original (fig-000.png)
  python extraer.py fig-000.png                   # escribe fig2_digitalizada.json

Calibracion: marcas de graduacion de los ejes (x: 2000-8000 h; carga: 0,2-1,0 p.u.;
viento: 0-0,6 p.u.). Niveles: centro de cada linea negra en 25 columnas por bloque.
"""
import sys, numpy as np, json
from PIL import Image
a=np.asarray(Image.open(sys.argv[1] if len(sys.argv) > 1 else 'fig-000.png').convert('L')).astype(int)
d=a<70
# calibracion (pixeles -> unidades), por ajuste lineal sobre las marcas detectadas
xh = np.polyfit([312.5,485.5,659.0,832.5],[2000,4000,6000,8000],1)       # col -> horas
yl = np.polyfit([510,592.5,675.5,759,841.5,924.5,1007.5,1090,1173.5],
                [1.0,0.9,0.8,0.7,0.6,0.5,0.4,0.3,0.2],1)                    # fila -> carga pu
yw = np.polyfit([44,132.5,221,308.5],[0.6,0.4,0.2,0.0],1)                  # fila -> viento pu
col = lambda h: (h - xh[1]) / xh[0]
H = lambda c: np.polyval(xh, c)

def runs(colv, y0, y1):
    """centros de tramos oscuros verticales (grosor 4-9 px) en una columna"""
    out=[]; y=y0
    while y<y1:
        if colv[y]:
            s=y
            while y<y1 and colv[y]: y+=1
            if 4<=y-s<=9: out.append((s+y-1)/2)
        y+=1
    return out

def niveles(h0, h1, y0, y1, nmax):
    c0, c1 = int(col(h0))+6, int(col(h1))-6
    cols = np.linspace(c0, c1, 25).astype(int)
    samples = [runs(d[:,c], y0, y1) for c in cols]
    # quedarnos con columnas que detectan el numero modal de lineas (evita cruces con la curva gris)
    from collections import Counter
    n = Counter(len(s) for s in samples).most_common(1)[0][0]
    good = np.array([s for s in samples if len(s)==n])
    return good.mean(axis=0), good.std(axis=0), len(good)

bloques = [(0,1000),(1000,4000),(4000,7000),(7000,8000),(8000,8760)]
res = {"bloques": []}
for (h0,h1) in bloques:
    mL, sL, nL = niveles(h0,h1,512,1171,1)
    mW, sW, nW = niveles(h0,h1,3,306,6)
    carga = [float(np.polyval(yl,y)) for y in mL]
    viento = sorted([float(np.polyval(yw,y)) for y in mW])
    res["bloques"].append(dict(h0=h0,h1=h1,horas=h1-h0,carga=carga,viento=viento,
                               dispersion_px_carga=sL.tolist(),dispersion_px_viento=sW.tolist(),
                               columnas_validas=[int(nL),int(nW)]))
    print(f"[{h0:5d},{h1:5d}] {h1-h0:5d} h | carga {np.round(carga,4)} | viento {np.round(viento,4)} | n={nL},{nW} disp_px max={max(sL.max(),sW.max()):.2f}")
# extremos horizontales de las lineas de carga -> verificar limites de bloque
for (h0,h1),b in zip(bloques,res["bloques"]):
    y=int(round((b["carga"][0]-yl[1])/yl[0]))
    xs=[x for x in range(140,898) if d[y,x]]
    seg=[]; 
    for x in xs:
        if seg and x==seg[-1][-1]+1: seg[-1].append(x)
        else: seg.append([x])
    long=[s for s in seg if len(s)>20]
    print("  linea carga fila",y,"-> horas", [ (round(H(s[0])), round(H(s[-1]))) for s in long])
json.dump(res, open("fig2_digitalizada.json","w"), indent=1)
