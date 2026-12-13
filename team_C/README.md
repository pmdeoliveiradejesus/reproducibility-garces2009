# Planeamiento de la Expansión de la Transmisión (TNEP)

Implementación en Python de modelos de optimización multinivel (Garcés y Heydari & Barforoushi) y manejo de incertidumbre (curva de duración, método de estimación puntual PEM y reducción de escenarios) aplicados a los sistemas de prueba Garver e IEEE RTS-24.

---

## Requisitos

* **Python 3** (recomendado 3.9+)
* **NumPy**
* **SciPy 1.9 o superior** (requerido para el solver MILP **HiGHS** integrado en `scipy.optimize.milp`)
* **Matplotlib**

Puedes instalar las dependencias necesarias ejecutando:

```bash
pip install numpy "scipy>=1.9.0" matplotlib
```

---

## Estructura del Repositorio

Todos los módulos y scripts ejecutables se encuentran alojados dentro del directorio `p4/codigo/`:

```text
p4/codigo/
├── tnep_data.py                # Datos de entrada de los sistemas (Garver, RTS-24, parámetros)
├── tnep_bilevel.py             # Formulación de los modelos de Garcés (MILP / bilevel)
├── incertidumbre.py            # Curva de duración, PEM y algoritmos de reducción de escenarios
├── heydari2024.py              # Implementación del modelo de Heydari y Barforoushi (2024)
├── run_reto1_garver.py         # Ejecución del Reto 1 sobre el sistema Garver (6 barras)
├── run_reto1_rts24.py          # Ejecución del Reto 1 sobre el sistema IEEE RTS-24
├── run_reto2_incertidumbre.py  # Ejecución del Reto 2 con modelado de incertidumbre
├── run_heydari2024.py          # Validación y pruebas del modelo base de Heydari y Barforoushi
└── run_reto2_heydari.py        # Ejecución del Reto 2 integrado con el modelo de Heydari
```

---

## Instrucciones de Ejecución

1. Ubícate en la carpeta donde se encuentran los archivos del código para asegurar que las importaciones locales (`tnep_data`, `tnep_bilevel`, etc.) funcionen correctamente:

```bash
cd p4/codigo
```

2. Ejecuta los scripts principales en el siguiente orden:

```bash
# 1. Reto 1 - Sistema Garver
python run_reto1_garver.py

# 2. Reto 1 - Sistema IEEE RTS-24
python run_reto1_rts24.py

# 3. Reto 2 - Análisis de incertidumbre (Curva de duración, PEM y reducción de escenarios)
python run_reto2_incertidumbre.py

# 4. Modelo base de Heydari y Barforoushi (2024)
python run_heydari2024.py

# 5. Reto 2 - Aplicación con modelo de Heydari y Barforoushi
python run_reto2_heydari.py
```
