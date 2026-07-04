"""Evaluación final: corre inferencia paralela sobre todo el set de test,
genera la matriz de confusión 7x7 y las métricas por clase (sensibilidad,
especificidad, exactitud), replicando el protocolo de evaluación de
Huarote-Zegarra (paper de referencia)."""

import argparse
import sys
from pathlib import Path

import pandas as pd
from rich.console import Console
from rich.table import Table

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.dataset import CLASSES
from src.metrics import compute_metrics, save_confusion_matrix_plot
from src.parallel_infer import run_parallel_inference

console = Console()


def main():
    parser = argparse.ArgumentParser(
        description="Evalúa el modelo entrenado sobre el set de test completo."
    )
    parser.add_argument("--modelo", choices=["rf", "svm", "knn"], default="rf")
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--models-dir", default="models")
    parser.add_argument("--outputs-dir", default="outputs")
    parser.add_argument("--procesos", type=int, default=4)
    args = parser.parse_args()

    test_df = pd.read_csv(Path(args.processed_dir) / "test_set.csv")
    image_paths = test_df["image_path"].tolist()
    y_true = test_df["label"].tolist()

    console.print(f"Evaluando {len(image_paths)} imágenes con {args.procesos} procesos...")
    elapsed, predicciones = run_parallel_inference(
        image_paths, args.modelo, args.procesos, args.models_dir
    )
    console.print(f"Inferencia completada en {elapsed:.2f}s\n")

    pred_por_ruta = dict(predicciones)
    y_pred = [pred_por_ruta[p] for p in image_paths]

    per_class, cm, exactitud_global = compute_metrics(y_true, y_pred)

    tabla = Table(title=f"Métricas por clase — modelo {args.modelo}")
    tabla.add_column("Clase")
    tabla.add_column("Sensibilidad", justify="right")
    tabla.add_column("Especificidad", justify="right")
    tabla.add_column("Exactitud", justify="right")
    for clase, valores in per_class.items():
        tabla.add_row(
            clase,
            f"{valores['sensibilidad']:.4f}",
            f"{valores['especificidad']:.4f}",
            f"{valores['exactitud']:.4f}",
        )
    console.print(tabla)
    console.print(f"\n[bold]Exactitud global: {exactitud_global:.4f}[/bold]")

    outputs_dir = Path(args.outputs_dir)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    save_confusion_matrix_plot(cm, CLASSES, outputs_dir / "matriz_confusion.png")
    console.print(f"\nMatriz de confusión guardada en {outputs_dir / 'matriz_confusion.png'}")


if __name__ == "__main__":
    main()
