"""Corre todos los scripts del proyecto, uno tras otro, y deja los resultados en
resultados/*.csv y un registro en resultados/registro_corrida.txt.

Uso:  python correr_todo.py --solver gurobi          (o --solver appsi_highs)
      python correr_todo.py --solver gurobi --sin-largos

  --sin-largos: omite los dos pasos mas pesados (RTS24 multicontingencia y
                sensibilidad de M y Gamma).

Si un script falla, se anota el error y se sigue con el siguiente.
"""
import argparse
import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))

# (script, argumentos extra, usa --solver, es largo)
PASOS = [
    ("validar_garver.py", [], True, False),
    ("validar_garver_1970.py", [], True, False),
    ("validar_rts24.py", ["--caso", "nc"], True, False),
    ("validar_heydari.py", [], True, False),
    ("comparar_metodologias.py", [], True, False),
    (os.path.join("verificacion_independiente", "enumerar_garver.py"), [], False, False),
    (os.path.join("verificacion_independiente", "verificar_rts_heydari.py"), [], False, False),
    ("sensibilidad_bigM.py", [], True, True),
    ("validar_rts24.py", ["--caso", "mc"], True, True),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="appsi_highs", help="gurobi o appsi_highs")
    ap.add_argument("--sin-largos", action="store_true",
                    help="omite RTS24 multicontingencia y sensibilidad de M y Gamma")
    a = ap.parse_args()

    os.makedirs(os.path.join(AQUI, "resultados"), exist_ok=True)
    registro = os.path.join(AQUI, "resultados", "registro_corrida.txt")
    resumen = []
    with open(registro, "w", encoding="utf-8") as log:
        log.write(f"Solver: {a.solver}\n")
        for script, extra, usa_solver, largo in PASOS:
            nombre = " ".join([script] + extra)
            if largo and a.sin_largos:
                resumen.append((nombre, "omitido", 0.0))
                continue
            cmd = [sys.executable, os.path.join(AQUI, script)] + extra
            if usa_solver:
                cmd += ["--solver", a.solver]
            print(f">>> {nombre} ...", flush=True)
            log.write(f"\n===== {nombre} =====\n")
            log.flush()
            t = time.time()
            r = subprocess.run(cmd, cwd=AQUI, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace")
            dt = time.time() - t
            log.write(r.stdout)
            log.flush()
            estado = "ok" if r.returncode == 0 else f"ERROR (codigo {r.returncode})"
            resumen.append((nombre, estado, dt))
            print(f"    {estado} en {dt:.0f} s", flush=True)
            if r.returncode != 0:
                print("    " + "\n    ".join(r.stdout.strip().splitlines()[-6:]), flush=True)
        log.write("\n===== RESUMEN =====\n")
        for nombre, estado, dt in resumen:
            log.write(f"{nombre:60s} {estado:20s} {dt:8.0f} s\n")

    print("\nResumen:")
    for nombre, estado, dt in resumen:
        print(f"  {nombre:60s} {estado:20s} {dt:8.0f} s")
    print(f"\nResultados en {os.path.join(AQUI, 'resultados')} (CSV) y registro en {registro}")


if __name__ == "__main__":
    main()
