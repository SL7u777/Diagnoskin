"""Servidor FastAPI: expone las demos del GIL, de inferencia paralela y de
diagnóstico vía Server-Sent Events (SSE), reusando la misma lógica de
src/ que ya consume el CLI (rich).

Correr con: uvicorn server:app --reload --app-dir web  (desde diagnoskin/)
"""

import json
import queue as queue_mod
import sys
import threading
import uuid
from multiprocessing import Manager
from pathlib import Path
from typing import List

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.dataset import build_dataset
from src.diagnose import diagnosticar_lote, diagnosticar_una_imagen
from src.features import extract_hog
from src.gil_demo import run_multiprocessing, run_threading, split_batches
from src.parallel_infer import run_parallel_inference, run_sequential_inference

UPLOADS_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"
EXTENSIONES_PERMITIDAS = {".jpg", ".jpeg", ".png"}
TAMANO_MAX_BYTES = 8 * 1024 * 1024
MAX_ARCHIVOS_POR_TANDA = 50

BASE_DIR = Path(__file__).resolve().parent
app = FastAPI(title="DiagnoSkin — Demo de paralelismo en vivo")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

_manager = Manager()
_estado_lock = threading.Lock()
_estado = {"queue": None, "activo": False}


def _emitir(evento):
    with _estado_lock:
        sse_queue = _estado["queue"]
    if sse_queue is not None:
        sse_queue.put(evento)


def _ejecutar_con_progreso(fn, progress_queue, extra_tags):
    """Corre `fn` (bloqueante) en un hilo de control mientras reenvía cada
    update de `progress_queue` como evento SSE de tipo 'progreso'."""
    resultado = {}

    def _target():
        resultado["valor"] = fn()

    hilo = threading.Thread(target=_target)
    hilo.start()
    while hilo.is_alive() or not progress_queue.empty():
        try:
            update = progress_queue.get(timeout=0.1)
            update.update(extra_tags)
            update["tipo"] = "progreso"
            _emitir(update)
        except queue_mod.Empty:
            continue
    hilo.join()
    return resultado["valor"]


def _lanzar_en_fondo(tarea):
    def _wrapper():
        with _estado_lock:
            _estado["activo"] = True
        try:
            tarea()
        finally:
            _emitir({"tipo": "fin"})
            with _estado_lock:
                _estado["activo"] = False

    threading.Thread(target=_wrapper, daemon=True).start()


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.get("/events")
def events():
    sse_queue = queue_mod.Queue()
    with _estado_lock:
        _estado["queue"] = sse_queue

    def _stream():
        while True:
            try:
                evento = sse_queue.get(timeout=15)
                yield f"data: {json.dumps(evento)}\n\n"
            except queue_mod.Empty:
                yield ": ping\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/iniciar/gil")
def iniciar_gil(n_imagenes: int = 300, procesos: int = 4, raw_dir: str = "data/raw"):
    with _estado_lock:
        if _estado["activo"]:
            return {"status": "ya_hay_una_demo_corriendo"}

    def _tarea():
        image_paths, _ = build_dataset(raw_dir)
        image_paths = image_paths[:n_imagenes]
        lotes = [len(b) for b in split_batches(image_paths, procesos)]

        for modo, run_fn in (("threading", run_threading), ("multiprocessing", run_multiprocessing)):
            _emitir({"tipo": "inicio", "modo": modo, "lotes": lotes})
            progreso_queue = _manager.Queue()
            tiempo = _ejecutar_con_progreso(
                lambda run_fn=run_fn: run_fn(image_paths, procesos, progress_queue=progreso_queue),
                progreso_queue,
                {"modo": modo},
            )
            _emitir({"tipo": "resultado", "modo": modo, "tiempo": tiempo})

    _lanzar_en_fondo(_tarea)
    return {"status": "iniciado"}


@app.post("/iniciar/paralelo")
def iniciar_paralelo(
    modelo: str = "rf",
    procesos: str = "1,2,4",
    n_imagenes: int = 1000,
    processed_dir: str = "data/processed",
    models_dir: str = "models",
):
    with _estado_lock:
        if _estado["activo"]:
            return {"status": "ya_hay_una_demo_corriendo"}

    def _tarea():
        test_df = pd.read_csv(Path(processed_dir) / "test_set.csv")
        image_paths = test_df["image_path"].tolist()[:n_imagenes]
        lista_procesos = [int(p) for p in procesos.split(",")]

        tiempos = {}
        for n in lista_procesos:
            lotes = [len(b) for b in split_batches(image_paths, n)]
            _emitir({"tipo": "inicio", "procesos": n, "lotes": lotes})

            progreso_queue = _manager.Queue()

            def _correr(n=n, progreso_queue=progreso_queue):
                if n == 1:
                    tiempo, _ = run_sequential_inference(
                        image_paths, modelo, models_dir, progress_queue=progreso_queue
                    )
                else:
                    tiempo, _ = run_parallel_inference(
                        image_paths, modelo, n, models_dir, progress_queue=progreso_queue
                    )
                return tiempo

            tiempo = _ejecutar_con_progreso(_correr, progreso_queue, {"procesos": n})
            tiempos[n] = tiempo
            _emitir({"tipo": "resultado_procesos", "procesos": n, "tiempo": tiempo})

        t_base = tiempos[lista_procesos[0]]
        speedups = {n: t_base / tiempos[n] for n in lista_procesos}
        _emitir({"tipo": "speedup_final", "tiempos": tiempos, "speedups": speedups})

    _lanzar_en_fondo(_tarea)
    return {"status": "iniciado"}


@app.post("/diagnosticar")
async def diagnosticar(archivos: List[UploadFile] = File(...), modelo: str = "rf"):
    """1 imagen = respuesta instantánea; varias = inferencia paralela con
    progreso en vivo por /events."""
    if not archivos:
        raise HTTPException(400, "No se recibió ninguna imagen.")
    if len(archivos) > MAX_ARCHIVOS_POR_TANDA:
        raise HTTPException(400, f"Máximo {MAX_ARCHIVOS_POR_TANDA} imágenes por tanda.")

    with _estado_lock:
        if _estado["activo"]:
            return {"status": "ya_hay_una_demo_corriendo"}

    tanda_dir = UPLOADS_DIR / uuid.uuid4().hex
    tanda_dir.mkdir(parents=True, exist_ok=True)

    rutas_guardadas = []
    nombres_originales = {}
    for archivo in archivos:
        extension = Path(archivo.filename or "").suffix.lower()
        if extension not in EXTENSIONES_PERMITIDAS:
            raise HTTPException(400, f"Extensión no permitida: {archivo.filename}")

        contenido = await archivo.read()
        if len(contenido) > TAMANO_MAX_BYTES:
            raise HTTPException(400, f"Archivo demasiado grande: {archivo.filename}")

        # Nombre generado por el servidor, nunca el del cliente, para
        # evitar path traversal al escribir a disco.
        ruta = tanda_dir / f"{uuid.uuid4().hex}{extension}"
        ruta.write_bytes(contenido)

        try:
            extract_hog(ruta)
        except Exception:
            ruta.unlink(missing_ok=True)
            raise HTTPException(400, f"No se pudo leer la imagen: {archivo.filename}")

        rutas_guardadas.append(ruta)
        nombres_originales[str(ruta)] = archivo.filename

    if len(rutas_guardadas) == 1:
        resultado = diagnosticar_una_imagen(rutas_guardadas[0], modelo)
        resultado["archivo"] = nombres_originales[resultado["archivo"]]
        return {"status": "listo", "resultados": [resultado]}

    def _tarea():
        n_procesos = min(len(rutas_guardadas), 4)
        lotes = [len(b) for b in split_batches(rutas_guardadas, n_procesos)]
        _emitir({"tipo": "inicio", "procesos": n_procesos, "lotes": lotes})

        progreso_queue = _manager.Queue()
        elapsed, resultados = _ejecutar_con_progreso(
            lambda: diagnosticar_lote(
                rutas_guardadas, modelo, n_procesos, progress_queue=progreso_queue
            ),
            progreso_queue,
            {"procesos": n_procesos},
        )
        for r in resultados:
            r["archivo"] = nombres_originales.get(r["archivo"], r["archivo"])
        _emitir({"tipo": "diagnostico_final", "resultados": resultados, "tiempo": elapsed})

    _lanzar_en_fondo(_tarea)
    return {"status": "iniciado"}
