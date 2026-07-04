"""Entrenamiento (inherentemente secuencial). n_jobs=1 en todos los modelos
para que scikit-learn no paralelice por su cuenta — todo el paralelismo del
proyecto queda controlado por `multiprocessing` en la etapa de inferencia."""

import pickle
from pathlib import Path

from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC

MODEL_BUILDERS = {
    # class_weight='balanced': sin esto, RF/SVM predicen casi siempre "nv"
    # (67% del dataset). KNN no lo soporta (no tiene función de pérdida).
    "rf": lambda: RandomForestClassifier(
        n_estimators=300,
        max_depth=20,
        criterion="gini",
        n_jobs=1,
        random_state=42,
        class_weight="balanced",
    ),
    "svm": lambda: SVC(
        kernel="rbf", C=1.0, gamma="scale", class_weight="balanced", probability=True
    ),
    "knn": lambda: KNeighborsClassifier(
        n_neighbors=5, weights="uniform", metric="minkowski", n_jobs=1
    ),
}


def build_model(model_name):
    if model_name not in MODEL_BUILDERS:
        raise ValueError(
            f"Modelo '{model_name}' no soportado. Usa uno de: {list(MODEL_BUILDERS)}"
        )
    return MODEL_BUILDERS[model_name]()


def train_model(features, labels, model_name):
    model = build_model(model_name)
    model.fit(features, labels)
    return model


def save_model(model, model_name, models_dir="models"):
    models_dir = Path(models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    path = models_dir / f"modelo_{model_name}.pkl"
    with open(path, "wb") as f:
        pickle.dump(model, f)
    return path


def load_model(model_name, models_dir="models"):
    path = Path(models_dir) / f"modelo_{model_name}.pkl"
    if not path.exists():
        raise FileNotFoundError(
            f"No existe {path}. Corre antes scripts/02_entrenar.py --modelo {model_name}"
        )
    with open(path, "rb") as f:
        return pickle.load(f)
