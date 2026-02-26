import argparse
import csv
import os
import random
import re
from dataclasses import dataclass
from typing import List, Tuple

RNG = random.Random()


# parole chiave per generazione testo e regole di priorità

AMMINISTRAZIONE_KEYWORDS = [
    "fattura", "pagamento", "scadenza", "saldo", "nota di credito",
    "iva", "iban", "bonifico", "estratto conto", "rimborso"
]

TECNICO_KEYWORDS = [
    "errore", "bloccante", "down", "server", "rete", "crash",
    "timeout", "bug", "aggiornamento", "login", "password", "backup"
]

# Commerciale / business (expanded with finance & project)
COMMERCIALE_KEYWORDS = [
    "offerta", "preventivo", "ordine", "consegna", "sconto",
    "contratto", "proposta", "lead", "disponibilità", "pricing",
    "progetto", "budget", "finanziamento", "fondi", "sponsor", "banca", "banche"
]

TEMI_MISTI = AMMINISTRAZIONE_KEYWORDS + TECNICO_KEYWORDS + COMMERCIALE_KEYWORDS


# Regole di priorità (espresse come parole chiave che tendono ad alta/media/bassa)

PRIORITY_RULES = {
    # Segnali forti -> tendono ad alta
    "high": [
        # tecnico
        "bloccante", "critico", "urgente", "down", "server down", "server giù",
        "errore 500", "crash", "perdita dati", "impossibile accedere", "login failed",
        "fermo", "fermo produzione", "servizio indisponibile",
        # amministrazione
        "pagamento scaduto", "sollecito", "blocco fatturazione", "scadenza oggi",
        # commerciale/business
        "penale", "rischio penale", "blocco progetto", "budget urgente",
        "scadenza contratto", "ordine urgente", "sla", "entro oggi", "asap"
    ],

    # Segnali medi -> tendono a media
    "medium": [
        # tecnico
        "intermittente", "rallentamento", "lento", "degrado", "timeout",
        "bug", "errore", "instabile", "workaround", "parziale",
        # amministrazione
        "verifica", "allineamento", "anomalia", "non coerente", "scadenza",
        # commerciale/business
        "negoziazione", "revisione", "approvazione", "budget", "progetto"
    ],

    # Segnali soft -> tendono a bassa
    "low": [
        "richiesta informazioni", "informazioni generali", "chiarimento", "domanda",
        "quando possibile", "non urgente", "aggiornamento status", "preventivo indicativo",
        "curiosità", "verifica semplice"
    ],
}



# Risorse per generazione variabili realistiche (nomi, servizi, errori, offerte, ecc.)

CLIENTI = ["Alfa", "Beta", "Gamma", "Delta", "Omega", "Linea Srl", "Nova Spa"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
        "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
SERVIZI = ["fatturazione", "CRM", "portale clienti", "API", "reportistica", "magazzino", "ordini"]
VERSIONI = ["v1.2.3", "v2.0.0", "v2.1.1", "v3.0.0-rc1"]
MESSAGGI_ERR = ["errore 500", "credenziali non valide", "sessione scaduta", "impossibile accedere"]
GRAVITA = ["intermittente", "costante", "critico"]
OFFERTE = ["Q4-STD", "Q4-PLUS", "NEW-YEAR", "BLACK"]
NUMERIC = list(range(101, 999))

# finance / project extras
BANCHE = ["Intesa", "Unicredit", "BPM", "BPER", "BancoPosta", "Credito Cooperativo"]
PROGETTI = ["Progetto Atlas", "Progetto Aurora", "Progetto Nimbus", "Rollout CRM", "Migrazione ERP"]
STAKEHOLDER = ["CFO", "PMO", "Project Manager", "Ufficio Acquisti", "Direzione"]

CONNECTORS = [
    "Inoltre", "Tuttavia", "Nel frattempo", "In aggiunta", "Da notare che",
    "Contestualmente", "Per completezza", "Se possibile"
]

FILLERS = [
    "Grazie in anticipo per il riscontro",
    "Restiamo in attesa di aggiornamenti",
    "Potete confermare la presa in carico?",
    "Allego screenshot per riferimento",
    "La richiesta è stata inoltrata anche via telefono"
]

SYN_SUBS = [
    ("errore", "problema"),
    ("cliente", "utente"),
    ("bloccante", "critico"),
    ("preventivo", "quotazione"),
    ("offerta", "proposta"),
    ("ordine", "PO"),
    ("consegna", "spedizione"),
    ("pagamento", "saldo"),
    ("fattura", "documento fiscale"),
    ("fondi", "budget"),
]


# Risorse realistiche per rumore boilerplate, firme, quote, url, allegati, mix EN/IT

SIGNATURES = [
    "Cordiali saluti",
    "Grazie e buona giornata",
    "Inviato da Outlook",
    "Sent from my iPhone",
    "Resto a disposizione",
]

QUOTES = [
    "----- Messaggio originale -----",
    "Il giorno precedente è stato scritto:",
    "----- Forwarded message -----",
]

TICKET_PREFIXES = ["INC", "CASE", "TCK", "REQ"]

URLS = [
    "http://intranet.local",
    "https://crm.azienda.it",
    "https://support.portal.local",
    "https://jira.local/browse/PROJ-123",
]

ATTACHMENTS = [
    "Allegato: screenshot.png",
    "Allegato: log.txt",
    "Allegato: report.pdf",
    "Allegato: dump_errori.zip",
]

ENGLISH_MIX = [
    "login failed",
    "server down",
    "system crash",
    "please check",
    "urgent request",
    "timeout on endpoint",
]

ABBREVIATIONS = [
    "pls",
    "x favore",
    "urg",
    "asap",
    "thx",
]




# Gruppi di frasi per ogni categoria, con variabili per rendere i testi più dinamici e realistici

ADMIN_CLAUSES = [
    "La {doc} #{num} per {mese} riporta un importo non coerente con l'IVA indicata.",
    "Il pagamento risulta non riconciliato su estratto conto nonostante il bonifico eseguito.",
    "Richiesta emissione nota di credito per storno parziale di {ammontare}.",
    "È necessario aggiornare l'IBAN in anagrafica per il cliente {cliente}.",
    "La scadenza della fattura è il {data}; potete confermare la proroga?"
]

TECH_CLAUSES = [
    "Dopo l'update {versione}, l'app va in crash durante il login con messaggio '{msg}'.",
    "Il servizio {servizio} risulta down da {minuti} minuti, impatto elevato sugli utenti.",
    "Timeout frequenti verso l'endpoint API /v1/resources; possibile degrado rete.",
    "L'utente {cliente} non riesce ad accedere: la password sembra reset ma non funziona.",
    "Backup fallito la scorsa notte; i log mostrano 'connection refused'."
]

SALES_CLAUSES = [
    "Il cliente {cliente} richiede un preventivo dettagliato per {servizio} con eventuale sconto.",
    "Si domanda disponibilità a magazzino e tempi di consegna per l'ordine {num}.",
    "Serve revisione dell'offerta {offerta} e firma del contratto entro {data}.",
    "Richiesto aggiornamento pricing per quantitativo superiore a {qty} pezzi.",
    "Il lead ha chiesto chiarimenti su termini di pagamento e penali.",
    # finance/project
    "La banca {banca} non conferma i fondi per {progetto}; serve valutare sostegno da altre banche.",
    "Per {progetto} mancano fondi: il {stakeholder} richiede un piano di finanziamento entro {data}.",
    "Richiesta sponsorship/finanziamento per {progetto}: necessario inviare proposta entro {data}.",
    "Rischio penale sul contratto se non chiudiamo entro {data}; priorità alta per approvazione budget."
]

ADMIN_EXTRAS = [
    "Il saldo precedente non risulta allineato, si allega estratto conto in PDF.",
    "Verificare eventuale errore di calcolo dovuto ad arrotondamento.",
    "In caso di urgenza possiamo anticipare un pagamento parziale."
]

TECH_EXTRAS = [
    "Riprodurre il problema: 1) login 2) aprire dashboard 3) clic su reportistica.",
    "Abbiamo già svuotato cache e riavviato il servizio senza esito.",
    "Disponibili log in allegato per ulteriori analisi."
]

SALES_EXTRAS = [
    "Il cliente valuta anche soluzioni alternative; serve una proposta competitiva.",
    "Eventuale sconto applicabile in caso di pagamento anticipato.",
    "Richiesta demo rapida per team acquisti.",
    "Il {stakeholder} ha chiesto aggiornamento sul budget e sulle fonti di finanziamento."
]

DISTRACTORS = [
    "Nota: il reparto tecnico ha segnalato un lieve rallentamento del server.",
    "PS: l'ufficio amministrazione chiede conferma scadenze.",
    "Nota commerciale: possibile ordine aggiuntivo il prossimo mese."
]
LOW_PRIORITY_TAIL = [
    "Non è urgente, quando possibile.",
    "Richiesta solo informativa, nessuna priorità.",
    "Serve un chiarimento, può essere gestito con calma.",
    "Aggiornamento status, non critico.",
    "È una richiesta di informazioni generali."
]

MEDIUM_PRIORITY_TAIL = [
    "Impatto medio, non bloccante ma da verificare.",
    "Problema intermittente, serve analisi appena possibile.",
    "C'è un degrado del servizio ma con workaround disponibile.",
    "Da gestire entro la settimana, non urgente oggi.",
    "Serve supporto, ma non è un blocco totale."
]


# Data structure

@dataclass
class Ticket:
    idx: int
    title: str
    body: str
    category: str
    priority: str


# Utility functions

def choose(seq):
    return RNG.choice(seq)

def rand_date():
    day = RNG.randint(1, 28)
    return f"{day} {choose(MESI)}"

def rand_money():
    euros = RNG.randint(100, 5000)
    return f"€{euros:,}".replace(",", ".")

def fill_vars() -> dict:
    return dict(
        doc="fattura",
        num=choose(NUMERIC),
        mese=choose(MESI),
        cliente=choose(CLIENTI),
        servizio=choose(SERVIZI),
        versione=choose(VERSIONI),
        msg=choose(MESSAGGI_ERR),
        gravita=choose(GRAVITA),
        offerta=choose(OFFERTE),
        minuti=RNG.randint(5, 180),
        data=rand_date(),
        ammontare=rand_money(),
        qty=RNG.randint(5, 500),
        tema=choose(TEMI_MISTI),
        banca=choose(BANCHE),
        progetto=choose(PROGETTI),
        stakeholder=choose(STAKEHOLDER),
    )

def maybe_typo(text: str, typo_rate: float) -> str:
    # Introduzione di errori di battitura casuali a livello di token, con probabilità specificata
    if typo_rate <= 0:
        return text
    tokens = text.split()
    for i in range(len(tokens)):
        if RNG.random() < typo_rate:
            t = tokens[i]
            if len(t) > 4 and RNG.random() < 0.5:
                j = RNG.randint(1, len(t) - 2)
                t = t[:j] + t[j+1] + t[j] + t[j+2:]
            elif len(t) > 4:
                j = RNG.randint(1, len(t) - 2)
                t = t[:j] + t[j+1:]
            tokens[i] = t
    return " ".join(tokens)

def synonymize(text: str, noise_rate: float) -> str:
    
    if noise_rate <= 0:
        return text
    out = text
    for a, b in SYN_SUBS:
        if RNG.random() < noise_rate:
            out = re.sub(rf"\b{re.escape(a)}\b", b, out)
    return out

def whitespace_noise(text: str, rate: float) -> str:
    
    if rate <= 0:
        return text
    if RNG.random() < rate:
        text = re.sub(r"\s+", "  ", text)  # double spaces
    if RNG.random() < rate * 0.5:
        text = text.replace(". ", ".\n")
    return text

def inject_real_noise(text: str, boilerplate_rate: float, english_rate: float) -> str:
    
    if boilerplate_rate <= 0 and english_rate <= 0:
        return text

    parts = [text]

    # quoted reply
    if RNG.random() < boilerplate_rate:
        parts.append(choose(QUOTES))

    # ticket id reference
    if RNG.random() < boilerplate_rate:
        parts.append(f"Riferimento: {choose(TICKET_PREFIXES)}-{RNG.randint(1000, 9999)}")

    # attachments
    if RNG.random() < boilerplate_rate:
        parts.append(choose(ATTACHMENTS))

    # url
    if RNG.random() < boilerplate_rate:
        parts.append(choose(URLS))

    # english / abbreviations
    if RNG.random() < english_rate:
        parts.append(choose(ENGLISH_MIX))
    if RNG.random() < english_rate:
        parts.append(choose(ABBREVIATIONS))

    # signature
    if RNG.random() < boilerplate_rate:
        parts.append(choose(SIGNATURES))

    

    return "\n".join(parts)

def assemble_body(category: str, min_sent: int, max_sent: int, distractor_rate: float) -> str:
    #Costruisci un body con un mix di frasi core ed extra, più eventuali distrattori cross-category
    vars_ = fill_vars()

    if category == "Amministrazione":
        core_pool, extras_pool = ADMIN_CLAUSES, ADMIN_EXTRAS
    elif category == "Tecnico":
        core_pool, extras_pool = TECH_CLAUSES, TECH_EXTRAS
    else:
        core_pool, extras_pool = SALES_CLAUSES, SALES_EXTRAS

    n_core = max(1, RNG.randint(1, 2))
    target_sent = RNG.randint(min_sent, max_sent)
    n_extra = max(0, target_sent - n_core)
    n_extra = min(n_extra, len(extras_pool))

    parts = []
    for _ in range(n_core):
        parts.append(choose(core_pool).format(**vars_))
    for _ in range(n_extra):
        parts.append(choose(extras_pool).format(**vars_))

    if RNG.random() < distractor_rate:
        parts.append(choose(DISTRACTORS))

    stitched = []
    for i, s in enumerate(parts):
        if i == 0:
            stitched.append(s)
        else:
            stitched.append(f"{choose(CONNECTORS)}: {s}")
    return " ".join(stitched)

def make_title(category: str) -> str:
    """Generate a slightly richer title per category."""
    v = fill_vars()
    if category == "Amministrazione":
        tpls = [
            "Verifica {doc} #{num} e {tema}",
            "Chiarimenti su {doc} di {mese} – cliente {cliente}",
            "Pagamento e scadenza {doc} #{num}"
        ]
    elif category == "Tecnico":
        tpls = [
            "Errore login utente {cliente} – {msg}",
            "Servizio {servizio} bloccante da {minuti} minuti",
            "Crash dopo aggiornamento {versione}"
        ]
    else:
        tpls = [
            "Richiesta preventivo per {servizio} – offerta {offerta}",
            "Ordine {num}: disponibilità e consegna",
            "Revisione proposta commerciale {offerta}",
            "Finanziamento {progetto}: fondi e tempi",
            "Urgenza budget per {progetto}"
        ]
    return choose(tpls).format(**v)

def assign_priority(title: str, body: str) -> str:
    text = f"{title} {body}".lower()
    text = re.sub(r"\s+", " ", text)

    def count_hits(words):
        return sum(1 for w in words if w in text)

    high_hits = count_hits(PRIORITY_RULES["high"])
    med_hits  = count_hits(PRIORITY_RULES["medium"])
    low_hits  = count_hits(PRIORITY_RULES["low"])

    score = high_hits * 3 + med_hits * 1 - low_hits * 2

    if high_hits >= 1 and score >= 3:
        return "alta"
    if low_hits >= 1 and high_hits == 0 and score <= 0:
        return "bassa"
    return "media"




def generate_text_pair(
    category: str,
    min_sent: int,
    max_sent: int,
    typo_rate: float,
    noise_rate: float,
    distractor_rate: float,
    anchor_rate: float,
    boilerplate_rate: float,
    english_rate: float,
    whitespace_noise_rate: float
) -> Tuple[str, str]:
    # Genera un titolo e un body per un ticket, con opzioni di rumore"
    title = make_title(category)
    body = assemble_body(category, min_sent, max_sent, distractor_rate)

    
    if RNG.random() < anchor_rate:
        lex = {
            "Amministrazione": AMMINISTRAZIONE_KEYWORDS,
            "Tecnico": TECNICO_KEYWORDS,
            "Commerciale": COMMERCIALE_KEYWORDS
        }[category]
        anchor = " ".join(RNG.sample(lex, k=min(2, len(lex))))
        body = f"{body}. {anchor}"

   
    body = synonymize(body, noise_rate)
    title = synonymize(title, noise_rate)

    body = maybe_typo(body, typo_rate)
    title = maybe_typo(title, min(typo_rate * 0.5, 0.2))

    
    if RNG.random() < 0.25:
        body = f"{body}. {choose(FILLERS)}"

    
    body = inject_real_noise(body, boilerplate_rate=boilerplate_rate, english_rate=english_rate)
    body = whitespace_noise(body, whitespace_noise_rate)
    
    r = RNG.random()
    if r < 0.20:
        body += "\n" + choose(LOW_PRIORITY_TAIL)
    elif r < 0.45:
        body += "\n" + choose(MEDIUM_PRIORITY_TAIL)

    priority = assign_priority(title, body)


    return title, body

def maybe_flip_label(label: str, choices: List[str], label_noise_rate: float) -> str:
    
    if label_noise_rate <= 0:
        return label
    if RNG.random() >= label_noise_rate:
        return label
    other = [c for c in choices if c != label]
    if not other:
        return label
    return choose(other)

def generate_dataset(
    n_samples: int,
    seed: int,
    min_sent: int,
    max_sent: int,
    typo_rate: float,
    noise_rate: float,
    distractor_rate: float,
    anchor_rate: float,
    boilerplate_rate: float,
    english_rate: float,
    whitespace_noise_rate: float,
    label_noise_rate: float
) -> List[Ticket]:
    "Generazione dataset bilanciato con le varie opzioni di rumore."
    RNG.seed(seed)
    categories = ["Amministrazione", "Tecnico", "Commerciale"]
    base_per_cat = n_samples // len(categories)
    remainder = n_samples % len(categories)

    counts = {c: base_per_cat for c in categories}
    for c in RNG.sample(categories, remainder):
        counts[c] += 1

    tickets: List[Ticket] = []
    idx = 1
    for cat in categories:
        for _ in range(counts[cat]):
            title, body = generate_text_pair(
                cat, min_sent, max_sent,
                typo_rate, noise_rate,
                distractor_rate, anchor_rate,
                boilerplate_rate, english_rate,
                whitespace_noise_rate
            )
            priority = assign_priority(title, body)

            # Rumore opzionale sulle label
            cat_noisy = maybe_flip_label(cat, categories, label_noise_rate)
            pri_noisy = maybe_flip_label(priority, ["alta", "media", "bassa"], label_noise_rate)

            tickets.append(Ticket(
                idx=idx,
                title=title,
                body=body,
                category=cat_noisy,
                priority=pri_noisy
            ))
            idx += 1

    RNG.shuffle(tickets)
    return tickets

def write_csv(
    rows: List[Ticket],
    out_path: str,
    missing_category_rate: float = 0.0,
    missing_priority_rate: float = 0.0,
    missing_both_rate: float = 0.0
):
    # Scrivi il dataset in CSV, con opzioni per rimuovere le label secondo le quote specificate.
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "title", "body", "category", "priority"])

        for t in rows:
            cat = t.category
            pri = t.priority

            r = RNG.random()
            if r < missing_both_rate:
                cat = ""
                pri = ""
            else:
                if RNG.random() < missing_category_rate:
                    cat = ""
                if RNG.random() < missing_priority_rate:
                    pri = ""

            writer.writerow([t.idx, t.title, t.body, cat, pri])


# CLI

def main():
    parser = argparse.ArgumentParser(description="Generate a synthetic ticket dataset (richer & noisier).")

    # Missing labels (mixed CSV)
    parser.add_argument("--missing_category_rate", type=float, default=0.0, help="Quota di ticket senza categoria (0.0–1.0).")
    parser.add_argument("--missing_priority_rate", type=float, default=0.0, help="Quota di ticket senza priorità (0.0–1.0).")
    parser.add_argument("--missing_both_rate", type=float, default=0.0, help="Quota di ticket senza categoria e priorità (0.0–1.0). Ha precedenza.")

    # Size / path
    parser.add_argument("--n_samples", type=int, default=600, help="Numero di ticket da generare (>=200 consigliato).")
    parser.add_argument("--out", type=str, default="data/tickets.csv", help="Output CSV path.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")

    # Base text richness
    parser.add_argument("--min_sentences", type=int, default=2, help="Min frasi nel body.")
    parser.add_argument("--max_sentences", type=int, default=6, help="Max frasi nel body.")
    parser.add_argument("--typo_rate", type=float, default=0.03, help="Probabilità per token di introdurre un typo.")
    parser.add_argument("--noise_rate", type=float, default=0.25, help="Probabilità di sostituzioni sinonimiche leggere.")
    parser.add_argument("--distractor_rate", type=float, default=0.30, help="Chance di aggiungere una nota cross-category.")
    parser.add_argument("--anchor_rate", type=float, default=0.60, help="Chance di aggiungere keyword anchor (riduce leakage se < 1).")

    # Realistic noise controls
    parser.add_argument("--boilerplate_rate", type=float, default=0.45, help="Probabilità di aggiungere boilerplate (firme/quote/id/url/allegati).")
    parser.add_argument("--english_rate", type=float, default=0.30, help="Probabilità di aggiungere mix IT/EN + abbreviazioni.")
    parser.add_argument("--whitespace_noise_rate", type=float, default=0.20, help="Probabilità di inserire rumore di spazi/righe.")
    parser.add_argument("--label_noise_rate", type=float, default=0.02, help="Probabilità di sporcare le label (categoria/priorità sbagliate).")

    args = parser.parse_args()

    if args.n_samples < 50:
        raise SystemExit("Richiedi almeno 50 ticket; 200–2000 consigliati.")
    if args.max_sentences < args.min_sentences:
        raise SystemExit("--max_sentences deve essere >= --min_sentences")

    # Validate rates
    for name, val in [
        ("missing_category_rate", args.missing_category_rate),
        ("missing_priority_rate", args.missing_priority_rate),
        ("missing_both_rate", args.missing_both_rate),
        ("boilerplate_rate", args.boilerplate_rate),
        ("english_rate", args.english_rate),
        ("whitespace_noise_rate", args.whitespace_noise_rate),
        ("label_noise_rate", args.label_noise_rate),
        ("typo_rate", args.typo_rate),
        ("noise_rate", args.noise_rate),
        ("distractor_rate", args.distractor_rate),
        ("anchor_rate", args.anchor_rate),
    ]:
        if not (0.0 <= val <= 1.0):
            raise SystemExit(f"--{name} deve essere tra 0.0 e 1.0")

    rows = generate_dataset(
        n_samples=args.n_samples,
        seed=args.seed,
        min_sent=args.min_sentences,
        max_sent=args.max_sentences,
        typo_rate=args.typo_rate,
        noise_rate=args.noise_rate,
        distractor_rate=args.distractor_rate,
        anchor_rate=args.anchor_rate,
        boilerplate_rate=args.boilerplate_rate,
        english_rate=args.english_rate,
        whitespace_noise_rate=args.whitespace_noise_rate,
        label_noise_rate=args.label_noise_rate
    )

    write_csv(
        rows,
        args.out,
        missing_category_rate=args.missing_category_rate,
        missing_priority_rate=args.missing_priority_rate,
        missing_both_rate=args.missing_both_rate
    )

    print(
        f"Wrote {len(rows)} rows to {args.out}\n"
        f"- missing_category_rate={args.missing_category_rate}\n"
        f"- missing_priority_rate={args.missing_priority_rate}\n"
        f"- missing_both_rate={args.missing_both_rate}\n"
        f"- boilerplate_rate={args.boilerplate_rate}\n"
        f"- english_rate={args.english_rate}\n"
        f"- whitespace_noise_rate={args.whitespace_noise_rate}\n"
        f"- label_noise_rate={args.label_noise_rate}"
    )

if __name__ == "__main__":
    main()
