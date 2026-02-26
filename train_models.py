import os
import json
import joblib
import numpy as np
import pandas as pd
from datetime import datetime

import matplotlib
matplotlib.use("Agg")  # Niente finestre popup, solo salvataggio su file
import matplotlib.pyplot as plt

from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    classification_report,
    ConfusionMatrixDisplay,
)


# PATHS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "data", "tickets_dataset.csv")

MODELS_DIR = os.path.join(BASE_DIR, "models")
METRICS_DIR = os.path.join(BASE_DIR, "metrics")

os.makedirs(MODELS_DIR, exist_ok=True)
os.makedirs(METRICS_DIR, exist_ok=True)


# CONFIG

RANDOM_STATE = 42
TEST_SIZE = 0.2

# Stopwords italiane + boilerplate ticket
ITALIAN_STOPWORDS = {
    "a","ad","al","allo","alla","alle","agli","all","ai","anche","ancora","avere","che","chi",
    "ci","coi","come","con","contro","cui","da","dal","dallo","dalla","dalle","dagli","dai","degli",
    "dei","del","dell","della","delle","dello","di","e","ed","è","era","erano","fare","fra","fu",
    "gli","ha","hai","hanno","ho","i","il","in","io","la","le","lei","li","lo","loro","lui","ma",
    "mi","mia","mie","miei","mio","ne","nei","nella","nelle","nello","no","noi","non","nostra",
    "nostre","nostri","nostro","o","per","perché","più","poi","quale","quanta","quanti","quanto",
    "quasi","quindi","se","sei","siete","sono","su","sua","sue","sui","sul","sulla","sulle","sullo",
    "tra","tu","tua","tuo","tue","tutti","un","una","uno","vi","voi",
    # formule tipiche ticket
    "buongiorno","salve","ciao","grazie","gentilmente","cortesemente","perfavore","per","favore",
    "cordiali","saluti","resto","attesa","riscontro","possibile","potete","confermare",
    "allego","allegato","allegati","screenshot","riferimento","presa","carico","team",
    "inviato","outlook","iphone"
}

# TF-IDF parole

WORD_TFIDF_PARAMS = dict(
    lowercase=True,
    ngram_range=(1, 2),
    max_features=12000,
    min_df=2,
    max_df=0.95,
    stop_words=list(ITALIAN_STOPWORDS),
    token_pattern=r"(?u)\b[a-zA-Zàèéìòù]{3,}\b",
    sublinear_tf=True
)

# TF-IDF caratteri

CHAR_TFIDF_PARAMS = dict(
    lowercase=True,
    analyzer="char_wb",       # char within word boundaries
    ngram_range=(3, 5),
    min_df=2,
    max_df=0.98,
    sublinear_tf=True
)

LOGREG_PARAMS = dict(
    max_iter=3000,
    class_weight="balanced",
    n_jobs=None  
)

MISSING_TOKENS = {"", "nan", "none", "null"}


# HELPERS

def normalize_label(series: pd.Series, to_lower: bool = False) -> pd.Series:
    """Normalizza etichette: strip, (opzionale) lower, e converte token 'vuoti' in NA."""
    s = series.astype("string").str.strip()
    if to_lower:
        s = s.str.lower()
    s = s.mask(s.str.lower().isin(MISSING_TOKENS))
    return s

def save_bar_distribution(series: pd.Series, title: str, out_path: str):
    vc = series.dropna().value_counts()
    plt.figure()
    if len(vc) == 0:
        plt.text(0.5, 0.5, "Nessun dato", ha="center", va="center")
        plt.axis("off")
    else:
        vc.plot(kind="bar")
        plt.xlabel("Classe")
        plt.ylabel("Conteggio")
    plt.title(title)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close()

def save_confusion(y_true, y_pred, title: str, out_path: str):
    plt.figure()
    ConfusionMatrixDisplay.from_predictions(y_true, y_pred, xticks_rotation=30)
    plt.title(title)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close()


# LOAD DATA

if not os.path.exists(DATA_PATH):
    raise FileNotFoundError(
        f"Dataset non trovato: {DATA_PATH}\n"
        "Generalo prima con: python ticket_dataset_generator.py"
    )

df = pd.read_csv(DATA_PATH)


# Testo 

df["title"] = df.get("title", "").fillna("").astype(str)
df["body"] = df.get("body", "").fillna("").astype(str)
df["text"] = (df["title"] + " " + df["body"]).str.replace(r"\s+", " ", regex=True).str.strip()

# label (anche se colonne assenti)
if "category" not in df.columns:
    df["category"] = pd.NA
if "priority" not in df.columns:
    df["priority"] = pd.NA

df["category_clean"] = normalize_label(df["category"], to_lower=False)
df["priority_clean"] = normalize_label(df["priority"], to_lower=True)


# VECTORIZE (Word + Char)

word_vectorizer = TfidfVectorizer(**WORD_TFIDF_PARAMS)


char_vectorizer = TfidfVectorizer(**CHAR_TFIDF_PARAMS)

vectorizer = FeatureUnion(
    transformer_list=[
        ("word", word_vectorizer),
        ("char", char_vectorizer),
    ],
    n_jobs=None
)

# Fit su tutti i testi
vectorizer.fit(df["text"])


# METRICS STORAGE (LATEST)

metrics = {
    "run_id": "latest",
    "run_at": datetime.now().isoformat(timespec="seconds"),
    "data_path": DATA_PATH,
    "n_rows_total": int(len(df)),
    "n_rows_category": int(df["category_clean"].notna().sum()),
    "n_rows_priority": int(df["priority_clean"].notna().sum()),
    "word_tfidf_params": WORD_TFIDF_PARAMS,
    "char_tfidf_params": CHAR_TFIDF_PARAMS,
    "logreg_params": LOGREG_PARAMS,
    "category": None,
    "priority": None,
}


# CATEGORY TRAIN

df_cat = df.dropna(subset=["category_clean"]).copy()

save_bar_distribution(
    df_cat["category_clean"],
    "Distribuzione label - Categoria (solo righe con label)",
    os.path.join(METRICS_DIR, "dist_categoria.png")
)

clf_category = None
if len(df_cat) >= 10 and df_cat["category_clean"].nunique() >= 2:
    X_cat = vectorizer.transform(df_cat["text"])
    y_cat = df_cat["category_clean"]

    X_tr, X_te, y_tr, y_te = train_test_split(
        X_cat, y_cat,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=y_cat
    )

    clf_category = LogisticRegression(**LOGREG_PARAMS)
    clf_category.fit(X_tr, y_tr)
    y_pred = clf_category.predict(X_te)

    acc = accuracy_score(y_te, y_pred)
    f1m = f1_score(y_te, y_pred, average="macro")

    print("=== Categoria ===")
    print("Righe usate:", len(df_cat))
    print("Accuracy:", acc)
    print("F1 macro:", f1m)
    print(classification_report(y_te, y_pred))

    save_confusion(
        y_te, y_pred,
        "Confusion Matrix - Categoria",
        os.path.join(METRICS_DIR, "confusion_categoria.png")
    )

    metrics["category"] = {
        "n_train_rows": int(X_tr.shape[0]),
        "n_test_rows": int(X_te.shape[0]),
        "accuracy": float(acc),
        "f1_macro": float(f1m),
        "report": classification_report(y_te, y_pred, output_dict=True),
    }
else:
    print("Categoria: non abbastanza righe/varietà per addestrare.")
    metrics["category"] = {"error": "Not enough labeled rows to train category model."}


# PRIORITY TRAIN

df_pri = df.dropna(subset=["priority_clean"]).copy()

save_bar_distribution(
    df_pri["priority_clean"],
    "Distribuzione label - Priorità (solo righe con label)",
    os.path.join(METRICS_DIR, "dist_priorita.png")
)

clf_priority = None
if len(df_pri) >= 10 and df_pri["priority_clean"].nunique() >= 2:
    X_pri = vectorizer.transform(df_pri["text"])
    y_pri = df_pri["priority_clean"]

    X_tr, X_te, y_tr, y_te = train_test_split(
        X_pri, y_pri,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=y_pri
    )

    clf_priority = LogisticRegression(**LOGREG_PARAMS)
    clf_priority.fit(X_tr, y_tr)
    y_pred = clf_priority.predict(X_te)

    acc = accuracy_score(y_te, y_pred)
    f1m = f1_score(y_te, y_pred, average="macro")

    print("\n=== Priorità ===")
    print("Righe usate:", len(df_pri))
    print("Accuracy:", acc)
    print("F1 macro:", f1m)
    print(classification_report(y_te, y_pred))

    save_confusion(
        y_te, y_pred,
        "Confusion Matrix - Priorità",
        os.path.join(METRICS_DIR, "confusion_priorita.png")
    )

    metrics["priority"] = {
        "n_train_rows": int(X_tr.shape[0]),
        "n_test_rows": int(X_te.shape[0]),
        "accuracy": float(acc),
        "f1_macro": float(f1m),
        "report": classification_report(y_te, y_pred, output_dict=True),
    }
else:
    print("Priorità: non abbastanza righe/varietà per addestrare.")
    metrics["priority"] = {"error": "Not enough labeled rows to train priority model."}

# SAVE ARTIFACTS
joblib.dump(vectorizer, os.path.join(MODELS_DIR, "vectorizer.pkl"))
joblib.dump(word_vectorizer, os.path.join(MODELS_DIR, "word_vectorizer.pkl"))

if clf_category is not None:
    joblib.dump(clf_category, os.path.join(MODELS_DIR, "clf_categoria.pkl"))
else:
    print("Modello categoria NON salvato (non addestrato).")

if clf_priority is not None:
    joblib.dump(clf_priority, os.path.join(MODELS_DIR, "clf_priorita.pkl"))
else:
    print("Modello priorità NON salvato (non addestrato).")

metrics_path = os.path.join(METRICS_DIR, "metrics_latest.json")
with open(metrics_path, "w", encoding="utf-8") as f:
    json.dump(metrics, f, ensure_ascii=False, indent=2)

print("\nSalvati:")
print("-", os.path.join(MODELS_DIR, "vectorizer.pkl"))
print("-", os.path.join(MODELS_DIR, "word_vectorizer.pkl"))
if clf_category is not None:
    print("-", os.path.join(MODELS_DIR, "clf_categoria.pkl"))
if clf_priority is not None:
    print("-", os.path.join(MODELS_DIR, "clf_priorita.pkl"))
print("-", metrics_path)
print("Grafici (sovrascritti) in:", METRICS_DIR)
