# Proyecto 4 — TNEP binivel en un entorno de mercado

**Autores:** Tomás Castro Roa · William David Velásquez Barón · Carlos Fernando Díaz Vargas
Planeamiento de Sistemas de Potencia — Prof. Paulo M. De Oliveira-De Jesus, Universidad de los Andes

* Reto 1: L. P. Garcés, A. J. Conejo, R. García-Bertrand, R. Romero, "A Bilevel Approach to Transmission
  Expansion Planning Within a Market Environment", IEEE Trans. Power Syst. 24(3), 2009.
* Reto 2: R. Heydari y T. Barforoushi (2024), TNEP HVAC/HVDC con viento sobre Garver (EPSR 229:110182);
  segmentación de la curva de duración y PEM de Hong (1998).

## Contenido

* `informe/informe_p4.pdf` — informe técnico (fuente `informe_p4.tex`, compilar con XeLaTeX dos veces).
* `datos/` — un Excel por caso, todos con el mismo formato:
  * `garver6_bilevel.xlsx`, `ieee24_bilevel.xlsx`, `ieee24_multicont.xlsx` — casos de Garcés (Tablas I–III, VI–IX).
  * `heydari_garver_caso{1..4}.xlsx` — casos 1–4 de Heydari (hojas `bloques` y `viento`, líneas AC/DC, CVaR).
  * `curvas_duracion_heydari_fig2.csv` — curvas horarias de carga y viento digitalizadas de la Fig. 2 de Heydari.
* `codigo/`
  * `construir_datos.py` — genera los Excel a partir de las tablas de los artículos.
  * `datos_bilevel.py` — lectura de la base de datos (cualquier sistema con ese formato).
  * `tnep_bilevel.py` — modelos: MILP del paper (primal + dual + dualidad fuerte, `modo="kkt"`),
    equivalente de un nivel (`modo="unico"`), despacho con plan fijo, mínimo costo y enumeración de óptimos.
  * `validar_reto1.py` — Reto 1: Tablas IV, V, VIII y X; `--sensibilidad` para Γ y M.
  * `reto2.py` — Reto 2: Tabla 4 de Heydari, segmentación de la curva de duración y PEM de Hong.
  * `verificar.py` — pruebas rápidas de los resultados clave.
  * `correr_todo.py` — regenera todo.
* `resultados/` — CSV (con solver, estado y brecha), figuras y bitácoras `*_log.txt`.

## Uso

```bash
pip install -r requirements.txt
cd codigo
python correr_todo.py                     # todo (~1 h con HiGHS en 4 núcleos)
python verificar.py                       # pruebas rápidas (<1 min)
python validar_reto1.py --multicont       # Reto 1 (~9 min)
python validar_reto1.py --sensibilidad    # sensibilidad a Γ y M (~3 min)
python reto2.py heydari --kkt             # Tabla 4 de Heydari con LMP (~4 min)
python reto2.py curva                     # curva de duración (~10 min)
python reto2.py pem                       # PEM de Hong vs. cuantiles (~25 min)
```

Todos los scripts aceptan `--solver auto|gurobi|highs`. Con `auto` se usa Gurobi si hay licencia completa y se
pasa a HiGHS solo si Gurobi falla por licencia o tamaño. Una corrida que no termina en un óptimo se detiene con error.

## Resultados principales

**Reto 1** (15/15 planes iguales al paper):

| Caso | Plan | Inversión (M€) | Bienestar (M€) | Paper |
|---|---|---|---|---|
| Garver binivel | 2-3, 3-5, 4-6 (3) | 25,10 | 292,71 | 25,10 / 292,71 |
| Garver contingencias (6 casos) | igual a la Tabla V | — | — | 6/6 |
| IEEE 24 binivel | 6-10, 10-11, 11-13, 14-23 | 22,99 | 742,78 | 22,99 / 742,59 |
| IEEE 24 multicontingencia | 3-9, 6-10, 7-8 (2), 10-11, 11-13, 13-14 | 28,64 | 718,16 | 28,64 / 717,97 |

Los planes de mínimo costo de Garver no son únicos (4, 2 y 1 óptimos); el del paper está entre ellos. En el RTS la
diferencia de bienestar es un desfase constante de +0,19 M€. La Tabla X se resolvió con el modelo de un nivel y se
certificó en el MILP con el plan fijo.

**Reto 2:**
* Heydari, Tabla 4: los cuatro planes e inversiones coinciden (180; 342; 342,6 con HVDC 2-6; 324,6 M$); LMP exactos
  en los casos 1, 3 y 4. El LMP del caso 2 se reproduce exacto moviendo 0,005 pu un nivel de viento digitalizado.
* Curva de duración (caso 1, evaluación hora a hora): con 1–4 bloques el plan queda muy subinvertido; con 5–12
  bloques óptimos se obtiene 180 M$ (0,2 % de arrepentimiento); el óptimo es 228 M$ (2-6 (4), 3-5 (3), 3-6).
* PEM de Hong: buen estimador de la media (1–2 % de error con 11 evaluaciones), pero como generador de escenarios
  no es robusto (sobreinvierte 30 M$ en el caso 2 o subinvierte 48 M$ en el caso 3 según el esquema); 3 cuantiles
  por bloque dan el plan de referencia en ambos casos.
