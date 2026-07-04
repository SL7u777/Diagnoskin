"""Diagnóstico de lesiones nuevas desde la terminal (paridad con la web):
1 imagen = respuesta instantánea; varias = inferencia paralela.

Uso: python scripts/06_diagnosticar.py foto1.jpg foto2.jpg ...
"""

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.diagnose import diagnosticar_lote, diagnosticar_una_imagen

console = Console()

DISCLAIMER = (
    "Herramienta de apoyo al tamizaje — no reemplaza el diagnóstico de un "
    "dermatólogo. Ante cualquier resultado premaligno o maligno, derivar a "
    "especialista."
)

COLOR_RIESGO = {"benigno": "green", "premaligno": "yellow", "maligno": "red"}


def _imprimir_resultado(resultado):
    color = COLOR_RIESGO.get(resultado["riesgo"], "white")
    confianza = (
        f" ({resultado['confianza'] * 100:.1f}% confianza)"
        if resultado.get("confianza") is not None
        else ""
    )
    console.print(
        Panel(
            f"[bold]{resultado['nombre']}[/bold]{confianza}\n{resultado['mensaje']}",
            title=resultado["archivo"],
            border_style=color,
        )
    )


def main():
    parser = argparse.ArgumentParser(description="Diagnostica lesiones nuevas (CLI).")
    parser.add_argument("imagenes", nargs="+", help="Rutas de imágenes a diagnosticar")
    parser.add_argument("--modelo", choices=["rf", "svm", "knn"], default="rf")
    parser.add_argument("--models-dir", default="models")
    args = parser.parse_args()

    console.print(Panel(DISCLAIMER, border_style="yellow"))

    if len(args.imagenes) == 1:
        resultado = diagnosticar_una_imagen(args.imagenes[0], args.modelo, args.models_dir)
        _imprimir_resultado(resultado)
    else:
        n_procesos = min(len(args.imagenes), 4)
        console.print(
            f"Diagnosticando {len(args.imagenes)} imágenes con {n_procesos} procesos...\n"
        )
        _, resultados = diagnosticar_lote(
            args.imagenes, args.modelo, n_procesos, args.models_dir
        )
        for resultado in resultados:
            _imprimir_resultado(resultado)


if __name__ == "__main__":
    main()
