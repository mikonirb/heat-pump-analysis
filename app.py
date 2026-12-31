import streamlit as st
import pandas as pd
import numpy as np
import requests
from datetime import date, timedelta

# Pokušaj uvoza matplotlib-a
try:
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False

# 1. KONFIGURACIJA
st.set_page_config(page_title="Toplotna pumpa – PRO ANALIZA", layout="wide")

if not HAS_MATPLOTLIB:
    st.title("⏳ Instalacija komponenti...")
    st.info("Sistem instalira grafičke module. Osvežite stranicu za 1 minut.")
    st.stop()

st.title("🔥 Toplotna pumpa – Kompletna Analiza Daikin EBLQ16")

# --- 1. LINKOVI KA GOOGLE SHEETS ---
# Tekuća sezona
LINK_TEKUCA_SEZONA = "https://docs.google.com/spreadsheets/d/1ERpcqgVZK0301yqUmcGB5hnMAtz0cV3yeXV99g_T-YU/edit?gid=239587151#gid=239587151"

# Prošla sezona (AKO SU U ISTOM FAJLU, ZAMJENI SAMO GID NAKON gid=)
# Ako je druga tabela, provjeri da li je ID tačan i postaviti "Anyone with the link can view"
LINK_PROSLA_SEZONA = "https://docs.google.com/spreadsheets/d/1biFB6MgHp6e2gq5l-Kr0Ey1ynrOjnas0/edit?gid=239587151#gid=239587151"

# Mesečna potrošnja i računi (oba brojila: 1M i 2S)
LINK_MESECNA_POTROSNJA = "https://docs.google.com/spreadsheets/d/1ERpcqgVZK0301yqUmcGB5hnMAtz0cV3yeXV99g_T-YU/edit?gid=1000170172#gid=1000170172"


def build_csv_export_url(url):
    """Generiše čist CSV export link."""
    try:
        if "/export?" in url:
            return url
        sheet_id = url.split("/d/")[1].split("/")[0]
        gid = "0"
        if "gid=" in url:
            gid = url.split("gid=")[1].split("#")[0].split("&")[0]
        return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
    except Exception:
        return url


gsheet_url_tekuca = build_csv_export_url(LINK_TEKUCA_SEZONA)
gsheet_url_prosla = build_csv_export_url(LINK_PROSLA_SEZONA)
gsheet_url_racuni = build_csv_export_url(LINK_MESECNA_POTROSNJA)


@st.cache_data(ttl=60)
def load_data(url):
    try:
        df = pd.read_csv(url)
        return df
    except Exception:
        return None


@st.cache_data(ttl=300)
def load_and_clean_racuni(url):
    """Učitava i čisti tab 'mesecna potrosnja' (računi i kWh za brojila 1M i 2S)."""
    try:
        df_rac = pd.read_csv(url)
        if df_rac is None or df_rac.empty:
            return None

        # Prve dve kolone u sheet-u nemaju zaglavlje (Godina i Mesec)
        df_rac = df_rac.rename(columns={
            df_rac.columns[0]: "Godina",
            df_rac.columns[1]: "Mesec"
        })
        df_rac.columns = [str(c).strip() for c in df_rac.columns]

        # Popunjavanje praznih ćelija za godinu nadole
        df_rac["Godina"] = df_rac["Godina"].ffill()

        # Zadržavanje samo validnih redova sa nazivom meseca
        df_rac = df_rac[df_rac["Mesec"].notna()].copy()
        df_rac["Godina"] = (
            df_rac["Godina"]
            .astype(str)
            .str.replace(r"\.0$", "", regex=True)
            .str.strip()
        )
        df_rac["Mesec"] = df_rac["Mesec"].astype(str).str.strip()
        df_rac = df_rac[
            ~df_rac["Mesec"].str.lower().str.contains("ukupno|suma|total", na=False)
        ]

        def parse_rsd(val):
            if pd.isna(val):
                return 0.0
            s = (
                str(val)
                .replace("RSD", "")
                .replace("rsd", "")
                .replace(",", "")
                .replace("\xa0", "")
                .replace(" ", "")
                .strip()
            )
            if s in ("", "-"):
                return 0.0
            try:
                return float(s)
            except ValueError:
                return 0.0

        for col in ["racun 1M", "racun 2S", "ukupno racun", "cena grejanja"]:
            if col in df_rac.columns:
                df_rac[col] = df_rac[col].apply(parse_rsd)

        for col in ["kWh 1M", "kWh 2S", "kWh SUM", "pelet kg", "en.grejanja", "SCOP"]:
            if col in df_rac.columns:
                df_rac[col] = pd.to_numeric(
                    df_rac[col].astype(str).str.replace(",",
