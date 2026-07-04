"""Aporte central del proyecto: divide las imágenes en N lotes iguales (uno
por proceso), cada uno extrae HOG y predice de forma independiente."""

import multiprocessing as mp
import time

from src.features import extract_hog
from src.gil_demo import split_batches
from src.train import load_model


def _infer_chunk(worker_id, image_paths, model_name, models_dir, progress_queue, result_queue):
    model = load_model(model_name, models_dir)

    features_batch = []
    for i, path in enumerate(image_paths, start=1):
        features_batch.append(extract_hog(path))
        if progress_queue is not None:
            progress_queue.put(
                {"worker_id": worker_id, "done": i, "total": len(image_paths)}
            )

    predicciones = model.predict(features_batch) if features_batch else []
    result_queue.put(
        {
            "worker_id": worker_id,
            "predictions": list(zip((str(p) for p in image_paths), predicciones)),
        }
    )


def run_parallel_inference(
    image_paths, model_name, n_procesos, models_dir="models", progress_queue=None
):
    """Retorna (tiempo_transcurrido, predicciones)."""
    manager = mp.Manager()
    result_queue = manager.Queue()
    if progress_queue is None:
        progress_queue = manager.Queue()

    batches = split_batches(image_paths, n_procesos)
    procesos = [
        mp.Process(
            target=_infer_chunk,
            args=(i + 1, batch, model_name, models_dir, progress_queue, result_queue),
        )
        for i, batch in enumerate(batches)
    ]

    start = time.perf_counter()
    for p in procesos:
        p.start()

    resultados = [result_queue.get() for _ in procesos]
    for p in procesos:
        p.join()
    elapsed = time.perf_counter() - start

    predicciones = []
    for r in sorted(resultados, key=lambda r: r["worker_id"]):
        predicciones.extend(r["predictions"])
    return elapsed, predicciones


def run_sequential_inference(image_paths, model_name, models_dir="models", progress_queue=None):
    """Baseline secuencial para el cálculo de speedup."""
    model = load_model(model_name, models_dir)

    features_batch = []
    start = time.perf_counter()
    for i, path in enumerate(image_paths, start=1):
        features_batch.append(extract_hog(path))
        if progress_queue is not None:
            progress_queue.put({"worker_id": 1, "done": i, "total": len(image_paths)})

    predicciones = model.predict(features_batch) if features_batch else []
    elapsed = time.perf_counter() - start
    return elapsed, list(zip((str(p) for p in image_paths), predicciones))
