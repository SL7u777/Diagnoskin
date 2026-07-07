# DiagnoSkin

Clasificación paralela de lunares (lesiones dermoscópicas) para apoyar la detección temprana de melanoma, usando `multiprocessing` en Python. Proyecto del curso de Computación Paralela — 2026.

**Autores:** Erick Ortega Moran — Isaac Martel Balvin

---

## El problema clínico

El melanoma representa apenas el 1% de los cánceres de piel, pero causa más del 75% de las muertes por esta causa. La supervivencia a 5 años es del 93.5% si se detecta a tiempo, pero cae por debajo del 15% en estadio metastásico. En Perú la situación es más crítica: según Ziegler-Rodriguez et al. (INEN, 2025), el 59.5% de los casos se diagnostica ya en estadio III o IV, y la supervivencia a 5 años es de apenas el 36%.

Los modelos de machine learning ya clasifican imágenes dermoscópicas con más del 85% de exactitud (Hasan et al., 2020). El cuello de botella no es la exactitud, es la **velocidad**: procesar miles de imágenes una por una es inviable en un entorno clínico con grandes volúmenes de datos.

## Por qué multiprocessing (y no threading)

Python (CPython) tiene un GIL (Global Interpreter Lock): un mutex que permite que solo un hilo ejecute bytecode a la vez, incluso con varios núcleos de CPU disponibles.

- **Tareas I/O-bound** (leer disco, red): `threading` sí ayuda, porque el GIL se libera mientras se espera la I/O.
- **Tareas CPU-bound en Python puro**: `threading` **no** mejora el rendimiento — el GIL bloquea los hilos igual. La solución es `multiprocessing`, donde cada proceso tiene su propio intérprete y su propia GIL.

**Matiz importante:** no todo código "pesado" en Python está atrapado por el GIL. Librerías como OpenCV y scikit-image liberan el GIL internamente durante su cómputo en C — lo comprobamos empíricamente (ver "Notas técnicas"). Por eso `scripts/03_demo_gil.py` usa un cálculo en Python puro, no HOG real, como tarea de demostración: es la única forma de mostrar el problema del GIL de manera confiable.

```
Speedup = T_secuencial / T_paralelo
```

Con 4 núcleos el speedup ideal sería 4x; en la práctica se espera 2.5x–3.5x por el overhead de comunicación entre procesos (Triguero et al., 2024). Ese speedup real se mide en la etapa de inferencia (`scripts/04_demo_paralelo.py`), que sí usa HOG y el modelo entrenado — ahí no se compara contra threading, solo se mide cuánto ayuda multiprocessing frente a sí mismo.

## Conexión con el paper de referencia

Este proyecto sigue la metodología de Huarote-Zegarra, R.E. *"Modelo de aprendizaje de señales electroencefalograma para mejorar la detección de convulsiones de crisis de ausencia en pacientes infantes neuropediátricos"* (DYNA Ingeniería e Industria, 2024): mismos modelos (Random Forest, SVM, KNN) y mismo marco de evaluación (sensibilidad, especificidad, exactitud, matriz de confusión). El paper aplica su pipeline de forma **secuencial** sobre señales EEG. El aporte de DiagnoSkin es aplicar ese marco sobre imágenes dermoscópicas y **paralelizar la etapa de inferencia** con `multiprocessing`, algo que el paper no explora.

## Dataset — HAM10000

- **Nombre:** Human Against Machine with 10000 training images
- **Autores:** Tschandl, Rosendahl y Kittler (*Scientific Data*, 2018)
- **Total:** 10,015 imágenes JPEG dermoscópicas, 7 clases
- **Fuente:** https://www.kaggle.com/datasets/kmader/skin-cancer-mnist-ham10000

| Código | Lesión | N° imágenes |
|---|---|---|
| mel | Melanoma (clase crítica) | 1,113 |
| nv | Nevus melanocítico | 6,705 |
| bcc | Carcinoma basocelular | 514 |
| bkl | Queratosis benigna | 1,099 |
| akiec | Queratosis actínica | 327 |
| df | Dermatofibroma | 115 |
| vasc | Lesión vascular | 142 |

El dataset **no se sube al repositorio** (pesa varios GB). Se descarga de Kaggle y se coloca bajo `data/raw/` (cualquier subcarpeta interna sirve; los scripts buscan las imágenes recursivamente por `image_id` y el `*metadata*.csv` correspondiente).

## Estructura del proyecto

```
diagnoskin/
├── data/
│   ├── raw/                 # imágenes HAM10000 + metadata.csv (no se sube)
│   └── processed/           # features .npy + test_set.csv (generado, no se sube)
├── models/                  # modelo_rf.pkl / modelo_svm.pkl / modelo_knn.pkl (no se sube)
├── outputs/                 # speedup.png, matriz_confusion.png
├── src/                     # lógica reutilizada por CLI y por la web
│   ├── dataset.py           # carga metadata + resuelve rutas de imagen
│   ├── features.py          # extracción de características: HOG + histogramas de color (HSV, LAB) + estadísticas RGB
│   ├── train.py             # entrenamiento secuencial (RF/SVM/KNN, n_jobs=1)
│   ├── metrics.py           # sensibilidad/especificidad/exactitud + matriz de confusión
│   ├── gil_demo.py          # threading vs multiprocessing (demo del GIL)
│   ├── parallel_infer.py    # inferencia paralela con multiprocessing (el aporte central)
│   └── diagnose.py          # capa clínica: diagnóstico legible, top-3 predicciones y sistema de advertencia
├── scripts/
│   ├── 01_preprocesar.py    # split train/test + extracción de características de entrenamiento
│   ├── 02_entrenar.py       # entrena y guarda el modelo
│   ├── 03_demo_gil.py       # demo en vivo (terminal): threading vs multiprocessing
│   ├── 04_demo_paralelo.py  # demo en vivo (terminal): inferencia con 1/2/4 procesos + speedup
│   ├── 05_evaluar.py        # métricas finales + matriz de confusión 7x7
│   └── 06_diagnosticar.py   # diagnóstico de lesiones nuevas (CLI)
├── web/                     # misma demo, con interfaz web (FastAPI + SSE)
│   ├── server.py
│   ├── templates/index.html # SPA: diagnóstico, historial, comparar, demos técnicas, guía clínica
│   └── static/
│       ├── app.js
│       └── styles.css
├── requirements.txt
└── .gitignore
```

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate      # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Descargar el dataset de Kaggle y descomprimirlo dentro de `data/raw/`.

## Orden de ejecución

```bash
python scripts/01_preprocesar.py
python scripts/02_entrenar.py --modelo rf
python scripts/03_demo_gil.py --procesos 4
python scripts/04_demo_paralelo.py --modelo rf --procesos 1,2,4
python scripts/05_evaluar.py --modelo rf --procesos 4
```

## Demo en vivo

**Terminal (`rich`)** — ideal para explicar el problema del GIL paso a paso o grabar pantalla:

```bash
python scripts/03_demo_gil.py
python scripts/04_demo_paralelo.py
```

Cada proceso muestra su propia barra de progreso en tiempo real; al final se imprime la tabla de speedup.

**Web (FastAPI + Server-Sent Events)** — misma lógica, interfaz más vistosa para exponer frente a público:

```bash
cd diagnoskin
uvicorn server:app --reload --app-dir web
```

Abrir `http://localhost:8000` y navegar a las secciones "GIL vs multiprocessing" e "Inferencia paralela" en el menú lateral, cada una con su botón para iniciar la demo. Las barras de progreso se actualizan en vivo vía `EventSource`, sin recargar la página.

## Diagnóstico de lesiones nuevas

> **Aviso:** esta es una herramienta de apoyo al tamizaje — no reemplaza el diagnóstico de un dermatólogo. Ante cualquier resultado premaligno o maligno, se debe derivar a un especialista.

Investigamos cómo un médico sube este tipo de imágenes en la práctica real: en consulta normal fotografía **una lesión a la vez** con un dermatoscopio y necesita el resultado al instante; solo en escenarios de mapeo corporal/screening de pacientes de alto riesgo se cargan varias imágenes a la vez. Por eso la app soporta ambos flujos:

- **1 imagen** → diagnóstico instantáneo (sin `multiprocessing`, no tiene sentido paralelizar sobre una sola imagen).
- **Varias imágenes a la vez** → se activa la inferencia paralela (hasta 4 procesos), simulando un día de screening, con las mismas barras de progreso en vivo.

Terminal:

```bash
python scripts/06_diagnosticar.py ruta/a/lesion.jpg
python scripts/06_diagnosticar.py lesion1.jpg lesion2.jpg lesion3.jpg
```

Web: en `http://localhost:8000`, sección "Diagnóstico" → seleccionar 1 o varias imágenes (o capturar directamente con la cámara del dispositivo) → botón "Diagnosticar". Cada resultado se muestra en una tarjeta con la clase (en español), el nivel de riesgo (benigno/premaligno/maligno, con color) y un mensaje clínico corto; `mel` y `bcc` se resaltan como críticos.

Cada diagnóstico incluye además:

- **Top-3 predicciones**: las 3 clases más probables con su nivel de confianza, no solo la ganadora.
- **Sistema de advertencia**: si una clase maligna o premaligna aparece en el top-3 con probabilidad significativa (≥15%) aunque no gane la predicción principal, se dispara una alerta explícita recomendando consulta dermatológica — una red de seguridad frente a falsos negativos silenciosos.
- **Historial local** (guardado en el navegador, no en el servidor): permite registrar zona del cuerpo y notas por diagnóstico, filtrar, y exportar a CSV o PDF.
- **Comparar**: permite subir dos imágenes y ver lado a lado si el diagnóstico y nivel de riesgo cambian entre ambas.
- **Guía clínica**: referencia rápida de las 7 clases y preguntas frecuentes sobre el uso de la herramienta.

## Métricas de evaluación esperadas

- Sensibilidad, especificidad y exactitud por clase (7 clases).
- Matriz de confusión 7x7 (predicha vs. real).
- Speedup medido con 1, 2 y 4 procesos: `T_secuencial / T_paralelo`.

**Resultado real medido** (dataset completo, 2,003 imágenes de test, 4 procesos):

| Procesos | Tiempo | Speedup |
|---|---|---|
| 1 | 7.36s | 1.00x |
| 2 | 3.87s | 1.90x |
| 4 | 2.01s | **3.67x** |

Consistente con el 2.5x–3.5x esperado por el paper de referencia — el paralelismo (el objetivo académico central) queda validado con datos reales, no solo teóricamente.

**Sobre el número de imágenes en la demo en vivo:** con pocas imágenes (~300) el resultado puede salir "al revés" (más procesos, más tiempo) por ruido del sistema — el trabajo real por proceso es tan poco que cualquier variación del SO (caché frío, otras apps consumiendo CPU) pesa más que la mejora real. Con ≥1,000 imágenes el patrón es limpio y estable (probado repetidamente: 2.94s → 1.54s → 0.82s, 3.57x). Por eso el default de `04_demo_paralelo.py` y del endpoint `/iniciar/paralelo` es 1,000 imágenes, no 300.

## Limitaciones conocidas

El modelo RF (con `class_weight='balanced'` y el vector combinado HOG + color) tiene **exactitud global de 70.24%** sobre las 2,003 imágenes de test, pero la sensibilidad por clase sigue siendo desigual por el fuerte desbalance del dataset (`nv` es 67% de las 10,015 imágenes; `df` y `vasc` son <1.5% cada una):

| Clase | Sensibilidad |
|---|---|
| nv | 0.88 |
| bkl | 0.43 |
| mel | 0.42 |
| bcc | 0.37 |
| akiec | 0.11 |
| df / vasc | ~0.00 |

En la práctica esto significa que **siguen existiendo falsos negativos en melanoma**: al probar el diagnóstico con dos imágenes de melanoma confirmado por biopsia, el modelo acertó una (`ISIC_0029316.jpg`, 83.8% confianza) y clasificó la otra (`ISIC_0032269.jpg`) como benigna con 25.9% de confianza. El sistema de advertencia sí atrapa este segundo caso: el top-3 incluye dos clases malignas con probabilidad significativa (`Carcinoma basocelular` 18.6%, `Melanoma` 18.4%), disparando una alerta que recomienda consulta dermatológica pese al resultado benigno de la predicción principal. Esto no elimina el error de clasificación subyacente, pero lo convierte en una alerta explícita en vez de un falso negativo silencioso. Por eso el disclaimer de la sección de diagnóstico es explícito y no decorativo: esta herramienta es de apoyo al tamizaje, no un reemplazo del criterio médico.

## Notas técnicas

- `n_jobs=1` en todos los modelos de scikit-learn: obligatorio para que scikit-learn no compita internamente con `multiprocessing` y todo el paralelismo quede controlado por el proyecto.
- `class_weight='balanced'` en RF y SVM (KNN no lo soporta): sin esto, el modelo aprende a predecir casi siempre `nv` (la clase mayoritaria) y nunca detecta las clases raras.
- El vector de características combina HOG en escala de grises (1,764 valores) con 41 características cromáticas — histogramas HSV y LAB más estadísticas RGB (media, desviación, asimetría) — dado que el color desigual es el criterio "C" de la regla clínica ABCDE para melanoma. Vector final: 1,805 características por imagen.
- Los procesos se lanzan con `multiprocessing.Process` (no `Pool`) porque el diseño divide las imágenes en N lotes fijos, uno por proceso/núcleo — más fiel al esquema del paper de referencia.
- CLI y web comparten exactamente el mismo código (`src/gil_demo.py`, `src/parallel_infer.py`, `src/diagnose.py`); la única diferencia es cómo se consume el progreso (barras `rich` vs. eventos SSE).
- threading sobre `extract_hog` real llegó a mostrar 3.73x de "mejora" (falso positivo, por la liberación del GIL en OpenCV/scikit-image) — de ahí la decisión de usar Python puro en `src/gil_demo.py` (ver arriba, "Por qué multiprocessing").

## Referencias

- Tschandl P, Rosendahl C, Kittler H. "The HAM10000 dataset." *Scientific Data*, 2018.
- Huarote-Zegarra RE. "Modelo de aprendizaje de señales EEG." *DYNA Ingeniería e Industria*, 2024.
- Hasan MK et al. "DSNet: Automatic dermoscopic skin lesion segmentation." *Computers in Biology and Medicine*, 2020.
- Triguero I et al. "Data Classification With Multiprocessing." arXiv, 2024.
- Ziegler-Rodriguez G et al. "Melanoma in Peru: 1000 patients and 10 years of experience." *PLOS ONE*, 2025.
- Real Python. "What Is the Python Global Interpreter Lock (GIL)?" 2024.
