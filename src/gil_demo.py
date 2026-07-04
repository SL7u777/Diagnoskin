"""threading vs multiprocessing sobre una tarea CPU-bound en Python puro.

No se usa `extract_hog` aquí a propósito: OpenCV y scikit-image liberan el
GIL internamente durante su cómputo en C, así que threading SÍ logra
paralelismo real sobre esa tarea (confirmado empíricamente: 3.73x de mejora)
— lo cual contradice el punto que esta demo busca mostrar. Un cálculo en
bytecode Python puro sí queda atrapado por el GIL, que es el caso que
importa demostrar: threading no mejora, multiprocessing sí."""

import multiprocessing as mp
import threading
import time

ITERACIONES_POR_ITEM = 100_000


def split_batches(items, n):
    batch_size = (len(items) + n - 1) // n
    return [items[i : i + batch_size] for i in range(0, len(items), batch_size)]


def _trabajo_cpu_bound(n=ITERACIONES_POR_ITEM):
    x = 0
    for i in range(n):
        x += i * i
    return x


def _procesar_chunk(worker_id, items, progress_queue):
    for i, _ in enumerate(items, start=1):
        _trabajo_cpu_bound()
        if progress_queue is not None:
            progress_queue.put(
                {"worker_id": worker_id, "done": i, "total": len(items)}
            )


def run_threading(items, n_workers, progress_queue=None):
    batches = split_batches(items, n_workers)
    hilos = [
        threading.Thread(target=_procesar_chunk, args=(i + 1, batch, progress_queue))
        for i, batch in enumerate(batches)
    ]
    start = time.perf_counter()
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return time.perf_counter() - start


def run_multiprocessing(items, n_workers, progress_queue=None):
    batches = split_batches(items, n_workers)
    procesos = [
        mp.Process(target=_procesar_chunk, args=(i + 1, batch, progress_queue))
        for i, batch in enumerate(batches)
    ]
    start = time.perf_counter()
    for p in procesos:
        p.start()
    for p in procesos:
        p.join()
    return time.perf_counter() - start
