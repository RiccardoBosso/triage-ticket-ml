# Triage automatico dei ticket (Categoria + Priorità)

Il sistema predice:
* **Categoria** (es. Amministrazione / Tecnico / Commerciale)
* **Priorità** (Alta / Media / Bassa)
* **Confidenza** delle predizioni (probabilità massima)
* **Keyword principali** (estratte via TF-IDF “word”, più interpretabile)

Include:
* **Generatore** di dataset sintetico (CSV) per simulare ticket realistici e rumorosi **ticket_dataset_generator.py**
* **Training** di due modelli (categoria e priorità) con metriche e grafici  **train_models.py**
* **UI** per analisi singola e **batch** (CSV) con tabella filtrabile/ordinabile ed export risultati **app.py**

## Requisiti

Installa le dipendenze tramite `requirements.txt`:

**bash**
pip install -r requirements.txt

## Istruzioni per l'utilizzo
### **IMPORTANTE**: se il dataset è già stato generato e il modello è già stato addestrato passa al punto 3 ###
### 1) Genera un dataset CSV (opzionale ma consigliato)
Crea un dataset sintetico in `data/tickets.csv`:
**bash**
python ticket_dataset_generator.py --n_samples 600 --out data/tickets.csv

Puoi anche simulare ticket con label mancanti (utili per testare la modalità batch dell’app):
**bash**
python ticket_dataset_generator.py \ --n_samples 800 \ --out data/tickets.csv \ --missing_category_rate 0.2 \ --missing_priority_rate 0.2


Il generatore produce ticket con contenuti realistici (anche rumore: typo, boilerplate email, mix IT/EN, allegati finti, ecc.) e assegna la priorità con regole basate su keyword.
Questo comando consente la generazione di un ticket pulito senza rumore ma è possibile cambiare i valori per andare ad introdurre quel tipo di rumore
**bash**
python ticket_dataset_generator.py --n_samples 600 --out data/tickets_clean.csv --seed 42 --typo_rate 0 --noise_rate 0 --boilerplate_rate 0 --english_rate 0 --whitespace_noise_rate 0 --distractor_rate 0 --label_noise_rate 0
### 2) Addestra i modelli

Allena i due classificatori (Categoria e Priorità) e salva gli artifact in `models/`:
**bash**
python train_models.py

Output principali:

* `models/vectorizer.pkl` (FeatureUnion TF-IDF word + char)
* `models/word_vectorizer.pkl` (solo TF-IDF word, usato per keyword interpretabili)
* `models/clf_categoria.pkl`
* `models/clf_priorita.pkl`
* `metrics/metrics_latest.json` + grafici distribuzioni e confusion matrix

Lo script allena separatamente categoria e priorità usando solo le righe con label presenti. 

### 3) Avvia l’app Streamlit

**bash**
python -m streamlit run app.py

Se i modelli non sono presenti in `models/`, l’app mostrerà un errore e si fermerà.

## Uso dell’app

### Ticket singolo

1. Inserisci **Titolo** e **Descrizione**
2. Premi **Analizza ticket**
3. Ottieni:

   * Categoria prevista + confidenza
   * Priorità suggerita + confidenza
   * Top keyword influenti

### Analisi batch (CSV)

Carica un CSV con colonne:

* obbligatorie: `title`, `body`
* opzionali: `id`, `category`, `priority`

Esempio intestazione:

```csv
id,title,body,category,priority
1,Errore login,Non riesco ad accedere...,Tecnico,alta
2,Richiesta preventivo,Vorrei un'offerta...,Commerciale,
3,Pagamento fattura,Verifica scadenza...,,
```

Comportamento:

* se `category` o `priority` **mancano o sono vuote**, l’app **predice** e marca il valore con `*` in tabella
* calcola `category_conf` e `priority_conf`
* calcola `top_keywords`
* calcola un flag `low_conf` (1 se una delle confidenze < 0.60) utile per individuare casi dubbi

La tabella è filtrabile/ordinabile e puoi esportare un CSV con le predizioni (rispettando filtri/ordinamento visibili). 

---

## Dettagli modello

* **Feature engineering**: TF-IDF parole (1–2 grammi) + TF-IDF caratteri (3–5 “char_wb”) in `FeatureUnion`
* **Modelli**: `LogisticRegression` con `class_weight="balanced"`
* **Stopwords**: include stopword italiane + boilerplate tipico ticket (saluti, “allego”, “inviato da outlook”, ecc.)
* **Metriche**: accuracy, F1 macro, classification report + confusion matrix e distribuzioni label

---

## Possibili errori

* **Errore caricamento modelli in app**: assicurati di aver eseguito `python train_models.py` e che in `models/` esistano i `.pkl` attesi (`vectorizer.pkl`, `word_vectorizer.pkl`, `clf_categoria.pkl`, `clf_priorita.pkl`). 
* **Training non salva un modello**: se nel dataset ci sono poche righe etichettate o poche classi, lo script può decidere di non addestrare/salvare quel modello. In tal caso controlla `metrics/metrics_latest.json` e aumenta dati/varietà. 
* **CSV batch**: se mancano `title` o `body` l’app blocca l’elaborazione. 

