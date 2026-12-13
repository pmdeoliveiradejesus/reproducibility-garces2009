"""
correr_todo.py — regenera todos los datos, resultados y figuras del Proyecto 4.
Uso:  python correr_todo.py [--solver auto|gurobi|highs]
Tiempo aproximado con HiGHS (4 núcleos): verificar <1 min, Reto 1 9 min, sensibilidad 3 min, Reto 2 40 min.
Cada paso deja su bitácora en ../resultados/*_log.txt.
"""
import argparse
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RES = AQUI.parent / "resultados"


def correr(args, log):
    print(f"> python {' '.join(args)}   (bitácora: resultados/{log})", flush=True)
    with open(RES / log, "w", encoding="utf-8") as f:
        r = subprocess.run([sys.executable, *args], cwd=AQUI, stdout=f, stderr=subprocess.STDOUT)
    if r.returncode:
        sys.exit(f"falló: {' '.join(args)} (ver resultados/{log})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="auto", choices=["auto", "gurobi", "highs"])
    sv = ["--solver", ap.parse_args().solver]
    RES.mkdir(exist_ok=True)
    correr(["construir_datos.py"], "construir_datos_log.txt")
    correr(["verificar.py", *sv], "verificar_log.txt")
    correr(["validar_reto1.py", "--multicont", *sv], "reto1_log.txt")
    correr(["validar_reto1.py", "--sensibilidad", *sv], "sensibilidad_log.txt")
    correr(["reto2.py", "todo", "--kkt", *sv], "reto2_log.txt")
    print("listo")


if __name__ == "__main__":
    main()
