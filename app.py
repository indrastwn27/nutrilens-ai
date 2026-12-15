import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import sqlite3
import hashlib
import os
import time
from datetime import datetime, timedelta
from PIL import Image

# ==========================================
# 1. KONFIGURASI HALAMAN
# ==========================================
st.set_page_config(
    page_title="NutriLens AI | Smart Nutrition & IoT Vision",
    page_icon="🥗",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# ==========================================
# 2. DATABASE SQLITE PERMANEN (nutrilens.db)
# ==========================================
DB_FILE = "nutrilens.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            target_kalori INTEGER DEFAULT 2100,
            target_protein INTEGER DEFAULT 90,
            kondisi TEXT DEFAULT 'Normal',
            berat_badan REAL DEFAULT 65.0
        )
    """)
    for col_sql in [
        "ALTER TABLE users ADD COLUMN kondisi TEXT DEFAULT 'Normal'",
        "ALTER TABLE users ADD COLUMN berat_badan REAL DEFAULT 65.0"
    ]:
        try:
            c.execute(col_sql)
        except sqlite3.OperationalError:
            pass

    c.execute("""
        CREATE TABLE IF NOT EXISTS food_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            tanggal TEXT NOT NULL,
            waktu TEXT NOT NULL,
            makanan TEXT NOT NULL,
            porsi REAL DEFAULT 1.0,
            kalori INTEGER NOT NULL,
            protein REAL NOT NULL,
            karbo REAL NOT NULL,
            lemak REAL NOT NULL,
            conf TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS hydration_logs (
            username TEXT NOT NULL,
            tanggal TEXT NOT NULL,
            gelas INTEGER DEFAULT 0,
            PRIMARY KEY (username, tanggal)
        )
    """)
    c.execute("INSERT OR IGNORE INTO users (username, password, target_kalori, target_protein, kondisi, berat_badan) VALUES ('admin', '123', 2100, 95, 'Normal', 65.0)")
    c.execute("INSERT OR IGNORE INTO users (username, password, target_kalori, target_protein, kondisi, berat_badan) VALUES ('indrastwn27', '@Indrastwn27', 2200, 100, 'Normal', 68.0)")
    conn.commit()
    conn.close()

init_db()

def get_user_profile(username):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT target_kalori, target_protein, kondisi, berat_badan FROM users WHERE username=?", (username,))
    row = c.fetchone()
    conn.close()
    if row:
        return {
            "target_kalori": row[0],
            "target_protein": row[1],
            "kondisi": row[2] or "Normal",
            "berat_badan": row[3] or 65.0
        }
    return {"target_kalori": 2100, "target_protein": 90, "kondisi": "Normal", "berat_badan": 65.0}

def update_user_profile_db(username, target_kal, target_prot, kondisi, bb):
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        "UPDATE users SET target_kalori=?, target_protein=?, kondisi=?, berat_badan=? WHERE username=?",
        (int(target_kal), int(target_prot), kondisi, float(bb), username)
    )
    conn.commit()
    conn.close()

def add_food_log(username, makanan, porsi, kalori, protein, karbo, lemak, conf):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    tgl = datetime.now().strftime("%Y-%m-%d")
    wkt = datetime.now().strftime("%H:%M")
    c.execute("""
        INSERT INTO food_logs (username, tanggal, waktu, makanan, porsi, kalori, protein, karbo, lemak, conf)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (username, tgl, wkt, makanan, porsi, int(kalori), round(protein, 1), round(karbo, 1), round(lemak, 1), conf))
    conn.commit()
    conn.close()

def get_today_logs(username):
    conn = sqlite3.connect(DB_FILE)
    tgl = datetime.now().strftime("%Y-%m-%d")
    df = pd.read_sql_query(
        "SELECT * FROM food_logs WHERE username=? AND tanggal=? ORDER BY id DESC",
        conn, params=(username, tgl)
    )
    conn.close()
    return df

def get_7days_trend(username):
    conn = sqlite3.connect(DB_FILE)
    dates = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    df = pd.read_sql_query(
        "SELECT tanggal, SUM(kalori) as total_kalori, SUM(protein) as total_protein FROM food_logs WHERE username=? GROUP BY tanggal",
        conn, params=(username,)
    )
    conn.close()
    trend_df = pd.DataFrame({"tanggal": dates})
    trend_df = trend_df.merge(df, on="tanggal", how="left").fillna(0)
    trend_df["Hari"] = pd.to_datetime(trend_df["tanggal"]).dt.strftime("%d %b")
    return trend_df

def get_all_user_logs(username):
    conn = sqlite3.connect(DB_FILE)
    df = pd.read_sql_query("SELECT tanggal, waktu, makanan, porsi, kalori, protein, karbo, lemak, conf FROM food_logs WHERE username=? ORDER BY id DESC", conn, params=(username,))
    conn.close()
    return df

def delete_today_logs(username):
    conn = sqlite3.connect(DB_FILE)
    tgl = datetime.now().strftime("%Y-%m-%d")
    conn.execute("DELETE FROM food_logs WHERE username=? AND tanggal=?", (username, tgl))
    conn.commit()
    conn.close()

def get_hydration(username):
    conn = sqlite3.connect(DB_FILE)
    tgl = datetime.now().strftime("%Y-%m-%d")
    c = conn.cursor()
    c.execute("SELECT gelas FROM hydration_logs WHERE username=? AND tanggal=?", (username, tgl))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def update_hydration(username, delta):
    conn = sqlite3.connect(DB_FILE)
    tgl = datetime.now().strftime("%Y-%m-%d")
    curr = get_hydration(username)
    new_val = max(0, min(15, curr + delta))
    conn.execute("INSERT OR REPLACE INTO hydration_logs (username, tanggal, gelas) VALUES (?, ?, ?)", (username, tgl, new_val))
    conn.commit()
    conn.close()

# ==========================================
# 3. LOAD MODEL YOLOv8 (CACHE)
# ==========================================
@st.cache_resource
def load_yolo_model(model_path="best.pt"):
    try:
        from ultralytics import YOLO
        if os.path.exists(model_path):
            return YOLO(model_path), True
        return None, False
    except Exception:
        return None, False

MODEL_PATH = "best.pt"
yolo_model, model_loaded = load_yolo_model(MODEL_PATH)

# ==========================================
# 4. DATABASE NUTRISI (15 KELAS BEST.PT + PELENGKAP PIRING - TKPI KEMENKES RI)
# ==========================================
NUTRITION_DB = {
    "ayam_bakar": {"label": "Ayam Bakar", "kalori": 265, "protein": 27.0, "karbo": 6.0, "lemak": 14.0, "pantangan": "Hipertensi"},
    "ayam_betutu": {"label": "Ayam Betutu", "kalori": 290, "protein": 25.0, "karbo": 5.5, "lemak": 18.0, "pantangan": "Kolesterol, Hipertensi"},
    "ayam_goreng": {"label": "Ayam Goreng", "kalori": 285, "protein": 24.0, "karbo": 4.0, "lemak": 19.0, "pantangan": "Kolesterol, Hipertensi"},
    "ayam_pop": {"label": "Ayam Pop", "kalori": 210, "protein": 26.0, "karbo": 2.0, "lemak": 10.5, "pantangan": "Aman"},
    "bakso": {"label": "Bakso", "kalori": 325, "protein": 18.0, "karbo": 32.0, "lemak": 13.0, "pantangan": "Hipertensi, Kolesterol"},
    "coto_makassar": {"label": "Coto Makassar", "kalori": 380, "protein": 24.0, "karbo": 18.0, "lemak": 23.0, "pantangan": "Kolesterol, Hipertensi, Alergi Kacang"},
    "gado_gado": {"label": "Gado Gado", "kalori": 315, "protein": 14.0, "karbo": 28.0, "lemak": 16.0, "pantangan": "Alergi Kacang, Diabetes"},
    "gudeg": {"label": "Gudeg", "kalori": 340, "protein": 8.0, "karbo": 48.0, "lemak": 13.0, "pantangan": "Diabetes, Kolesterol"},
    "nasi_goreng": {"label": "Nasi Goreng", "kalori": 450, "protein": 12.0, "karbo": 58.0, "lemak": 18.0, "pantangan": "Diabetes, Kolesterol, Hipertensi"},
    "pempek": {"label": "Pempek", "kalori": 295, "protein": 11.0, "karbo": 42.0, "lemak": 9.0, "pantangan": "Diabetes"},
    "rawon": {"label": "Rawon", "kalori": 330, "protein": 22.0, "karbo": 14.0, "lemak": 20.0, "pantangan": "Kolesterol, Hipertensi"},
    "rendang": {"label": "Rendang", "kalori": 468, "protein": 22.0, "karbo": 9.0, "lemak": 38.0, "pantangan": "Kolesterol, Hipertensi"},
    "sate_madura": {"label": "Sate Madura", "kalori": 345, "protein": 26.0, "karbo": 22.0, "lemak": 17.0, "pantangan": "Alergi Kacang, Diabetes"},
    "sate_padang": {"label": "Sate Padang", "kalori": 360, "protein": 23.0, "karbo": 26.0, "lemak": 18.0, "pantangan": "Kolesterol, Hipertensi"},
    "soto": {"label": "Soto", "kalori": 275, "protein": 19.0, "karbo": 24.0, "lemak": 11.0, "pantangan": "Hipertensi"},

    # Pelengkap Piring (Karbohidrat, Lauk Tambahan & Sayur)
    "nasi_putih": {"label": "Nasi Putih (1 porsi / 150g)", "kalori": 204, "protein": 4.2, "karbo": 44.5, "lemak": 0.4, "pantangan": "Diabetes"},
    "telur_dadar": {"label": "Telur Dadar (1 butir)", "kalori": 154, "protein": 10.6, "karbo": 1.2, "lemak": 11.8, "pantangan": "Kolesterol"},
    "telur_rebus": {"label": "Telur Rebus (1 butir)", "kalori": 78, "protein": 6.3, "karbo": 0.6, "lemak": 5.3, "pantangan": "Aman"},
    "tempe_goreng": {"label": "Tempe Goreng (2 potong)", "kalori": 118, "protein": 10.2, "karbo": 7.8, "lemak": 5.6, "pantangan": "Aman"},
    "tahu_goreng": {"label": "Tahu Goreng (2 potong)", "kalori": 80, "protein": 5.4, "karbo": 2.1, "lemak": 5.8, "pantangan": "Aman"},
    "tumis_kangkung": {"label": "Tumis Kangkung / Sawi (1 porsi)", "kalori": 75, "protein": 3.0, "karbo": 6.5, "lemak": 4.2, "pantangan": "Aman"},
    "sayur_sop": {"label": "Sayur Sop / Bening (1 mangkok)", "kalori": 55, "protein": 2.2, "karbo": 8.5, "lemak": 1.2, "pantangan": "Aman"},
    "lalapan_sayur": {"label": "Lalapan / Sayur Segar (1 porsi)", "kalori": 25, "protein": 1.2, "karbo": 4.8, "lemak": 0.2, "pantangan": "Aman"},
}

LABEL_TO_KEY = {v["label"]: k for k, v in NUTRITION_DB.items()}

# Paket Menu Preset untuk Quick-Log
QUICK_PRESETS = {
    "🍱 Paket Sehat: Nasi + Ayam Bakar + Lalapan": ["nasi_putih", "ayam_bakar", "lalapan_sayur"],
    "🥗 Paket Diet: Ayam Pop + Tumis Kangkung + Telur Rebus": ["ayam_pop", "tumis_kangkung", "telur_rebus"],
    "🍲 Paket Hangat: Soto + Nasi Putih + Tempe Goreng": ["soto", "nasi_putih", "tempe_goreng"],
    "🥩 Paket Lengkap: Nasi + Rendang + Sayur Sop": ["nasi_putih", "rendang", "sayur_sop"],
}

def match_class_to_key(raw_class_name: str):
    key = raw_class_name.lower().strip().replace(" ", "_").replace("-", "_")
    if key in NUTRITION_DB:
        return key
    for k in NUTRITION_DB.keys():
        if k in key or key in k:
            return k
    return None

# ==========================================
# 5. SESSION STATE
# ==========================================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "username" not in st.session_state:
    st.session_state.username = ""
if "last_img_hash" not in st.session_state:
    st.session_state.last_img_hash = None
if "detected_items" not in st.session_state:
    st.session_state.detected_items = []
if "annotated_image" not in st.session_state:
    st.session_state.annotated_image = None
if "live_stream_active" not in st.session_state:
    st.session_state.live_stream_active = False

# ==========================================
# 6. CUSTOM CSS (HIGH-CONTRAST DARK BENTO UI)
# ==========================================
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif !important;
    }

    .stApp {
        background-color: #09090B !important;
        background-image: 
            radial-gradient(circle at 12% 8%, rgba(16, 185, 129, 0.16) 0%, transparent 45%),
            radial-gradient(circle at 88% 92%, rgba(56, 189, 248, 0.10) 0%, transparent 45%) !important;
    }

    .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 2rem !important;
        max-width: 1320px !important;
    }

    header[data-testid="stHeader"], #MainMenu, footer {
        visibility: hidden;
        height: 0px;
    }

    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] h1,
    [data-testid="stMarkdownContainer"] h2,
    [data-testid="stMarkdownContainer"] h3,
    [data-testid="stMarkdownContainer"] h4,
    [data-testid="stMarkdownContainer"] li {
        color: #F1F5F9 !important;
    }

    label, .stTextInput label, .stNumberInput label, .stSelectbox label, .stSlider label {
        color: #F8FAFC !important;
        font-weight: 600 !important;
        font-size: 0.86rem !important;
    }

    .genz-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: rgba(16, 185, 129, 0.20);
        border: 1px solid rgba(52, 211, 153, 0.50);
        color: #A7F3D0 !important;
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 700;
    }

    .genz-badge-warn {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: rgba(245, 158, 11, 0.20);
        border: 1px solid rgba(251, 191, 36, 0.50);
        color: #FDE68A !important;
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 700;
    }

    .hero-title-text {
        font-size: 2.5rem;
        font-weight: 800;
        color: #FFFFFF !important;
        letter-spacing: -0.5px;
    }

    .bento-card {
        background-color: #16161A !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 18px;
        padding: 18px 20px;
        margin-bottom: 14px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.35);
    }
    .bento-card:hover {
        border-color: rgba(52, 211, 153, 0.55) !important;
    }

    .metric-label {
        color: #CBD5E1 !important;
        font-size: 0.76rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.6px;
        margin-bottom: 6px;
    }
    .metric-value {
        font-size: 1.8rem;
        font-weight: 800;
        color: #FFFFFF !important;
        line-height: 1.15;
    }
    .metric-sub {
        font-size: 0.78rem;
        color: #6EE7B7 !important;
        font-weight: 600;
        margin-top: 6px;
    }

    .progress-bg {
        width: 100%;
        height: 8px;
        background: rgba(255, 255, 255, 0.14);
        border-radius: 999px;
        overflow: hidden;
        margin-top: 10px;
    }
    .progress-fill {
        height: 100%;
        background: linear-gradient(90deg, #10B981 0%, #34D399 100%);
        border-radius: 999px;
    }

    [data-testid="stCameraInput"], [data-testid="stFileUploader"] {
        background-color: #16161A !important;
        border: 1.5px dashed rgba(52, 211, 153, 0.50) !important;
        border-radius: 16px !important;
        padding: 12px !important;
    }

    [data-testid="stForm"] {
        background-color: #16161A !important;
        border: 1px solid rgba(255, 255, 255, 0.16) !important;
        border-radius: 22px !important;
        padding: 26px 26px !important;
        box-shadow: 0 20px 40px rgba(0, 0, 0, 0.5);
    }

    .stTabs [data-baseweb="tab-list"] {
        background-color: #16161A !important;
        padding: 5px !important;
        border-radius: 14px !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        gap: 4px;
        margin-bottom: 12px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 10px !important;
        padding: 8px 8px !important;
        border: 1px solid transparent !important;
        background: transparent !important;
        flex: 1;
        justify-content: center;
        white-space: nowrap !important;
    }
    .stTabs [data-baseweb="tab"] p {
        color: #CBD5E1 !important;
        font-weight: 600 !important;
        font-size: 0.80rem !important;
    }
    .stTabs [aria-selected="true"] {
        background: rgba(16, 185, 129, 0.25) !important;
        border: 1px solid rgba(52, 211, 153, 0.60) !important;
    }
    .stTabs [aria-selected="true"] p {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }
    .stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {
        display: none !important;
    }

    .stTextInput > div > div > input, .stNumberInput > div > div > input {
        background-color: #09090B !important;
        border: 1px solid rgba(255, 255, 255, 0.22) !important;
        border-radius: 12px !important;
        color: #FFFFFF !important;
        padding: 0.55rem 0.85rem !important;
    }

    div.stButton > button[kind="primary"], div.stFormSubmitButton > button, div.stDownloadButton > button {
        background: linear-gradient(135deg, #10B981 0%, #059669 100%) !important;
        border: 1px solid rgba(167, 243, 208, 0.50) !important;
        border-radius: 12px !important;
        padding: 0.6rem 1rem !important;
    }
    div.stButton > button[kind="primary"] p, div.stFormSubmitButton > button p, div.stDownloadButton > button p {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }

    div.stButton > button[kind="secondary"] {
        background-color: #27272A !important;
        border: 1px solid rgba(255, 255, 255, 0.20) !important;
        border-radius: 12px !important;
        padding: 0.55rem 0.7rem !important;
    }
    div.stButton > button[kind="secondary"] p {
        color: #FFFFFF !important;
        font-weight: 600 !important;
        font-size: 0.82rem !important;
    }
    div.stButton > button[kind="secondary"]:hover {
        border-color: #34D399 !important;
        background: rgba(16, 185, 129, 0.22) !important;
    }

    .log-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        background-color: #1E1E24 !important;
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 14px;
        padding: 13px 16px;
        margin-bottom: 9px;
    }
</style>
""", unsafe_allow_html=True)


# ==========================================
# 7. HELPER: KALKULASI GIZI, BURN-OFF, HEALTHY SWAP & PDF
# ==========================================
def hitung_target_kemenkes(bb, tb, usia, gender, aktivitas):
    tb_m = tb / 100.0
    imt = bb / (tb_m ** 2)
    bmr = (10 * bb) + (6.25 * tb) - (5 * usia) + (5 if gender == "Laki-laki" else -161)
    faktor = {
        "Jarang Olahraga": 1.2,
        "Olahraga Ringan (1-3x/minggu)": 1.375,
        "Olahraga Sedang (3-5x/minggu)": 1.55,
        "Olahraga Berat (6-7x/minggu)": 1.725
    }
    tdee = bmr * faktor.get(aktivitas, 1.2)
    if imt < 18.5:
        target_kal = int(tdee + 300)
    elif imt > 25.0:
        target_kal = int(tdee - 400)
    else:
        target_kal = int(tdee)
    target_prot = int(bb * 1.4)
    return round(imt, 1), target_kal, target_prot

def hitung_burn_off_olahraga(kalori, bb=65.0):
    # Rumus MET: Kalori/menit = (MET * 3.5 * BB) / 200
    jogging_min = int(kalori / max(((7.0 * 3.5 * bb) / 200), 1))
    jalan_min = int(kalori / max(((3.5 * 3.5 * bb) / 200), 1))
    sepeda_min = int(kalori / max(((5.5 * 3.5 * bb) / 200), 1))
    return jogging_min, jalan_min, sepeda_min

def get_smart_healthy_swap(chosen_key, kondisi_user):
    item = NUTRITION_DB.get(chosen_key)
    if not item:
        return None
    is_restricted = (kondisi_user != "Normal" and kondisi_user in item["pantangan"])
    is_high_cal = item["kalori"] >= 380

    if not is_restricted and not is_high_cal:
        return None

    # Cari alternatif aman dari 15 hidangan utama dengan kalori lebih rendah
    utama_keys = [
        "ayam_bakar", "ayam_betutu", "ayam_goreng", "ayam_pop", "bakso",
        "coto_makassar", "gado_gado", "gudeg", "nasi_goreng", "pempek",
        "rawon", "rendang", "sate_madura", "sate_padang", "soto"
    ]
    alternatif = []
    for k in utama_keys:
        if k == chosen_key:
            continue
        cand = NUTRITION_DB[k]
        if kondisi_user != "Normal" and kondisi_user in cand["pantangan"]:
            continue
        if cand["kalori"] < item["kalori"]:
            alternatif.append(cand)

    alternatif.sort(key=lambda x: (-x["protein"], x["kalori"]))
    if alternatif:
        best = alternatif[0]
        hemat_kal = item["kalori"] - best["kalori"]
        hemat_lemak = round(max(0, item["lemak"] - best["lemak"]), 1)
        return (
            f"💡 **Smart Healthy Swap:** Ganti **{item['label']}** ke **{best['label']}** "
            f"({best['kalori']} kkal, {best['protein']}g Protein) untuk menghemat **{hemat_kal} kkal** "
            f"dan mengurangi lemak sebesar **{hemat_lemak}g**!"
        )
    return None

def calculate_nutrition_score(kalori, target_kal, protein, target_prot, gelas_air):
    if kalori == 0:
        return 0
    cal_ratio = min(kalori / max(target_kal, 1), 1.2)
    cal_score = 40 if 0.7 <= cal_ratio <= 1.05 else max(10, 40 - abs(1.0 - cal_ratio) * 45)
    prot_score = min(40, (protein / max(target_prot, 1)) * 40)
    hydro_score = min(20, (gelas_air / 8.0) * 20)
    return int(min(100, cal_score + prot_score + hydro_score))

def get_ai_meal_recommendation_html(sisa_kalori, sisa_protein, kondisi):
    if sisa_kalori <= 100:
        return "Target kalorimu hari ini sudah terpenuhi! Cukup konsumsi air mineral atau teh tawar hangat."
    candidates = []
    for k, v in NUTRITION_DB.items():
        if kondisi != "Normal" and kondisi in v["pantangan"]:
            continue
        if v["kalori"] <= sisa_kalori and k not in ["nasi_putih", "lalapan_sayur", "sayur_sop", "tumis_kangkung"]:
            score = v["protein"] * 3 - abs((sisa_kalori * 0.6) - v["kalori"]) * 0.05
            candidates.append((score, v))
    candidates.sort(key=lambda x: x[0], reverse=True)
    top = [c[1] for c in candidates[:2]]
    if len(top) >= 2:
        return (
            f"Sisa kuota <b>{sisa_kalori} kkal</b> & butuh <b>{max(0, int(sisa_protein))}g protein</b> lagi "
            f"(Filter: <b>{kondisi}</b>). Rekomendasi menu aman: <b>{top[0]['label']}</b> ({top[0]['kalori']} kkal, {top[0]['protein']}g P) "
            f"atau <b>{top[1]['label']}</b> ({top[1]['kalori']} kkal, {top[1]['protein']}g P)."
        )
    elif len(top) == 1:
        return f"Sisa <b>{sisa_kalori} kkal</b>. Pilihan terbaik: <b>{top[0]['label']}</b> ({top[0]['kalori']} kkal, {top[0]['protein']}g protein)."
    return f"Sisa kalori tinggal <b>{sisa_kalori} kkal</b>. Pilih menu ringan seperti <b>Ayam Pop</b> (210 kkal) atau <b>Tumis Kangkung</b> (75 kkal)."

def generate_pdf_report(username, profile, today_df, total_kal, total_prot, total_karb, total_lem, gelas_air):
    try:
        from fpdf import FPDF
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 10, "LAPORAN PEMANTAUAN GIZI HARIAN - NUTRILENS AI", ln=True, align="C")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"Tanggal Cetak: {datetime.now().strftime('%d-%m-%Y %H:%M')} | Pengguna: @{username}", ln=True, align="C")
        pdf.ln(6)

        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "1. Profil Antropometri & Target Harian (Standar TKPI Kemenkes RI)", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"- Berat Badan: {profile['berat_badan']} kg | Kondisi Kesehatan: {profile['kondisi']}", ln=True)
        pdf.cell(0, 6, f"- Target Energi Harian: {profile['target_kalori']} kkal | Target Protein: {profile['target_protein']} g", ln=True)
        pdf.cell(0, 6, f"- Konsumsi Air Mineral: {gelas_air} Gelas ({gelas_air * 250} ml)", ln=True)
        pdf.ln(4)

        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "2. Ringkasan Asupan Nutrisi Hari Ini", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"- Total Kalori Masuk: {total_kal} kkal ({int((total_kal/max(profile['target_kalori'],1))*100)}% dari target)", ln=True)
        pdf.cell(0, 6, f"- Makronutrisi: Protein {total_prot:.1f}g | Karbohidrat {total_karb:.1f}g | Lemak {total_lem:.1f}g", ln=True)
        pdf.ln(4)

        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "3. Rincian Log Konsumsi Makanan", ln=True)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(20, 7, "Waktu", border=1)
        pdf.cell(75, 7, "Nama Makanan", border=1)
        pdf.cell(20, 7, "Porsi", border=1)
        pdf.cell(25, 7, "Kalori", border=1)
        pdf.cell(50, 7, "Makro (P / K / L)", border=1, ln=True)

        pdf.set_font("Helvetica", "", 9)
        if today_df.empty:
            pdf.cell(190, 7, "Belum ada catatan makanan hari ini.", border=1, ln=True)
        else:
            for _, r in today_df.iterrows():
                nama_clean = str(r["makanan"]).encode("latin-1", "replace").decode("latin-1")
                pdf.cell(20, 7, str(r["waktu"]), border=1)
                pdf.cell(75, 7, nama_clean[:38], border=1)
                pdf.cell(20, 7, f"{r['porsi']}x", border=1)
                pdf.cell(25, 7, f"{r['kalori']} kkal", border=1)
                pdf.cell(50, 7, f"{r['protein']}g / {r['karbo']}g / {r['lemak']}g", border=1, ln=True)

        return bytes(pdf.output())
    except Exception:
        return None

def run_auto_detection(image: Image.Image, conf_threshold: float = 0.25):
    if model_loaded and yolo_model is not None:
        results = yolo_model.predict(
            image,
            conf=conf_threshold,
            iou=0.45,
            agnostic_nms=True,
            max_det=10,
            verbose=False
        )
        res = results[0]
        plotted_bgr = res.plot()
        plotted_rgb = Image.fromarray(plotted_bgr[..., ::-1])

        detections = []
        for box in res.boxes:
            cls_id = int(box.cls[0])
            raw_name = res.names[cls_id]
            conf = float(box.conf[0])
            matched_key = match_class_to_key(raw_name)
            if matched_key is not None:
                detections.append({
                    "db_key": matched_key,
                    "confidence": conf,
                    "porsi": 1.0
                })
        return detections, plotted_rgb
    return [], image


# ==========================================
# 8. HALAMAN LOGIN & REGISTER (MODERN SPLIT VIEW)
# ==========================================
def render_auth_page():
    st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
    left_info, right_form = st.columns([1.15, 1], gap="large")

    with left_info:
        st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
        st.markdown("""
        <div class="genz-badge">⚡ YOLOv8 Object Detection • Standar TKPI Kemenkes RI</div>
        <div style="margin-top: 14px; margin-bottom: 12px;">
            <span class="hero-title-text">NutriLens AI</span> <span style="font-size: 2.4rem;">🥗</span>
        </div>
        <p style="color: #F1F5F9 !important; font-size: 1.05rem; line-height: 1.6; margin-bottom: 24px;">
            Asisten pemantau gizi cerdas berbasis <b>Computer Vision</b> dan <b>Sistem Pakar</b> untuk mengenali kuliner khas Indonesia secara real-time lengkap dengan kalkulasi nutrisi satu piring penuh.
        </p>

        <div class="bento-card" style="padding: 16px 20px; margin-bottom: 12px;">
            <div style="font-weight: 700; color: #6EE7B7 !important; font-size: 0.95rem; margin-bottom: 4px;">
                📸 Deteksi Multi-Objek & 1 Piring Lengkap
            </div>
            <div style="color: #E2E8F0 !important; font-size: 0.86rem;">
                Mengenali 15 hidangan utama Indonesia dilengkapi pencatatan otomatis Nasi Putih, Sayur, dan Lauk pendamping serta konversi pembakaran kalori olahraga.
            </div>
        </div>

        <div class="bento-card" style="padding: 16px 20px; margin-bottom: 12px;">
            <div style="font-weight: 700; color: #7DD3FC !important; font-size: 0.95rem; margin-bottom: 4px;">
                🩺 Personalisasi Medis & Substitusi Sehat
            </div>
            <div style="color: #E2E8F0 !important; font-size: 0.86rem;">
                Target kalori dihitung otomatis memakai persamaan Mifflin-St Jeor dengan filter peringatan pantangan dan fitur Smart Healthy Swap.
            </div>
        </div>
        """, unsafe_allow_html=True)

    with right_form:
        tab_login, tab_register = st.tabs(["🔑 Masuk Akun", "✨ Daftar & Hitung Target Gizi"])

        with tab_login:
            with st.form("login_form"):
                st.markdown("<h3 style='margin:0 0 4px 0; font-weight:800; color:#FFFFFF !important;'>Selamat Datang 👋</h3>", unsafe_allow_html=True)
                st.markdown("<p style='color:#CBD5E1 !important; font-size:0.86rem; margin-bottom:18px;'>Masuk untuk mengakses dashboard pemindai nutrisi Anda.</p>", unsafe_allow_html=True)

                username = st.text_input("Username", placeholder="Contoh: admin atau indrastwn27")
                password = st.text_input("Password", type="password", placeholder="Masukkan password Anda")
                st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
                submit_login = st.form_submit_button("Masuk ke Dashboard →", use_container_width=True)

                if submit_login:
                    if not username.strip() or not password.strip():
                        st.error("Username dan password wajib diisi.")
                    else:
                        conn = sqlite3.connect(DB_FILE)
                        c = conn.cursor()
                        c.execute("SELECT password FROM users WHERE username=?", (username,))
                        row = c.fetchone()
                        conn.close()
                        if row is None:
                            st.error("Akun tidak ditemukan. Silakan pindah ke tab 'Daftar & Hitung Target Gizi'.")
                        elif row[0] != password:
                            st.error("Password salah. Silakan periksa kembali.")
                        else:
                            st.session_state.logged_in = True
                            st.session_state.username = username
                            st.rerun()

        with tab_register:
            with st.form("register_form"):
                st.markdown("<h3 style='margin:0 0 4px 0; font-weight:800; color:#FFFFFF !important;'>Buat Profil Kesehatan ✨</h3>", unsafe_allow_html=True)
                st.markdown("<p style='color:#CBD5E1 !important; font-size:0.85rem; margin-bottom:14px;'>Target kalori harian dihitung otomatis berdasarkan BB, TB & aktivitas Anda.</p>", unsafe_allow_html=True)

                c_u1, c_u2 = st.columns(2)
                with c_u1:
                    new_user = st.text_input("Username Baru", placeholder="Username unik")
                with c_u2:
                    new_pass = st.text_input("Password", type="password", placeholder="Buat password")

                c1, c2, c3 = st.columns(3)
                with c1:
                    bb = st.number_input("Berat (kg)", min_value=30.0, max_value=200.0, value=65.0, step=0.5)
                with c2:
                    tb = st.number_input("Tinggi (cm)", min_value=110.0, max_value=220.0, value=170.0, step=1.0)
                with c3:
                    usia = st.number_input("Usia (th)", min_value=12, max_value=90, value=21)

                c4, c5 = st.columns(2)
                with c4:
                    gender = st.selectbox("Jenis Kelamin", ["Laki-laki", "Perempuan"])
                with c5:
                    aktivitas = st.selectbox("Aktivitas Fisik", [
                        "Jarang Olahraga",
                        "Olahraga Ringan (1-3x/minggu)",
                        "Olahraga Sedang (3-5x/minggu)",
                        "Olahraga Berat (6-7x/minggu)"
                    ])

                kondisi = st.selectbox("Riwayat Kondisi Kesehatan / Pantangan", [
                    "Normal", "Diabetes", "Hipertensi", "Kolesterol", "Alergi Kacang"
                ])

                submit_reg = st.form_submit_button("Daftar & Kalkulasi Target Otomatis →", use_container_width=True)

                if submit_reg:
                    if not new_user.strip() or not new_pass.strip():
                        st.warning("Username dan password wajib diisi!")
                    else:
                        imt, calc_kal, calc_prot = hitung_target_kemenkes(bb, tb, usia, gender, aktivitas)
                        conn = sqlite3.connect(DB_FILE)
                        conn.execute(
                            "INSERT OR REPLACE INTO users (username, password, target_kalori, target_protein, kondisi, berat_badan) VALUES (?, ?, ?, ?, ?, ?)",
                            (new_user, new_pass, calc_kal, calc_prot, kondisi, bb)
                        )
                        conn.commit()
                        conn.close()
                        st.session_state.logged_in = True
                        st.session_state.username = new_user
                        st.rerun()


# ==========================================
# 9. HALAMAN DASHBOARD UTAMA
# ==========================================
def render_dashboard():
    user = st.session_state.username
    profile = get_user_profile(user)
    target_kalori = profile["target_kalori"]
    target_protein = profile["target_protein"]
    kondisi_user = profile["kondisi"]
    bb_user = profile["berat_badan"]

    today_df = get_today_logs(user)
    total_kalori = int(today_df["kalori"].sum()) if not today_df.empty else 0
    total_protein = float(today_df["protein"].sum()) if not today_df.empty else 0.0
    total_karbo = float(today_df["karbo"].sum()) if not today_df.empty else 0.0
    total_lemak = float(today_df["lemak"].sum()) if not today_df.empty else 0.0
    gelas_air = get_hydration(user)

    pct_kalori = min(int((total_kalori / max(target_kalori, 1)) * 100), 100)
    nutri_score = calculate_nutrition_score(total_kalori, target_kalori, total_protein, target_protein, gelas_air)

    # --- TOP NAVBAR ---
    nav_left, nav_right = st.columns([5.5, 1])
    with nav_left:
        status_badge = (
            '<span class="genz-badge">● YOLOv8 Active</span>'
            if model_loaded else
            '<span class="genz-badge-warn">⚠ Model Belum Ditemukan</span>'
        )
        kondisi_badge = (
            f'<span class="genz-badge" style="border-color:rgba(244,114,182,0.5); background:rgba(244,114,182,0.18); color:#FBCFE8 !important;">🩺 Filter: {kondisi_user}</span>'
        )
        bb_badge = (
            f'<span class="genz-badge" style="border-color:rgba(56,189,248,0.5); background:rgba(56,189,248,0.18); color:#BAE6FD !important;">⚖️ BB: {bb_user} kg</span>'
        )
        st.markdown(f"""
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:6px;">
            <span style="font-size:1.75rem; font-weight:800; color:#FFFFFF !important;">
                NutriLens AI
            </span>
            <span style="font-size:1.5rem;">🥗</span>
            {status_badge}
            {kondisi_badge}
            {bb_badge}
        </div>
        <p style="color:#E2E8F0 !important; font-size:0.9rem; margin-top:0;">
            Halo, <b style="color:#FFFFFF !important;">@{user}</b>! Pantau asupan nutrisi harianmu secara real-time dengan AI Vision & Smart Coach.
        </p>
        """, unsafe_allow_html=True)
    with nav_right:
        st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
        if st.button("Keluar 🚪", type="secondary", use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.username = ""
            st.session_state.live_stream_active = False
            st.rerun()

    st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)

    # --- BENTO METRICS ROW (5 KARTU) ---
    m1, m2, m3, m4, m5 = st.columns([1.3, 1, 1, 1, 1])
    with m1:
        st.markdown(f"""
        <div class="bento-card">
            <div class="metric-label">🔥 Kalori Hari Ini</div>
            <div class="metric-value">{total_kalori} <span style="font-size:0.95rem; color:#CBD5E1 !important; font-weight:600;">/ {target_kalori} kkal</span></div>
            <div class="progress-bg"><div class="progress-fill" style="width:{pct_kalori}%;"></div></div>
            <div class="metric-sub">{pct_kalori}% tercapai</div>
        </div>
        """, unsafe_allow_html=True)
    with m2:
        st.markdown(f"""
        <div class="bento-card">
            <div class="metric-label">🥩 Protein</div>
            <div class="metric-value">{total_protein:.1f}<span style="font-size:0.95rem; color:#CBD5E1 !important;"> / {target_protein}g</span></div>
            <div class="metric-sub" style="color:#7DD3FC !important;">Muscle & Recovery</div>
        </div>
        """, unsafe_allow_html=True)
    with m3:
        st.markdown(f"""
        <div class="bento-card">
            <div class="metric-label">🍚 Karbohidrat</div>
            <div class="metric-value">{total_karbo:.1f}<span style="font-size:0.95rem; color:#CBD5E1 !important;"> g</span></div>
            <div class="metric-sub" style="color:#FDE68A !important;">Main Energy</div>
        </div>
        """, unsafe_allow_html=True)
    with m4:
        st.markdown(f"""
        <div class="bento-card">
            <div class="metric-label">🥑 Lemak</div>
            <div class="metric-value">{total_lemak:.1f}<span style="font-size:0.95rem; color:#CBD5E1 !important;"> g</span></div>
            <div class="metric-sub" style="color:#FBCFE8 !important;">Healthy Fats</div>
        </div>
        """, unsafe_allow_html=True)
    with m5:
        score_color = "#6EE7B7" if nutri_score >= 70 else ("#FDE68A" if nutri_score >= 40 else "#E2E8F0")
        st.markdown(f"""
        <div class="bento-card">
            <div class="metric-label">🏆 NutriScore</div>
            <div class="metric-value" style="color:{score_color} !important;">{nutri_score}<span style="font-size:0.95rem; color:#CBD5E1 !important;">/100</span></div>
            <div class="metric-sub" style="color:{score_color} !important;">Daily Balance</div>
        </div>
        """, unsafe_allow_html=True)

    # --- AI SMART NUTRITION COACH BANNER ---
    sisa_kal = max(0, target_kalori - total_kalori)
    sisa_prot = max(0, target_protein - total_protein)
    coach_html = get_ai_meal_recommendation_html(sisa_kal, sisa_prot, kondisi_user)
    st.markdown(f"""
    <div class="bento-card" style="padding:15px 20px; border-color:rgba(52,211,153,0.50); background-color:#132520 !important;">
        <div style="display:flex; align-items:center; gap:12px;">
            <span style="font-size:1.4rem;">🤖</span>
            <div style="font-size:0.9rem; color:#F8FAFC !important; line-height:1.45;">
                <b style="color:#6EE7B7 !important;">AI Nutrition Coach:</b> {coach_html}
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # --- MAIN WORKSPACE ---
    col_scan, col_right = st.columns([1.25, 1], gap="large")

    with col_scan:
        st.markdown("""
        <div class="bento-card" style="padding:14px 18px; margin-bottom:10px;">
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <div>
                    <h4 style="margin:0 0 2px 0; font-weight:700; color:#FFFFFF !important;">📸 AI Food Vision Scanner</h4>
                    <p style="color:#CBD5E1 !important; font-size:0.82rem; margin:0;">
                        Deteksi Multi-Objek 1 Piring + Substitusi Sehat & Konversi Olahraga.
                    </p>
                </div>
                <span class="genz-badge">⚡ Multi-Plate</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

        scan_tab1, scan_tab2, scan_tab3, scan_tab4 = st.tabs([
            "📷 Jepret Cam",
            "🎥 Live Stream",
            "🖼️ Upload Foto",
            "⚡ Preset & Manual"
        ])

        raw_bytes = None
        pil_image = None

        with scan_tab1:
            cam_img = st.camera_input("Bidik makanan menggunakan kamera (Safari mendukung iPhone XS Camera)")
            if cam_img is not None:
                raw_bytes = cam_img.getvalue()
                pil_image = Image.open(cam_img)

        with scan_tab2:
            c_idx, c_start, c_stop = st.columns([1.1, 1, 1])
            with c_idx:
                cam_index = st.selectbox(
                    "Indeks Kamera",
                    options=[0, 1, 2],
                    format_func=lambda idx: f"Kamera {idx} ({'Utama' if idx == 0 else 'Sekunder'})",
                    label_visibility="collapsed"
                )
            with c_start:
                if st.button("▶️ Mulai Stream", type="primary", use_container_width=True):
                    st.session_state.live_stream_active = True
                    st.rerun()
            with c_stop:
                if st.button("⏸️ Kunci Frame", type="secondary", use_container_width=True):
                    st.session_state.live_stream_active = False
                    st.rerun()

            if st.session_state.live_stream_active:
                if not model_loaded:
                    st.warning("File `best.pt` belum ditemukan di folder aplikasi.")
                else:
                    import cv2
                    frame_placeholder = st.empty()
                    cap = cv2.VideoCapture(cam_index, cv2.CAP_AVFOUNDATION)
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                    if not cap.isOpened():
                        st.error(f"Kamera Indeks {cam_index} tidak terbuka. Coba pilih indeks lain.")
                        st.session_state.live_stream_active = False
                    else:
                        while st.session_state.live_stream_active:
                            ret, frame = cap.read()
                            if not ret:
                                break
                            results = yolo_model.predict(
                                frame,
                                conf=0.25,
                                iou=0.45,
                                agnostic_nms=True,
                                max_det=10,
                                verbose=False
                            )
                            res = results[0]
                            annotated = res.plot()
                            annotated_rgb = cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB)
                            frame_placeholder.image(annotated_rgb, channels="RGB", use_container_width=True)

                            dets = []
                            for box in res.boxes:
                                cls_id = int(box.cls[0])
                                matched_key = match_class_to_key(res.names[cls_id])
                                if matched_key is not None:
                                    dets.append({
                                        "db_key": matched_key,
                                        "confidence": float(box.conf[0]),
                                        "porsi": 1.0
                                    })
                            st.session_state.detected_items = dets
                            st.session_state.annotated_image = Image.fromarray(annotated_rgb)
                            st.session_state.last_img_hash = "live_capture_locked"
                            time.sleep(0.03)
                        cap.release()

        with scan_tab3:
            up_img = st.file_uploader("Unggah foto makanan Indonesia (JPG/PNG)", type=["jpg", "jpeg", "png"])
            if up_img is not None:
                raw_bytes = up_img.getvalue()
                pil_image = Image.open(up_img)

        with scan_tab4:
            st.markdown("##### ⚡ Quick-Log Paket Menu 1 Piring")
            pilih_preset = st.selectbox("Pilih Paket Menu Cepat:", list(QUICK_PRESETS.keys()))
            if st.button("🚀 Catat Paket Menu Ini Sekaligus", type="primary", use_container_width=True):
                for key_item in QUICK_PRESETS[pilih_preset]:
                    g = NUTRITION_DB[key_item]
                    add_food_log(user, g["label"], 1.0, g["kalori"], g["protein"], g["karbo"], g["lemak"], "Quick-Preset")
                st.toast("Paket menu lengkap berhasil dicatat!", icon="🍱")
                st.rerun()

            st.divider()
            st.markdown("##### ✍️ Tambah Item Satuan Manual")
            c_m1, c_m2 = st.columns([2, 1])
            with c_m1:
                pilih_label = st.selectbox("Pilih Makanan / Sayur / Lauk", list(LABEL_TO_KEY.keys()))
            with c_m2:
                porsi_manual = st.selectbox("Porsi", [0.5, 1.0, 1.5, 2.0, 2.5, 3.0], index=1)
            if st.button("Tambahkan Satuan ke Log +", type="secondary", use_container_width=True):
                info = NUTRITION_DB[LABEL_TO_KEY[pilih_label]]
                add_food_log(
                    user, info["label"], porsi_manual,
                    info["kalori"] * porsi_manual,
                    info["protein"] * porsi_manual,
                    info["karbo"] * porsi_manual,
                    info["lemak"] * porsi_manual,
                    "Manual"
                )
                st.toast(f"{info['label']} ({porsi_manual}x) disimpan!", icon="✅")
                st.rerun()

        conf_thresh = st.slider("🎛️ Sensitivitas Deteksi AI (Confidence Threshold)", 0.15, 0.85, 0.25, 0.05)

        # ======================================================
        # HASIL DETEKSI MULTI-OBJEK + PLATE BUILDER + BURN-OFF + SWAP
        # ======================================================
        if raw_bytes is not None and pil_image is not None:
            img_hash = hashlib.md5(raw_bytes + str(conf_thresh).encode()).hexdigest()
            if st.session_state.last_img_hash != img_hash:
                with st.spinner("⚡ AI sedang memindai seluruh komponen dalam piring..."):
                    detections, plotted_img = run_auto_detection(pil_image, conf_thresh)
                    st.session_state.last_img_hash = img_hash
                    st.session_state.detected_items = detections
                    st.session_state.annotated_image = plotted_img

        if st.session_state.annotated_image is not None and not st.session_state.live_stream_active:
            if not model_loaded:
                st.warning(f"File `{MODEL_PATH}` belum ditemukan di folder aplikasi.")
            else:
                st.image(st.session_state.annotated_image, caption="Hasil Deteksi Multi-Objek YOLOv8", use_container_width=True)

                dets = st.session_state.detected_items
                current_hash = st.session_state.last_img_hash or "default"

                st.markdown("#### 🍽️ Komponen Makanan dalam 1 Piring:")
                col_add1, col_add2, col_add3, col_add4 = st.columns(4)
                with col_add1:
                    if st.button("🍚 + Nasi Putih", type="secondary", use_container_width=True):
                        st.session_state.detected_items.append({"db_key": "nasi_putih", "confidence": 1.0, "porsi": 1.0})
                        st.rerun()
                with col_add2:
                    if st.button("🥬 + Sayur", type="secondary", use_container_width=True):
                        st.session_state.detected_items.append({"db_key": "tumis_kangkung", "confidence": 1.0, "porsi": 1.0})
                        st.rerun()
                with col_add3:
                    if st.button("➕ Lauk Lain", type="secondary", use_container_width=True):
                        st.session_state.detected_items.append({"db_key": "tempe_goreng", "confidence": 1.0, "porsi": 1.0})
                        st.rerun()
                with col_add4:
                    if dets and st.button("↩️ Hapus Item", type="secondary", use_container_width=True):
                        st.session_state.detected_items.pop()
                        st.rerun()

                if not dets:
                    st.info("Belum ada objek terdeteksi otomatis. Turunkan slider Confidence atau klik tombol tambah komponen di atas.")
                else:
                    edited_records = []
                    all_labels = list(LABEL_TO_KEY.keys())
                    total_piring_kal = 0
                    total_piring_prot = 0.0
                    total_piring_karb = 0.0
                    total_piring_lem = 0.0

                    for idx, item in enumerate(dets):
                        default_label = NUTRITION_DB[item["db_key"]]["label"]
                        default_idx = all_labels.index(default_label) if default_label in all_labels else 0
                        sumber_txt = f"AI: {item['confidence']*100:.1f}%" if item["confidence"] < 1.0 else "Tambahan Piring"

                        c_food, c_portion = st.columns([2.2, 1])
                        with c_food:
                            chosen_label = st.selectbox(
                                f"Item #{idx+1} ({sumber_txt})",
                                all_labels,
                                index=default_idx,
                                key=f"cls_edit_{current_hash}_{idx}"
                            )
                        with c_portion:
                            chosen_porsi = st.selectbox(
                                "Porsi",
                                [0.5, 1.0, 1.5, 2.0, 2.5, 3.0],
                                index=1,
                                key=f"por_edit_{current_hash}_{idx}"
                            )

                        chosen_key = LABEL_TO_KEY[chosen_label]
                        gizi = NUTRITION_DB[chosen_key]
                        kal = int(gizi["kalori"] * chosen_porsi)
                        prot = round(gizi["protein"] * chosen_porsi, 1)
                        karb = round(gizi["karbo"] * chosen_porsi, 1)
                        lem = round(gizi["lemak"] * chosen_porsi, 1)

                        total_piring_kal += kal
                        total_piring_prot += prot
                        total_piring_karb += karb
                        total_piring_lem += lem

                        st.caption(f"Subtotal: **{kal} kkal** • P: {prot}g • K: {karb}g • L: {lem}g")

                        # Peringatan Medis & Smart Healthy Swap
                        if kondisi_user != "Normal" and kondisi_user in gizi["pantangan"]:
                            st.error(f"⚠️ Peringatan ({kondisi_user}): {chosen_label} masuk kategori pantangan ({gizi['pantangan']}).")

                        swap_msg = get_smart_healthy_swap(chosen_key, kondisi_user)
                        if swap_msg:
                            st.info(swap_msg)

                        edited_records.append({
                            "makanan": chosen_label,
                            "porsi": chosen_porsi,
                            "kalori": kal,
                            "protein": prot,
                            "karbo": karb,
                            "lemak": lem,
                            "conf": sumber_txt
                        })

                    # Ringkasan Total 1 Piring + Burn-Off Exercise Calculator
                    jog_m, walk_m, bike_m = hitung_burn_off_olahraga(total_piring_kal, bb_user)
                    st.markdown(f"""
                    <div class="bento-card" style="padding:14px 18px; border-color:rgba(52,211,153,0.50); background-color:#132520 !important;">
                        <div style="font-size:0.85rem; font-weight:700; color:#6EE7B7 !important;">
                            📊 Total Keseluruhan 1 Piring ({len(edited_records)} Item):
                        </div>
                        <div style="font-size:1.15rem; font-weight:800; color:#FFFFFF !important; margin-top:3px;">
                            {total_piring_kal} kkal  •  Protein {total_piring_prot:.1f}g  •  Karbo {total_piring_karb:.1f}g  •  Lemak {total_piring_lem:.1f}g
                        </div>
                        <div style="font-size:0.82rem; color:#BAE6FD !important; margin-top:8px; padding-top:8px; border-top:1px solid rgba(255,255,255,0.12);">
                            🔥 <b>Estimasi Pembakaran Kalori (BB {bb_user} kg):</b> 🏃 Jogging <b>{jog_m} mnt</b>  |  🚶 Jalan Cepat <b>{walk_m} mnt</b>  |  🚴 Bersepeda <b>{bike_m} mnt</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                    if st.button(f"✅ Simpan Semua ({len(edited_records)} Item) ke Food Log", type="primary", use_container_width=True):
                        for rec in edited_records:
                            add_food_log(
                                user, rec["makanan"], rec["porsi"],
                                rec["kalori"], rec["protein"], rec["karbo"], rec["lemak"], rec["conf"]
                            )
                        st.session_state.last_img_hash = None
                        st.session_state.detected_items = []
                        st.session_state.annotated_image = None
                        st.toast(f"{len(edited_records)} item dalam 1 piring berhasil disimpan!", icon="🥗")
                        st.rerun()

    # ======================================================
    # KOLOM KANAN: HYDRATION + LOG + ANALITIK MAKRO + PROFIL
    # ======================================================
    with col_right:
        pct_air = min(int((gelas_air / 8) * 100), 100)
        st.markdown(f"""
        <div class="bento-card">
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <div>
                    <div class="metric-label" style="color:#7DD3FC !important;">💧 Hydration Tracker</div>
                    <div style="font-size:1.5rem; font-weight:800; color:#FFFFFF !important;">
                        {gelas_air} / 8 Gelas <span style="font-size:0.9rem; color:#CBD5E1 !important; font-weight:600;">({gelas_air * 250} ml)</span>
                    </div>
                </div>
                <span class="genz-badge" style="border-color:rgba(56,189,248,0.5); background:rgba(56,189,248,0.18); color:#BAE6FD !important;">{pct_air}%</span>
            </div>
            <div class="progress-bg"><div class="progress-fill" style="width:{pct_air}%; background:linear-gradient(90deg,#0284C7,#38BDF8);"></div></div>
        </div>
        """, unsafe_allow_html=True)

        w1, w2 = st.columns(2)
        with w1:
            if st.button("💧 +1 Gelas (250ml)", type="primary", use_container_width=True):
                update_hydration(user, 1)
                st.rerun()
        with w2:
            if st.button("➖ Kurangi 1 Gelas", type="secondary", use_container_width=True):
                update_hydration(user, -1)
                st.rerun()

        st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

        right_tab1, right_tab2, right_tab3 = st.tabs([
            "📋 Log Hari Ini",
            "📊 Analitik & Export",
            "⚙️ Profil & Filter"
        ])

        with right_tab1:
            if today_df.empty:
                st.markdown("""
                <div class="bento-card" style="text-align:center; padding:34px 20px;">
                    <div style="font-size:2.2rem; margin-bottom:8px;">🍽️</div>
                    <div style="font-weight:700; color:#FFFFFF !important; font-size:1rem;">Belum ada catatan makanan hari ini</div>
                    <p style="color:#CBD5E1 !important; font-size:0.85rem; margin-top:6px;">
                        Scan atau pilih paket menu di panel kiri untuk mulai mencatat nutrisi otomatis.
                    </p>
                </div>
                """, unsafe_allow_html=True)
            else:
                for _, row in today_df.iterrows():
                    porsi_txt = f" ({row['porsi']}x)" if row['porsi'] != 1.0 else ""
                    st.markdown(f"""
                    <div class="log-row">
                        <div>
                            <div style="font-weight:700; color:#FFFFFF !important; font-size:0.95rem;">{row['makanan']}{porsi_txt}</div>
                            <div style="color:#CBD5E1 !important; font-size:0.78rem; margin-top:4px;">
                                🕒 {row['waktu']}  •  P: {row['protein']}g • K: {row['karbo']}g • L: {row['lemak']}g  •  {row['conf']}
                            </div>
                        </div>
                        <div style="text-align:right;">
                            <span style="font-weight:800; color:#6EE7B7 !important; font-size:1.1rem;">{row['kalori']}</span>
                            <span style="font-size:0.78rem; color:#CBD5E1 !important;"> kkal</span>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                if st.button("🗑️ Hapus Log Hari Ini", type="secondary", use_container_width=True):
                    delete_today_logs(user)
                    st.rerun()

        with right_tab2:
            # 1. Grafik Proporsi Makronutrisi (AMDR Kemenkes)
            if total_kalori > 0:
                fig_macro = go.Figure(data=[go.Pie(
                    labels=["Karbohidrat (45-65%)", "Protein (15-25%)", "Lemak (20-30%)"],
                    values=[total_karbo * 4, total_protein * 4, total_lemak * 9],
                    hole=0.55,
                    marker_colors=["#FBBF24", "#38BDF8", "#F472B6"]
                )])
                fig_macro.update_layout(
                    title=dict(text="Proporsi Energi Makronutrisi (Standar AMDR Kemenkes)", font=dict(color="#FFFFFF", size=13)),
                    height=230,
                    margin=dict(t=40, b=10, l=10, r=10),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    legend=dict(font=dict(color="#E2E8F0", size=11))
                )
                st.plotly_chart(fig_macro, use_container_width=True)

            # 2. Simulasi Prediksi Berat Badan (7 & 30 Hari)
            selisih_kal_harian = total_kalori - target_kalori
            est_7_hari = round((selisih_kal_harian * 7) / 7700.0, 2)
            est_30_hari = round((selisih_kal_harian * 30) / 7700.0, 2)
            tanda_7 = "+" if est_7_hari > 0 else ""
            tanda_30 = "+" if est_30_hari > 0 else ""

            st.markdown(f"""
            <div class="bento-card" style="padding:14px 16px;">
                <div style="font-size:0.84rem; font-weight:700; color:#7DD3FC !important; margin-bottom:4px;">
                    ⚖️ Proyeksi Perubahan Berat Badan (Jika Pola Hari Ini Konsisten)
                </div>
                <div style="font-size:0.86rem; color:#F1F5F9 !important;">
                    • Estimasi 7 Hari: <b>{tanda_7}{est_7_hari} kg</b>  |  Estimasi 30 Hari: <b>{tanda_30}{est_30_hari} kg</b>
                </div>
            </div>
            """, unsafe_allow_html=True)

            # 3. Grafik Tren 7 Hari
            trend_df = get_7days_trend(user)
            st.markdown("<div style='font-size:0.86rem; font-weight:700; color:#FFFFFF !important; margin-bottom:6px;'>📈 Tren Kalori 7 Hari Terakhir</div>", unsafe_allow_html=True)
            chart_data = trend_df.set_index("Hari")[["total_kalori"]].rename(columns={"total_kalori": "Kalori (kkal)"})
            st.bar_chart(chart_data, color="#10B981", height=180)

            # 4. Tombol Download CSV & PDF
            col_exp1, col_exp2 = st.columns(2)
            with col_exp1:
                all_logs_df = get_all_user_logs(user)
                if not all_logs_df.empty:
                    csv_bytes = all_logs_df.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        label="📥 Unduh CSV",
                        data=csv_bytes,
                        file_name=f"nutrilens_{user}_{datetime.now().strftime('%Y%m%d')}.csv",
                        mime="text/csv",
                        use_container_width=True
                    )
            with col_exp2:
                pdf_bytes = generate_pdf_report(user, profile, today_df, total_kalori, total_protein, total_karbo, total_lemak, gelas_air)
                if pdf_bytes:
                    st.download_button(
                        label="📄 Unduh PDF",
                        data=pdf_bytes,
                        file_name=f"Laporan_Gizi_{user}_{datetime.now().strftime('%Y%m%d')}.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True
                    )

        with right_tab3:
            st.markdown("##### ⚙️ Pengaturan Profil & Filter Medis Real-Time")
            st.caption("Ubah kondisi kesehatan atau target kalori secara langsung tanpa perlu membuat akun baru.")
            with st.form("edit_profile_form"):
                new_kondisi = st.selectbox(
                    "Status Kondisi Kesehatan / Pantangan",
                    ["Normal", "Diabetes", "Hipertensi", "Kolesterol", "Alergi Kacang"],
                    index=["Normal", "Diabetes", "Hipertensi", "Kolesterol", "Alergi Kacang"].index(kondisi_user)
                )
                c_p1, c_p2 = st.columns(2)
                with c_p1:
                    new_bb = st.number_input("Berat Badan (kg)", min_value=30.0, max_value=200.0, value=float(bb_user), step=0.5)
                    new_target_kal = st.number_input("Target Kalori (kkal)", min_value=1200, max_value=4500, value=int(target_kalori), step=50)
                with c_p2:
                    new_target_prot = st.number_input("Target Protein (g)", min_value=40, max_value=250, value=int(target_protein), step=5)

                if st.form_submit_button("💾 Simpan Perubahan Profil", type="primary", use_container_width=True):
                    update_user_profile_db(user, new_target_kal, new_target_prot, new_kondisi, new_bb)
                    st.toast("Profil & filter kesehatan diperbarui!", icon="✅")
                    st.rerun()


# ==========================================
# 10. ROUTER UTAMA
# ==========================================
if st.session_state.logged_in:
    render_dashboard()
else:
    render_auth_page()