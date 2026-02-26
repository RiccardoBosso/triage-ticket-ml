import streamlit as st
import pandas as pd
import numpy as np
import joblib
from datetime import datetime

from st_aggrid import AgGrid, GridOptionsBuilder, DataReturnMode, GridUpdateMode
from st_aggrid.shared import JsCode


# PAGE CONFIG

st.set_page_config(page_title="Triage automatico ticket", layout="wide")


# PATHS

VECTORIZER_PATH = "models/vectorizer.pkl"                                                               
WORD_VECTORIZER_PATH = "models/word_vectorizer.pkl"                                                      
CLF_CAT_PATH = "models/clf_categoria.pkl"
CLF_PRI_PATH = "models/clf_priorita.pkl"


# UTILS

MISSING_TOKENS = ["", "nan", "none", "null"]


def normalize_label(series: pd.Series, to_lower: bool = False) -> pd.Series:
    """
    Normalizza label da CSV:
    - cast a string dtype
    - strip spazi
    - opzionale lowercase
    - converte "", "nan", "none", "null" in NA
    """
    s = series.astype("string").str.strip()
    if to_lower:
        s = s.str.lower()
    s = s.mask(s.str.lower().isin(MISSING_TOKENS))
    return s


@st.cache_resource
def load_artifacts():
    vectorizer = joblib.load(VECTORIZER_PATH)
    word_vectorizer = joblib.load(WORD_VECTORIZER_PATH)
    clf_category = joblib.load(CLF_CAT_PATH)
    clf_priority = joblib.load(CLF_PRI_PATH)
    return vectorizer, word_vectorizer, clf_category, clf_priority


def extract_top_keywords(text: str, word_vectorizer, top_n: int = 5) -> list[str]:
    """Estrae le keyword più influenti in base al TF-IDF *word* (interpretabile)."""
    X_word = word_vectorizer.transform([text])
    tfidf_vec = X_word.toarray()[0]
    feature_names = word_vectorizer.get_feature_names_out()
    nz = np.flatnonzero(tfidf_vec)

    if len(nz) == 0:
        return []

    top_idx = nz[np.argsort(tfidf_vec[nz])[-top_n:]][::-1]
    return [feature_names[i] for i in top_idx]


def predict_ticket(text: str, vectorizer, word_vectorizer, clf_category, clf_priority):
    """
    Predice categoria e priorità usando il vectorizer completo (word+char),
    ed estrae keyword usando il word_vectorizer.

    Ritorna:
      category_pred, priority_pred, category_conf, priority_conf, keywords
    """
    X_vec = vectorizer.transform([text])

    category_pred = clf_category.predict(X_vec)[0]
    priority_pred = clf_priority.predict(X_vec)[0]

    # Confidence (max probability)


    cat_conf = float(clf_category.predict_proba(X_vec)[0].max())
    pri_conf = float(clf_priority.predict_proba(X_vec)[0].max())

    keywords = extract_top_keywords(text, word_vectorizer, top_n=5)
    return category_pred, priority_pred, cat_conf, pri_conf, keywords



# LOAD MODELS

try:
    vectorizer, word_vectorizer, clf_category, clf_priority = load_artifacts()
except Exception as e:
    st.error("Impossibile caricare i modelli. Controlla che esistano i file in 'models/'.")
    st.exception(e)
    st.stop()


# UI HEADER

st.title("Triage automatico dei ticket")
st.write("Inserisci un ticket per ottenere categoria e priorità suggerite.")


# SINGLE TICKET

title = st.text_input("Titolo del ticket")
body = st.text_area("Descrizione del ticket", height=150)

if st.button("Analizza ticket"):
    if not title or not body:
        st.warning("Inserisci titolo e descrizione.")
    else:
        text = f"{title} {body}".strip()

        category, priority, cat_conf, pri_conf, keywords = predict_ticket(
            text, vectorizer, word_vectorizer, clf_category, clf_priority
        )

        st.success(f"Categoria prevista: **{category}**  _(conf: {cat_conf:.2f})_")
        st.warning(f"Priorità suggerita: **{priority}**  _(conf: {pri_conf:.2f})_")
        st.write("**Parole più influenti:**", keywords)


# BATCH PREDICTION

st.divider()
st.subheader("Analisi batch (CSV)")
st.caption('Categoria e Priorità contrassegnate con "*" sono state predette automaticamente dal modello in assenza delle etichette originali.')

uploaded_file = st.file_uploader(
    "Carica un CSV con colonne: title, body, [category], [priority]",
    type=["csv"]
)

if uploaded_file is not None:
    df = pd.read_csv(uploaded_file)

    if not {"title", "body"}.issubset(df.columns):
        st.error("Il CSV deve contenere le colonne 'title' e 'body'.")
        st.stop()

    # Costruzione testo
    df["text"] = (
        df["title"].fillna("").astype(str) + " " +
        df["body"].fillna("").astype(str)
    ).str.replace(r"\s+", " ", regex=True).str.strip()

    # Assicura colonne (anche se non presenti)
    if "category" not in df.columns:
        df["category"] = pd.NA
    if "priority" not in df.columns:
        df["priority"] = pd.NA

    # Normalizza label reali
    cat_raw = normalize_label(df["category"], to_lower=False)
    pri_raw = normalize_label(df["priority"], to_lower=True)

    
    # PREDICT (VETTORIZZATO)
    
    progress = st.progress(0)
    texts = df["text"].tolist()
    n = len(texts)

    #
    X = vectorizer.transform(texts)
    pred_cat = clf_category.predict(X)
    pred_pri = clf_priority.predict(X)

    # Confidence batch (max proba)
    cat_conf = clf_category.predict_proba(X).max(axis=1)
    pri_conf = clf_priority.predict_proba(X).max(axis=1)

    progress.progress(0.70)

    # 2) Keyword 
    kw_list = []
    for i, text in enumerate(texts):
        kw_list.append(", ".join(extract_top_keywords(text, word_vectorizer, top_n=5)))

        if n > 0:
            progress.progress(0.70 + 0.30 * ((i + 1) / n))

    df["predicted_category"] = pred_cat
    df["predicted_priority"] = pred_pri
    df["category_conf"] = np.round(cat_conf.astype(float), 2)
    df["priority_conf"] = np.round(pri_conf.astype(float), 2)
    df["top_keywords"] = kw_list

    # Flag predizione (0/1) 
    df["category_is_pred"] = cat_raw.isna().astype(int)
    df["priority_is_pred"] = pri_raw.isna().astype(int)

    # Colonne finali 
    df["category_final"] = cat_raw.fillna(df["predicted_category"])

    priority_map = {"alta": 3, "media": 2, "bassa": 1}
    df["priority_num"] = pri_raw.map(priority_map)
    df["predicted_priority_num"] = df["predicted_priority"].astype("string").str.lower().map(priority_map)
    df["priority_final_num"] = df["priority_num"].fillna(df["predicted_priority_num"])

    # Flag bassa confidenza (utile per filtrare casi dubbi)
    df["low_conf"] = ((df["category_conf"] < 0.60) | (df["priority_conf"] < 0.60)).astype(int)

    
    # AGGRID DISPLAY
    
    st.markdown(
        """
        <style>
        .ag-header-cell-label { justify-content: center !important; }
        .ag-cell {
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    df_for_grid = df.copy()

    gb = GridOptionsBuilder.from_dataframe(df_for_grid)
    gb.configure_default_column(editable=False, resizable=True, filter=True, sortable=True)

    # Nascondi colonne tecniche/duplicate (ma restano nel rowData)
    hide_cols = [
        "text",
        "predicted_category", "predicted_priority",
        "predicted_priority_num",
        "priority_num",
        "top_keywords",
        "category", "priority",
        "category_is_pred", "priority_is_pred",
    ]
    for c in hide_cols:
        if c in df_for_grid.columns:
            gb.configure_column(c, hide=True)

    # ID
    if "id" in df_for_grid.columns:
        gb.configure_column("id", header_name="ID", width=90, cellStyle={"textAlign": "center"})

    # Category con asterisco (formatter legge i flag 0/1)
    gb.configure_column(
        "category_final",
        header_name="Category",
        valueFormatter=JsCode(
            """
            function(params) {
                const v = (params.value || '');
                const isPred = params.data && (params.data.category_is_pred == 1);
                return isPred ? (v + ' *') : v;
            }
            """
        ),
        cellStyle={"textAlign": "center"},
    )

    # Priority: sorting per gravità (numero) + label + asterisco + colore
    gb.configure_column(
        "priority_final_num",
        header_name="Priority",
        type=["numericColumn"],
        valueFormatter=JsCode(
            """
            function(params) {
                let text = '';
                if(params.value == 3) text = 'Alta';
                else if(params.value == 2) text = 'Media';
                else if(params.value == 1) text = 'Bassa';
                else return '';

                const isPred = params.data && (params.data.priority_is_pred == 1);
                if(isPred) text += ' *';
                return text;
            }
            """
        ),
        cellStyle=JsCode(
            """
            function(params) {
                let style = { 'textAlign': 'center' };
                if(params.value == 3) { style.backgroundColor = 'red'; style.color = 'white'; }
                else if(params.value == 2) { style.backgroundColor = 'yellow'; style.color = 'black'; }
                else if(params.value == 1) { style.backgroundColor = 'green'; style.color = 'white'; }
                return style;
            }
            """
        ),
    )

    # Confidenze visibili
    gb.configure_column("category_conf", header_name="Cat conf", width=110, type=["numericColumn"])
    gb.configure_column("priority_conf", header_name="Pri conf", width=110, type=["numericColumn"])
    gb.configure_column("low_conf", hide=True)

    grid_options = gb.build()

    grid_response = AgGrid(
        df_for_grid,
        gridOptions=grid_options,
        height=600,
        enable_enterprise_modules=False,
        update_mode=GridUpdateMode.NO_UPDATE,
        data_return_mode=DataReturnMode.FILTERED_AND_SORTED,
        allow_unsafe_jscode=True,
    )

    
    # EXPORT CSV (leggibile + rispetta sorting/filtri della tabella)

    # Prende i dati restituiti da AgGrid (già filtrati/ordinati come in UI)
    df_view = pd.DataFrame(grid_response["data"]) if grid_response and "data" in grid_response else df.copy()

    # Costruisce una versione più leggibile per l'export
    priority_label_map = {3: "Alta", 2: "Media", 1: "Bassa"}
    df_export = df_view.copy()
    df_export["priority_final"] = (
        pd.to_numeric(df_export.get("priority_final_num"), errors="coerce")
        .astype("Int64")
        .map(priority_label_map)
    )

    # Colonne finali
    export_cols = [
        "id",
        "title",
        "body",
        "category_final",
        "priority_final",
        "category_conf",
        "priority_conf",
        "top_keywords",
    ]

    # Alcune colonne possono non esserci (es. id) a seconda del CSV
    export_cols = [c for c in export_cols if c in df_export.columns]
    df_export = df_export[export_cols].rename(
        columns={
            "id": "ID",
            "title": "Titolo",
            "body": "Descrizione",
            "category_final": "Categoria",
            "priority_final": "Priorità",
            "category_conf": "Confidenza categoria",
            "priority_conf": "Confidenza priorità",
            "top_keywords": "Keyword principali",
        }
    )

    # Ordinamento:
    
    csv_data = df_export.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Scarica CSV con predizioni",
        data=csv_data,
        file_name=f"predizioni_ticket_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        mime="text/csv",
    )
