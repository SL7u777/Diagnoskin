"""Traduce la predicción del modelo (mel/nv/bcc/...) a algo legible para un
médico: nombre de la lesión, nivel de riesgo y una recomendación corta."""

import multiprocessing as mp
import time

from src.features import extract_hog
from src.gil_demo import split_batches
from src.train import load_model

CLASE_INFO = {
    "mel": {
        "nombre": "Melanoma",
        "riesgo": "maligno",
        "mensaje": "Clase crítica — derivar a especialista con urgencia.",
    },
    "bcc": {
        "nombre": "Carcinoma basocelular",
        "riesgo": "maligno",
        "mensaje": "Maligno — requiere evaluación dermatológica.",
    },
    "akiec": {
        "nombre": "Queratosis actínica",
        "riesgo": "premaligno",
        "mensaje": "Lesión premaligna — seguimiento recomendado.",
    },
    "bkl": {
        "nombre": "Queratosis benigna",
        "riesgo": "benigno",
        "mensaje": "Hallazgo benigno.",
    },
    "nv": {
        "nombre": "Nevus melanocítico",
        "riesgo": "benigno",
        "mensaje": "Lunar común, benigno.",
    },
    "df": {
        "nombre": "Dermatofibroma",
        "riesgo": "benigno",
        "mensaje": "Hallazgo benigno.",
    },
    "vasc": {
        "nombre": "Lesión vascular",
        "riesgo": "benigno",
        "mensaje": "Hallazgo benigno.",
    },
}


def _info_clinica(clase):
    return CLASE_INFO.get(
        clase, {"nombre": clase, "riesgo": "desconocido", "mensaje": ""}
    )


def diagnosticar_una_imagen(image_path, model_name, models_dir="models"):
    """Diagnóstico instantáneo de 1 imagen: no usa multiprocessing, no
    tiene sentido paralelizar sobre una sola imagen."""
    model = load_model(model_name, models_dir)
    features = extract_hog(image_path)
    clase = model.predict([features])[0]

    confianza = None
    if hasattr(model, "predict_proba"):
        proba = model.predict_proba([features])[0]
        confianza = float(max(proba))

    resultado = {"archivo": str(image_path), "clase": str(clase), "confianza": confianza}
    resultado.update(_info_clinica(clase))
    return resultado


def _diagnosticar_chunk(worker_id, image_paths, model_name, models_dir, progress_queue, result_queue):
    model = load_model(model_name, models_dir)

    features_batch = []
    for i, path in enumerate(image_paths, start=1):
        features_batch.append(extract_hog(path))
        if progress_queue is not None:
            progress_queue.put(
                {"worker_id": worker_id, "done": i, "total": len(image_paths)}
            )

    predicciones = model.predict(features_batch) if features_batch else []
    confianzas = [None] * len(predicciones)
    if features_batch and hasattr(model, "predict_proba"):
        probas = model.predict_proba(features_batch)
        confianzas = [float(max(p)) for p in probas]

    resultados = [
        {"archivo": str(path), "clase": str(clase), "confianza": confianza}
        for path, clase, confianza in zip(image_paths, predicciones, confianzas)
    ]
    result_queue.put({"worker_id": worker_id, "resultados": resultados})


def diagnosticar_lote(image_paths, model_name, n_procesos, models_dir="models", progress_queue=None):
    """Como `parallel_infer.py`, pero calculando también la confianza
    (`predict_proba`) por imagen, útil para el médico en cada resultado."""
    manager = mp.Manager()
    result_queue = manager.Queue()
    if progress_queue is None:
        progress_queue = manager.Queue()

    batches = split_batches(image_paths, max(1, n_procesos))
    procesos = [
        mp.Process(
            target=_diagnosticar_chunk,
            args=(i + 1, batch, model_name, models_dir, progress_queue, result_queue),
        )
        for i, batch in enumerate(batches)
    ]

    start = time.perf_counter()
    for p in procesos:
        p.start()

    partes = [result_queue.get() for _ in procesos]
    for p in procesos:
        p.join()
    elapsed = time.perf_counter() - start

    resultados = []
    for parte in sorted(partes, key=lambda r: r["worker_id"]):
        resultados.extend(parte["resultados"])

    for resultado in resultados:
        resultado.update(_info_clinica(resultado["clase"]))

    return elapsed, resultados
