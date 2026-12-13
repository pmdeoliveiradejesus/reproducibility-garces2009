# Proyecto 4 – TNEP binivel de Garcés et al. (2009): validación (reto 1) e incertidumbre (reto 2)

Implementación en Python/Pyomo del modelo binivel de expansión de transmisión en
ambiente de mercado de Garcés, Conejo, García-Bertrand y Romero,
IEEE Trans. Power Systems 24(3):1513–1522, 2009, y su extensión con incertidumbre
para replicar los casos 1 y 2 de Heydari y Barforoushi (2024) en Garver.

## Requisitos

```bash
pip install pyomo highspy scipy numpy
pip install gurobipy               # Gurobi con licencia académica
```

HiGHS se usa siempre para los despachos LP auxiliares (bienestar y precios de un
plan fijo), aunque la optimización de la expansión se haga con Gurobi.

Comprobar la licencia de Gurobi antes de correr:

```bash
python -c "import gurobipy as gp; gp.Model()"
```

Si aparece "Restricted license", Gurobi no encontró la licencia académica
(los modelos del RTS24 y los binivel de Garver no caben en la licencia restringida).

## Uso

Todo de una vez:

```bash
python correr_todo.py --solver gurobi
python correr_todo.py --solver gurobi --sin-largos   # omite RTS24 multicontingencia y sensibilidad
```

O script por script:

```bash
# Reto 1
python validar_garver.py  --solver gurobi                 # Tablas IV y V + modelo clásico
python validar_rts24.py   --solver gurobi --caso todos     # Tablas VIII y X
python sensibilidad_bigM.py --solver gurobi               # sensibilidad de M y Gamma
python validar_garver_1970.py --solver gurobi             # caso clásico de Garver (1970)

# Reto 2
python validar_heydari.py --solver gurobi                 # Heydari (2024), Tabla 4, casos 1 y 2
python comparar_metodologias.py --solver gurobi           # curva de duración vs PEM de Hong

# Verificación independiente (no usa el MILP ni el solver elegido)
python verificacion_independiente/enumerar_garver.py
python verificacion_independiente/verificar_rts_heydari.py
```

Sin `--solver` se usa HiGHS. Los resultados quedan en `resultados/*.csv`.

`validar_rts24.py` acepta además:

- `--caso nc|mc|todos`: sin contingencias, multicontingencia o ambos.
- `--datos exactos|tabla`: `exactos` (por defecto) usa los bloques de oferta y
  demanda sin redondear; `tabla` usa los valores redondeados que imprime la
  Tabla VI (salidas con sufijo `_tabla`).
- `--tlim <segundos>`: límite de tiempo por modelo.

## Notas sobre los datos del RTS24

La Tabla VI del artículo imprime los bloques redondeados. Cada generador y cada
carga vale 3 veces su valor en el IEEE RTS, repartido 40/30/30 % (generación) y
80/10/10 % (demanda). Por ejemplo, la barra 1: 3 × 108 MW = 324 MW →
259,2 / 32,4 / 32,4 MW, que la tabla imprime como 259 / 32,5 / 32,5. Con los
bloques sin redondear, y el peso 0,0357 de la Tabla IX entendido como 0,75/21, el
modelo reproduce al céntimo de millón los bienestares de las Tablas VIII y X. Con
los valores redondeados los planes son los mismos y el bienestar difiere 0,03 %.

## Nota sobre el enfoque de mínimo costo

En Garver, los escenarios 1 y 2 del enfoque de mínimo costo tienen varios planes
con el mismo costo (4 y 2, respectivamente; el del artículo es uno de ellos). El
plan que devuelve el solver puede cambiar entre HiGHS y Gurobi; la inversión es
la misma. `validar_garver.py` evalúa también los planes publicados.

## Estructura

| Archivo | Contenido |
|---|---|
| `correr_todo.py` | Corre todos los scripts con el solver elegido y deja un registro |
| `tnep/model.py` | Formulación binivel (36)–(45) por dualidad fuerte, equivalente de un nivel, mínimo costo, modelo clásico; evaluación de planes (bienestar y precios nodales) |
| `tnep/data_garver.py` | Garver 6 barras: Tablas I–III del artículo |
| `tnep/data_rts.py` | IEEE RTS 24 barras: Tablas VI, VII, IX del artículo, Quadro A.3 de la tesis y bloques sin redondear |
| `validar_garver.py` | Reproduce las Tablas IV y V |
| `validar_rts24.py` | Reproduce las Tablas VIII y X |
| `sensibilidad_bigM.py` | Sensibilidad de las constantes de linealización |
| `validar_garver_1970.py` | Caso clásico de Garver (1970): mínima inversión con y sin redespacho (110 y 200 ×10³ US$) |
| `tnep/data_heydari.py` | Reto 2: datos de Garver según Heydari (2024), escenarios por curva de duración y por PEM |
| `tnep/pem.py` | Reto 2: Point Estimate Method de Hong (1998), esquemas 2m y 2m+1 |
| `datos_heydari/` | Reto 2: Fig. 2 de Heydari digitalizada (JSON), script de extracción e imagen de verificación |
| `validar_heydari.py` | Reto 2: replicación de la Tabla 4 de Heydari, casos 1 y 2, y rango de las energías entre despachos óptimos |
| `comparar_metodologias.py` | Reto 2: comparación curva de duración vs PEM |
| `verificacion_independiente/despacho.py` | Evaluador LP del mercado (5)–(19) escrito aparte, con scipy; no usa `tnep/model.py` |
| `verificacion_independiente/enumerar_garver.py` | Evalúa los 2752 planes de Garver que caben en el presupuesto (Tablas IV y V sin MILP) |
| `verificacion_independiente/verificar_rts_heydari.py` | Evalúa los planes publicados del RTS24 y de Heydari y su vecindad de una línea |

## Modos de `build_model`

- `bilevel`: primal + dual + dualidad fuerte + linealización (formulación del artículo).
- `single`: solo primal. Equivalente porque los niveles están alineados (Sec. II-B).
- `costmin`: inversión + racionamiento (enfoque de comparación del artículo).
- `central`: mínima inversión con demanda pico fija (modelo clásico).

## Unidades

MW, €/MWh, susceptancia en MW/rad (b = 100/x_pu), ángulos en rad.
Por defecto M = 2π y Γ = 2·máx c^U (reto 2: Γ = 20·máx c^U).
