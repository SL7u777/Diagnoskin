"""Traduce la predicción del modelo (mel/nv/bcc/...) a algo legible para un
médico: nombre de la lesión, nivel de riesgo y una recomendación corta.

Ahora también devuelve las 3 clases más probables (top) y un flag de
advertencia cuando el modelo tiene dudas o cuando una clase maligna/premaligna
aparece en el top aunque no gane la predicción."""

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

# Umbrales para el sistema de advertencia
UMBRAL_CONFIANZA_BAJA = 0.50      # <50% = "no está seguro"
UMBRAL_DUDA_ENTRE_TOP2 = 0.10     # diff top1-top2 <10% = "duda entre dos"
UMBRAL_MALIGNO_EN_TOP = 0.15      # ≥15% de prob para una maligna = ojo


def _info_clinica(clase):
    return CLASE_INFO.get(
        clase, {"nombre": clase, "riesgo": "desconocido", "mensaje": ""}
    )


def _construir_top(model, features_row):
    """Devuelve las 3 clases más probables como lista de dicts (o None si el
    modelo no tiene predict_proba)."""
    if not hasattr(model, "predict_proba"):
        return None
    proba = model.predict_proba([features_row])[0]
    classes = list(model.classes_)
    pares = sorted(zip(classes, proba.tolist()), key=lambda p: p[1], reverse=True)
    top = []
    for clase, prob in pares[:3]:
        info = _info_clinica(clase)
        top.append({
            "clase": str(clase),
            "nombre": info["nombre"],
            "riesgo": info["riesgo"],
            "confianza": float(prob),
        })
    return top


def _calcular_advertencia(top, confianza):
    """Sistema de advertencias sobre falsos negativos peligrosos.
    Devuelve {'nivel': 'alto'|'medio', 'mensaje': str} o None si todo OK.

    Reglas (en orden de prioridad):
      1. ALTO: el ganador es benigno pero una clase maligna/premaligna está
         en el top-3 con probabilidad ≥15%.
      2. MEDIO: la confianza global es <50%.
      3. MEDIO: la diferencia entre top-1 y top-2 es <10%.
    """
    if not top:
        return None

    top1 = top[0]

    # Regla 1: falso negativo posible (benigno gana pero hay maligno cerca)
    if top1["riesgo"] == "benigno":
        for t in top[1:]:
            if t["riesgo"] in ("maligno", "premaligno") and t["confianza"] >= UMBRAL_MALIGNO_EN_TOP:
                return {
                    "nivel": "alto",
                    "mensaje": (
                        f"El resultado principal es benigno, pero '{t['nombre']}' "
                        f"({t['riesgo']}) también es una posibilidad significativa "
                        f"({t['confianza']*100:.1f}%). Ante criterios ABCDE positivos "
                        f"(asimetría, bordes irregulares, color desigual, diámetro >6mm, "
                        f"evolución), consulta a un dermatólogo aunque el resultado sea benigno."
                    ),
                }

    # Regla 2: confianza global baja
    if confianza is not None and confianza < UMBRAL_CONFIANZA_BAJA:
        return {
            "nivel": "medio",
            "mensaje": (
                f"Confianza del modelo baja ({confianza*100:.1f}%). "
                f"El resultado es incierto. Si tienes dudas clínicas, "
                f"considera una segunda opinión."
            ),
        }

    # Regla 3: duda entre dos clases muy próximas
    if len(top) >= 2 and (top[0]["confianza"] - top[1]["confianza"]) < UMBRAL_DUDA_ENTRE_TOP2:
        return {
            "nivel": "medio",
            "mensaje": (
                f"El modelo duda entre '{top[0]['nombre']}' y '{top[1]['nombre']}'. "
                f"Considera evaluación clínica para desambiguar."
            ),
        }

    return None


def diagnosticar_una_imagen(image_path, model_name, models_dir="models"):
    """Diagnóstico instantáneo de 1 imagen: no usa multiprocessing, no
    tiene sentido paralelizar sobre una sola imagen."""
    model = load_model(model_name, models_dir)
    features = extract_hog(image_path)
    clase = model.predict([features])[0]

    confianza = None
    top = None
    advertencia = None
    if hasattr(model, "predict_proba"):
        proba = model.predict_proba([features])[0]
        confianza = float(max(proba))
        top = _construir_top(model, features)
        advertencia = _calcular_advertencia(top, confianza)

    resultado = {
        "archivo": str(image_path),
        "clase": str(clase),
        "confianza": confianza,
        "top": top,
        "advertencia": advertencia,
    }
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
    tops = [None] * len(predicciones)
    if features_batch and hasattr(model, "predict_proba"):
        probas = model.predict_proba(features_batch)
        classes = list(model.classes_)
        confianzas = [float(max(p)) for p in probas]
        tops = []
        for p in probas:
            pares = sorted(zip(classes, p.tolist()), key=lambda x: x[1], reverse=True)
            item = []
            for c, pr in pares[:3]:
                info = _info_clinica(c)
                item.append({
                    "clase": str(c),
                    "nombre": info["nombre"],
                    "riesgo": info["riesgo"],
                    "confianza": float(pr),
                })
            tops.append(item)

    resultados = []
    for path, clase, conf, top in zip(image_paths, predicciones, confianzas, tops):
        advertencia = _calcular_advertencia(top, conf) if top else None
        resultados.append({
            "archivo": str(path),
            "clase": str(clase),
            "confianza": conf,
            "top": top,
            "advertencia": advertencia,
        })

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