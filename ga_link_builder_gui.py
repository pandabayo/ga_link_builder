#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GA Link Builder – GUI (Tkinter)

Versione "click & go" con interfaccia grafica per costruire il link diretto
al provvedimento (Sentenza/Ordinanza) sul portale della Giustizia Amministrativa.

Requisiti: Python 3.10+, requests, tkinter (incluso in CPython standard su Windows/macOS/Linux).
"""

from __future__ import annotations
import re
import urllib.parse
import webbrowser
from dataclasses import dataclass
from typing import Optional, Dict, List

import requests
import tkinter as tk
from tkinter import ttk, messagebox

OPEN_GA = "https://openga.giustizia-amministrativa.it/api/3/action/datastore_search"
MDP_BASE = "https://mdp.giustizia-amministrativa.it/visualizza/"
REQ_TIMEOUT = 30

# ======================
#  Mapping SCHEMA MDP
# ======================
SCHEMI_TAR: Dict[str, str] = {
    # Organi di vertice
    "Consiglio di Stato": "cds",
    "CGA Sicilia": "cgagiur",
    # TAR (sedi) – principali e più usate
    "TAR Lazio - Roma": "tar_rm",
    "TAR Lazio - Latina": "tar_lt",
    "TAR Lombardia - Milano": "tar_mi",
    "TAR Lombardia - Brescia": "tar_bs",
    "TAR Piemonte": "tar_to",
    "TAR Veneto": "tar_ve",
    "TAR Toscana": "tar_fi",
    "TAR Liguria": "tar_ge",
    "TAR Emilia-Romagna - Bologna": "tar_bo",
    "TAR Emilia-Romagna - Parma": "tar_pr",
    "TAR Marche": "tar_an",
    "TAR Umbria": "tar_pg",
    "TAR Abruzzo - L'Aquila": "tar_aq",
    "TAR Abruzzo - Pescara": "tar_pe",
    "TAR Campania - Napoli": "tar_na",
    "TAR Campania - Salerno": "tar_sa",
    "TAR Puglia - Bari": "tar_ba",
    "TAR Puglia - Lecce": "tar_le",
    "TAR Calabria - Catanzaro": "tar_cz",
    "TAR Calabria - Reggio Calabria": "tar_rc",
    "TAR Sicilia - Palermo": "tar_pa",
    "TAR Sicilia - Catania": "tar_ct",
    "TAR Friuli Venezia Giulia": "tar_ts",
    "TAR Sardegna - Cagliari": "tar_ca",
    "TAR Sardegna - Sassari": "tar_ss",
    "TAR Basilicata": "tar_pz",
    "TAR Molise": "tar_cb",
    "TAR Valle d'Aosta": "tar_ao",
    "TRGA Trento": "tar_tn",
    "TRGA Bolzano": "tar_bz",
}

# =========================================
#  Resource IDs OpenGA (SENTENZE / ORDINANZE)
#  Popolati per sedi/anni più usati (pronti all'uso)
#  Aggiungi liberamente altre sedi/anni se necessario.
# =========================================
RES_SENTENZE_2025: Dict[str, str] = {
    "cds": "628529ea-768c-4d73-a68f-8d3e88483bb7",
    "tar_rm": "DUMMY-2025-TAR_RM-SENTENZE-REPLACE",
    "tar_an": "4367a319-4da8-4a34-82f7-b83fd2ffdc68",
    "tar_mi": "22ec51bc-9948-40e1-967c-4b76ddde398d",
    "tar_na": "19599698-bf63-43ce-86f0-3157d4342378",
    "tar_to": "ce605a63-6668-4cf5-b4f2-bd444a0db9d6",
    "tar_fi": "7f6277be-2643-4b96-b531-384afe9c4b66",
}

RES_SENTENZE_2024: Dict[str, str] = {
    "tar_rm": "33d84d3e-bb2c-41ec-8511-9fa4489ed297",
}

RES_ORDINANZE_2025: Dict[str, str] = {
    "cds": "039cb594-08cd-41be-ab2c-8e60eca10742",
    "tar_rm": "ed41a97b-64c9-4ec5-b8df-d6a57d6dc65b",
    "tar_an": "1a473e40-bb5a-4e76-b67c-1d9df604c97b",
}

RES_ORDINANZE_2024: Dict[str, str] = {
    # aggiungi su necessità
}

# Collegamento veloce "tipo/anno" -> dizionario specifico.
STATIC_RESOURCES: Dict[tuple, Dict[str, str]] = {
    ("Sentenza", 2025): RES_SENTENZE_2025,
    ("Sentenza", 2024): RES_SENTENZE_2024,
    ("Ordinanza", 2025): RES_ORDINANZE_2025,
    ("Ordinanza", 2024): RES_ORDINANZE_2024,
}

# === Risoluzione dinamica resource_id (2010–2025) ===
PACKAGE_SEARCH = "https://openga.giustizia-amministrativa.it/api/3/action/package_search"

# Cache locale { (tipo, anno, schema) : resource_id }
RES_CACHE: Dict[tuple, str] = {
    ("Sentenza", 2025, "cds"): "628529ea-768c-4d73-a68f-8d3e88483bb7",
    ("Ordinanza", 2025, "cds"): "039cb594-08cd-41be-ab2c-8e60eca10742",
}

# Mappa inversa schema -> label (per query leggibili)
SCHEMA_TO_LABEL: Dict[str, str] = {v: k for k, v in SCHEMI_TAR.items()}
SCHEMA_TO_LABEL.setdefault("cds", "Consiglio di Stato")
SCHEMA_TO_LABEL.setdefault("cgagiur", "CGA Sicilia")

TITOLI_CANDIDATI = [
    "{label} - {tipo_plurale} - {anno}",
    "{label} – {tipo_plurale} – {anno}",
    "{label} {tipo_plurale} {anno}",
]

TIPO_PLURALE = {"Sentenza": "Sentenze", "Ordinanza": "Ordinanze"}


def _ckan_package_search(q: str) -> List[dict]:
    params = {"q": q, "rows": 20}
    r = requests.get(PACKAGE_SEARCH, params=params, timeout=REQ_TIMEOUT)
    r.raise_for_status()
    return r.json().get("result", {}).get("results", [])


def _estrai_resource_id_da_package(pkg: dict) -> List[str]:
    out: List[str] = []
    for res in pkg.get("resources", []):
        rid = res.get("id")
        fmt = (res.get("format") or "").lower()
        if rid and fmt in ("csv", "json", "xls", "xlsx", "ods"):
            out.append(rid)
        elif rid:
            out.append(rid)
    return out


def find_resource_id(schema: str, anno: int, tipo: str) -> Optional[str]:
    key = (tipo, anno, schema)
    if key in RES_CACHE:
        return RES_CACHE[key]

    label = SCHEMA_TO_LABEL.get(schema, schema)
    tipo_pl = TIPO_PLURALE.get(tipo, tipo + "i")

    for tpl in TITOLI_CANDIDATI:
        titolo = tpl.format(label=label, tipo_plurale=tipo_pl, anno=anno)
        try:
            pkgs = _ckan_package_search(titolo)
        except Exception:
            pkgs = []
        for pkg in pkgs:
            name = (pkg.get("title") or pkg.get("name") or "").lower()
            if str(anno) in name and tipo_pl.lower() in name and label.split(" ")[0].lower() in name:
                rids = _estrai_resource_id_da_package(pkg)
                for rid in rids:
                    try:
                        test = requests.get(OPEN_GA, params={"resource_id": rid, "limit": 1}, timeout=REQ_TIMEOUT)
                        fields = {f.get("id") for f in test.json().get("result", {}).get("fields", [])}
                        if {"NUMERO_PROVVEDIMENTO", "ANNO_PUBBLICAZIONE"}.issubset(fields):
                            RES_CACHE[key] = rid
                            return rid
                    except Exception:
                        continue
                if rids:
                    RES_CACHE[key] = rids[0]
                    return rids[0]
    return None


SUFFISSI_PER_TIPO: Dict[str, List[str]] = {
    "Sentenza": ["11", "20"],
    "Ordinanza": ["05", "15", "18", "27", "01"],
}


def _is_placeholder_resource_id(rid: str) -> bool:
    return "DUMMY" in rid.upper() or "REPLACE" in rid.upper()


def _prime_cache_with_static_resources() -> None:
    for (tipo, anno), mapping in STATIC_RESOURCES.items():
        for schema, rid in mapping.items():
            if rid and not _is_placeholder_resource_id(rid):
                RES_CACHE.setdefault((tipo, anno, schema), rid)


_prime_cache_with_static_resources()


def suffisso_da_tipologia(rec: dict, tipo_richiesto: str) -> List[str]:
    """Restituisce una lista ordinata di suffissi plausibili a partire dal campo TIPO_PROVVEDIMENTO del dataset."""
    tp = (rec.get("TIPO_PROVVEDIMENTO") or "").lower()
    preferiti: List[str] = []
    if "ordinanza" in tp:
        preferiti.extend(["05", "15", "18", "27"])  # ordinanze/cautelari
    if "breve" in tp or "semplificat" in tp:
        preferiti.append("20")  # sentenza breve/semplificata
    if "sentenza" in tp and "20" not in preferiti:
        preferiti.append("11")  # sentenza ordinaria
    # completa con profilo richiesto dall'utente
    for s in SUFFISSI_PER_TIPO.get(tipo_richiesto, []):
        if s not in preferiti:
            preferiti.append(s)
    # fallback generico
    for s in ["11", "20", "05", "15", "18", "27", "01"]:
        if s not in preferiti:
            preferiti.append(s)
    return preferiti

@dataclass
class Riferimento:
    schema: str
    numero: int
    anno: int
    tipo: str  # "Sentenza" | "Ordinanza"
    sezione: Optional[str] = None


def normalizza_schema_da_combobox(label: str) -> Optional[str]:
    return SCHEMI_TAR.get(label)


def parse_riferimento(s: str, default_tipo: str = "Sentenza") -> Riferimento:
    s_norm = s.lower()

    # schema non deducibile dal testo: viene dalla combobox esterna
    # numero/anno
    m_num_anno = re.search(r"(\d{1,6})\s*/\s*(20\d{2})", s_norm)
    if m_num_anno:
        numero = int(m_num_anno.group(1))
        anno = int(m_num_anno.group(2))
    else:
        m_num = re.search(r"n\.?\s*(\d{1,6})", s_norm)
        m_anno = re.search(r"(20\d{2})", s_norm)
        if not (m_num and m_anno):
            raise ValueError("Inserisci un riferimento contenente numero e anno (es. 100/2025 o n.100 del 14-02-2025).")
        numero = int(m_num.group(1))
        anno = int(m_anno.group(1))

    # tipo
    if "ordinanz" in s_norm:
        tipo = "Ordinanza"
    elif "sentenz" in s_norm:
        tipo = "Sentenza"
    else:
        tipo = default_tipo

    # sezione
    sez = None
    m_sez = re.search(r"sezion[ea]\s+([ivx]+|\d+)", s_norm)
    if m_sez:
        sez = m_sez.group(1).upper()

    # schema temporaneamente vuoto: lo imposta la GUI
    return Riferimento(schema="", numero=numero, anno=anno, tipo=tipo, sezione=sez)


def resource_id_for(schema: str, anno: int, tipo: str) -> Optional[str]:
    # Supporta anni 2010–2025 come richiesto
    try:
        y = int(anno)
    except Exception:
        return None
    if not (2010 <= y <= 2025):
        return None
    static_map = STATIC_RESOURCES.get((tipo, y))
    if static_map:
        rid = static_map.get(schema)
        if rid and not _is_placeholder_resource_id(rid):
            RES_CACHE.setdefault((tipo, y, schema), rid)
            return rid
    return find_resource_id(schema, y, tipo)


def query_ckan(resource_id: str, numero: int, anno: int, tipo: Optional[str]) -> List[dict]:
    # Filtra SOLO per numero e anno per evitare mismatch su TIPO_PROVVEDIMENTO (es. "Sentenza breve")
    filtri = {"NUMERO_PROVVEDIMENTO": numero, "ANNO_PUBBLICAZIONE": anno}
    q = " AND ".join(f'"{k}"={repr(v)}' for k, v in filtri.items())
    r = requests.get(OPEN_GA, params={"resource_id": resource_id, "q": q, "limit": 100}, timeout=REQ_TIMEOUT)
    r.raise_for_status()
    records = r.json().get("result", {}).get("records", [])
    if records:
        return records
    # fallback: solo numero, poi filtro anno
    r = requests.get(OPEN_GA, params={"resource_id": resource_id, "q": f'"NUMERO_PROVVEDIMENTO"={numero}', "limit": 200}, timeout=REQ_TIMEOUT)
    r.raise_for_status()
    recs = r.json().get("result", {}).get("records", [])
    return [rec for rec in recs if int(rec.get("ANNO_PUBBLICAZIONE", 0)) == anno]


def build_nomefile(anno: int, numero_provv: int, suffisso: str) -> str:
    return f"{anno}{numero_provv:05d}_{suffisso}.html"


def prova_url(schema: str, nrg: str, nome_file: str) -> Optional[str]:
    params = {
        "nodeRef": "",
        "schema": schema,
        "nrg": nrg,
        "nomeFile": nome_file,
        "subDir": "Provvedimenti",
    }
    url = f"{MDP_BASE}?{urllib.parse.urlencode(params)}"
    try:
        head = requests.head(url, timeout=REQ_TIMEOUT, allow_redirects=True)
        if head.status_code == 200:
            return url
        get = requests.get(url, timeout=REQ_TIMEOUT)
        if get.status_code == 200 and ("<Provvedimento" in get.text or "</html>" in get.text):
            return url
    except requests.RequestException:
        pass
    return None


def trova_url(schema: str, numero: int, anno: int, tipo: str, sezione: Optional[str]) -> str:
    rid = resource_id_for(schema, anno, tipo)
    if not rid:
        raise RuntimeError(f"Resource OpenData assente per {schema} {tipo} {anno}. Aggiungilo nei dizionari.")

    records = query_ckan(rid, numero, anno, tipo)
    if not records:
        raise LookupError("Nessun provvedimento trovato nei dataset OpenGA.")

    rec = records[0]
    if sezione and len(records) > 1:
        for rr in records:
            secname = (rr.get("NOME_SEZIONE") or rr.get("CODICE_SEZIONE") or "").upper()
            if sezione in secname:
                rec = rr
                break

    nrg = str(rec.get("NRG") or rec.get("NUMERO_RICORSO") or "").strip()
    if not nrg:
        raise KeyError("Record privo di NRG/NUMERO_RICORSO: impossibile costruire il link.")

    num_provv = int(rec["NUMERO_PROVVEDIMENTO"])
    anno_pub = int(rec["ANNO_PUBBLICAZIONE"])

    # Ordina i suffissi partendo dalla tipologia reale del record
    for suff in suffisso_da_tipologia(rec, tipo):
        nome_file = build_nomefile(anno_pub, num_provv, suff)
        url = prova_url(schema, nrg, nome_file)
        if url:
            return url

    raise RuntimeError("Impossibile validare il nomeFile: nessun suffisso noto produce un URL valido.")


# ======================
#  GUI
# ======================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GA Link Builder – GUI")
        self.geometry("780x420")
        self.minsize(720, 380)

        # Stili
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        # Frame superiore: scelte
        top = ttk.Frame(self, padding=12)
        top.pack(fill=tk.X)

        ttk.Label(top, text="Sede / Organo:").grid(row=0, column=0, sticky=tk.W, padx=(0,8), pady=(0,8))
        self.sede = ttk.Combobox(top, values=list(SCHEMI_TAR.keys()), state="readonly")
        self.sede.grid(row=0, column=1, sticky=tk.W+tk.E, pady=(0,8))
        self.sede.current(0)

        ttk.Label(top, text="Tipo:").grid(row=0, column=2, sticky=tk.W, padx=(12,8), pady=(0,8))
        self.tipo = ttk.Combobox(top, values=["Sentenza", "Ordinanza"], state="readonly", width=16)
        self.tipo.grid(row=0, column=3, sticky=tk.W, pady=(0,8))
        self.tipo.current(0)

        # Frame centrale: riferimento
        mid = ttk.Frame(self, padding=12)
        mid.pack(fill=tk.X)

        ttk.Label(mid, text="Riferimento (es.: 'Consiglio di Stato 100/2025' oppure 'TAR Marche - Sez. II - sentenza n.100 del 14-02-2025'):")\
            .grid(row=0, column=0, sticky=tk.W)
        self.rif = ttk.Entry(mid)
        self.rif.grid(row=1, column=0, sticky=tk.W+tk.E, pady=(6,0))
        mid.columnconfigure(0, weight=1)

        # Pulsanti azione
        btns = ttk.Frame(self, padding=12)
        btns.pack(fill=tk.X)

        self.btn_cerca = ttk.Button(btns, text="Crea link", command=self.on_cerca)
        self.btn_cerca.pack(side=tk.LEFT)

        self.btn_apri = ttk.Button(btns, text="Apri nel browser", command=self.on_apri, state=tk.DISABLED)
        self.btn_apri.pack(side=tk.LEFT, padx=(8,0))

        self.btn_copia = ttk.Button(btns, text="Copia negli appunti", command=self.on_copia, state=tk.DISABLED)
        self.btn_copia.pack(side=tk.LEFT, padx=(8,0))

        # Output
        out = ttk.LabelFrame(self, text="Risultato", padding=12)
        out.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0,12))

        self.url_var = tk.StringVar()
        self.lbl_url = ttk.Entry(out, textvariable=self.url_var)
        self.lbl_url.configure(state="readonly")
        self.lbl_url.pack(fill=tk.X)

        # Log / messaggi
        self.log = tk.Text(out, height=10, wrap=tk.WORD)
        self.log.pack(fill=tk.BOTH, expand=True, pady=(8,0))

        # Suggerimento
        tip = ttk.Label(self, text="Suggerimento: se non trovi il provvedimento, verifica di aver inserito il resource_id corretto per sede/anno nei dizionari.")
        tip.pack(side=tk.BOTTOM, pady=(0,8))

        self._last_url: Optional[str] = None

    def append_log(self, msg: str):
        self.log.insert(tk.END, msg + "\n")
        self.log.see(tk.END)

    def on_cerca(self):
        try:
            sede_label = self.sede.get()
            schema = normalizza_schema_da_combobox(sede_label)
            if not schema:
                raise ValueError("Seleziona una sede valida.")

            ref = parse_riferimento(self.rif.get(), default_tipo=self.tipo.get())
            ref.schema = schema

            self.append_log(f"Parsing: numero={ref.numero}, anno={ref.anno}, tipo={ref.tipo}, sezione={ref.sezione or '-'}")

            url = trova_url(ref.schema, ref.numero, ref.anno, ref.tipo, ref.sezione)
            self._last_url = url
            self.url_var.set(url)
            self.btn_apri.configure(state=tk.NORMAL)
            self.btn_copia.configure(state=tk.NORMAL)
            self.append_log("✅ Link trovato e validato!")
        except Exception as e:
            self._last_url = None
            self.url_var.set("")
            self.btn_apri.configure(state=tk.DISABLED)
            self.btn_copia.configure(state=tk.DISABLED)
            self.append_log(f"❌ Errore: {e}")
            messagebox.showerror("Errore", str(e))

    def on_apri(self):
        if self._last_url:
            webbrowser.open(self._last_url)

    def on_copia(self):
        if self._last_url:
            self.clipboard_clear()
            self.clipboard_append(self._last_url)
            self.append_log("📋 URL copiato negli appunti.")


if __name__ == "__main__":
    app = App()
    app.mainloop()
