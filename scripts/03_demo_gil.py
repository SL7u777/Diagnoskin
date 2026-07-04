"""Demo en vivo: threading (el GIL bloquea el paralelismo real) vs
multiprocessing (paralelismo real, sin GIL compartido) sobre una tarea
CPU-bound en Python puro (ver src/gil_demo.py)."""

import argparse
import queue as queue_mod
import sys
import threading
from multiprocessing import Manager
from pathlib import Path

from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.dataset import build_dataset
from src.gil_demo import run_multiprocessing, run_threading, split_batches

console = Console()


def _run_with_live_progress(run_fn, image_paths, n_workers, progress_queue, titulo):
    batches = split_batches(image_paths, n_workers)
    resultado = {}

    def _target():
        resultado["elapsed"] = run_fn(image_paths, n_workers, progress_queue=progress_queue)

    hilo_control = threading.Thread(target=_target)

    with Progress(
        TextColumn("[bold]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        tasks = {
            i + 1: progress.add_task(f"{titulo} — proceso {i + 1}", total=len(batch))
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

    return resultado["elapsed"]


def main():
    parser = argparse.ArgumentParser(description="Demo en vivo: threading vs multiprocessing (GIL).")
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument(
        "--n-imagenes", type=int, default=300, help="Cuántas imágenes usar para la demo"
    )
    parser.add_argument("--procesos", type=int, default=4)
    args = parser.parse_args()

    console.print("[bold]Cargando imágenes de muestra...[/bold]")
    image_paths, _ = build_dataset(args.raw_dir)
    image_paths = image_paths[: args.n_imagenes]
    console.print(f"Usando {len(image_paths)} imágenes para la demo.\n")

    console.rule("[bold red]threading — el GIL bloquea el paralelismo real")
    t_threading = _run_with_live_progress(
        run_threading, image_paths, args.procesos, queue_mod.Queue(), "threading"
    )

    console.rule("[bold green]multiprocessing — paralelismo real, sin GIL compartido")
    t_multiproc = _run_with_live_progress(
        run_multiprocessing, image_paths, args.procesos, Manager().Queue(), "multiprocessing"
    )

    tabla = Table(title="Resultado: threading vs multiprocessing (CPU-bound)")
    tabla.add_column("Estrategia")
    tabla.add_column("Tiempo (s)", justify="right")
    tabla.add_row("threading", f"{t_threading:.2f}")
    tabla.add_row("multiprocessing", f"{t_multiproc:.2f}")
    console.print(tabla)

    mejora = t_threading / t_multiproc if t_multiproc > 0 else 0
    console.print(f"\n[bold]multiprocessing fue {mejora:.2f}x más rápido que threading[/bold]")


if __name__ == "__main__":
    main()
