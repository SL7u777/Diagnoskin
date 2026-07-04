"""Demo principal en vivo: inferencia paralela con multiprocessing (un
proceso por lote) sobre el set de test, comparando 1 vs 2 vs 4 procesos
con progreso en vivo por proceso y speedup medido."""

import argparse
import queue as queue_mod
import sys
import threading
from multiprocessing import Manager
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.gil_demo import split_batches
from src.parallel_infer import run_parallel_inference, run_sequential_inference

console = Console()


def _run_live(n_procesos, image_paths, modelo, models_dir):
    manager = Manager()
    progress_queue = manager.Queue()
    resultado = {}

    def _target():
        if n_procesos == 1:
            resultado["elapsed"], resultado["predicciones"] = run_sequential_inference(
                image_paths, modelo, models_dir, progress_queue=progress_queue
            )
        else:
            resultado["elapsed"], resultado["predicciones"] = run_parallel_inference(
                image_paths, modelo, n_procesos, models_dir, progress_queue=progress_queue
            )

    hilo_control = threading.Thread(target=_target)

    batches = split_batches(image_paths, n_procesos)
    with Progress(
        TextColumn("[bold]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        tasks = {
            i + 1: progress.add_task(f"Proceso {i + 1} (núcleo {i + 1})", total=len(batch))
            for i, batch in enumerate(batches)
        }
        hilo_control.start()
        while hilo_control.is_alive() or not progress_queue.empty():
            try:
                update = progress_queue.get(timeout=0.1)
                progress.update(tasks[update["worker_id"]], completed=update["done"])
            except queue_mod.Empty:
                continue
        hilo_control.join()

    return resultado["elapsed"], resultado["predicciones"]


def _plot_speedup(tiempos, output_path):
    procesos = sorted(tiempos)
    t_base = tiempos[procesos[0]]
    speedups = [t_base / tiempos[p] for p in procesos]

    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar([str(p) for p in procesos], speedups, color="#2e7d32")
    ax.set_xlabel("Número de procesos")
    ax.set_ylabel("Speedup (T_secuencial / T_paralelo)")
    ax.set_title("Speedup medido — HAM10000")
    for i, s in enumerate(speedups):
        ax.text(i, s, f"{s:.2f}x", ha="center", va="bottom")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(
        description="Demo en vivo de inferencia paralela con multiprocessing."
    )
    parser.add_argument("--modelo", choices=["rf", "svm", "knn"], default="rf")
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--models-dir", default="models")
    parser.add_argument("--outputs-dir", default="outputs")
    parser.add_argument("--n-imagenes", type=int, default=1000, help="Cuántas imágenes de test usar")
    parser.add_argument(
        "--procesos", default="1,2,4", help="Lista de procesos a comparar, ej: 1,2,4"
    )
    args = parser.parse_args()

    test_df = pd.read_csv(Path(args.processed_dir) / "test_set.csv")
    image_paths = test_df["image_path"].tolist()[: args.n_imagenes]
    console.print(f"Usando {len(image_paths)} imágenes de test.\n")

    lista_procesos = [int(p) for p in args.procesos.split(",")]
    tiempos = {}
    for n in lista_procesos:
        console.rule(f"[bold cyan]Ejecutando con {n} proceso(s)")
        elapsed, _ = _run_live(n, image_paths, args.modelo, args.models_dir)
        tiempos[n] = elapsed
        console.print(f"Tiempo: {elapsed:.2f}s\n")

    tabla = Table(title="Speedup — Secuencial vs Paralelo")
    tabla.add_column("Procesos")
    tabla.add_column("Tiempo (s)", justify="right")
    tabla.add_column("Speedup", justify="right")
    t_base = tiempos[lista_procesos[0]]
    for n in lista_procesos:
        tabla.add_row(str(n), f"{tiempos[n]:.2f}", f"{t_base / tiempos[n]:.2f}x")
    console.print(tabla)

    if len(lista_procesos) > 1:
        outputs_dir = Path(args.outputs_dir)
        outputs_dir.mkdir(parents=True, exist_ok=True)
        _plot_speedup(tiempos, outputs_dir / "speedup.png")
        console.print(f"\nGráfica guardada en {outputs_dir / 'speedup.png'}")


if __name__ == "__main__":
    main()
