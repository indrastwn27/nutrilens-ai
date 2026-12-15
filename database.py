import sqlite3
import hashlib
from datetime import datetime, timedelta
import random

DB_NAME = "nutrilens.db"

def get_connection():
    return sqlite3.connect(DB_NAME, check_same_thread=False)

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def init_db():
    conn = get_connection()
    c = conn.cursor()

    # 1. Tabel Users (Profil BB, TB, Kondisi Kesehatan, Target Kalori)
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            nama_lengkap TEXT NOT NULL,
            usia INTEGER NOT NULL,
            gender TEXT NOT NULL,
            berat_badan REAL NOT NULL,
            tinggi_badan REAL NOT NULL,
            aktivitas TEXT NOT NULL,
            kondisi_kesehatan TEXT NOT NULL,
            target_kalori REAL NOT NULL
        )
    """)

    # 2. Tabel Food Database (15 Kelas Makanan Indonesia)
    c.execute("""
        CREATE TABLE IF NOT EXISTS food_database (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label_yolo TEXT UNIQUE NOT NULL,
            nama_indonesia TEXT NOT NULL,
            kategori TEXT NOT NULL,
            kalori REAL NOT NULL,
            karbo REAL NOT NULL,
            protein REAL NOT NULL,
            lemak REAL NOT NULL,
            tag_pantangan TEXT NOT NULL,
            deskripsi_sehat TEXT NOT NULL
        )
    """)

    # 3. Tabel Food Logs (Riwayat Deteksi Kamera IoT)
    c.execute("""
        CREATE TABLE IF NOT EXISTS food_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            tanggal TEXT NOT NULL,
            waktu TEXT NOT NULL,
            daftar_makanan TEXT NOT NULL,
            total_kalori REAL NOT NULL,
            total_karbo REAL NOT NULL,
            total_protein REAL NOT NULL,
            total_lemak REAL NOT NULL,
            status_peringatan TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    seed_food_data(conn)
    conn.close()

def seed_food_data(conn):
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM food_database")
    if c.fetchone()[0] > 0:
        return

   # Data nilai gizi mengacu pada standar TKPI Kemenkes RI (per 1 porsi saji standar)
    makanan_awal = [
        ("Ayam Bakar", "Ayam Bakar (1 potong / 120g)", "Lauk Utama", 265, 6.0, 27.0, 14.0, "Hipertensi", "Tinggi protein, rendah lemak jenuh dibanding digoreng, namun bumbu oles mengandung natrium."),
        ("Ayam Betutu", "Ayam Betutu (1 potong / 150g)", "Lauk Utama", 290, 5.5, 25.0, 18.0, "Kolesterol, Hipertensi", "Kaya rempah antioksidan, namun mengandung lemak kulit ayam dan minyak kelapa."),
        ("Ayam Goreng", "Ayam Goreng (1 potong / 120g)", "Lauk Utama", 285, 4.0, 24.0, 19.0, "Kolesterol, Hipertensi", "Tinggi lemak jenuh akibat proses penggorengan suhu tinggi."),
        ("Ayam Pop", "Ayam Pop (1 potong / 120g)", "Lauk Utama", 210, 2.0, 26.0, 10.5, "Aman", "Pilihan lauk rendah lemak jenuh karena diungkep air kelapa tanpa digoreng kering."),
        ("Bakso", "Bakso Sapi Kuah (1 mangkok / 250g)", "Makanan Lengkap", 325, 32.0, 18.0, 13.0, "Hipertensi, Kolesterol", "Kuah kaldu sapi tinggi natrium (garam) serta mengandung lemak daging olahan."),
        ("Coto Makassar", "Coto Makassar (1 mangkok / 250g)", "Makanan Lengkap", 380, 18.0, 24.0, 23.0, "Kolesterol, Hipertensi, Alergi Kacang", "Mengandung jeroan sapi tinggi kolesterol serta kuah kacang tanah sangrai."),
        ("Gado Gado", "Gado-Gado (1 porsi / 250g)", "Sayur & Protein", 315, 28.0, 14.0, 16.0, "Alergi Kacang, Diabetes", "Kaya serat dan protein nabati, namun bumbu kacang mengandung gula merah."),
        ("Gudeg", "Gudeg Nangka (1 porsi / 200g)", "Sayur & Lauk", 340, 48.0, 8.0, 13.0, "Diabetes, Kolesterol", "Tinggi gula aren (indeks glikemik tinggi) dan santan kental."),
        ("Nasi Goreng", "Nasi Goreng (1 piring / 250g)", "Karbohidrat Utama", 450, 58.0, 12.0, 18.0, "Diabetes, Kolesterol, Hipertensi", "Tinggi karbohidrat sederhana, kecap manis, natrium, dan minyak goreng."),
        ("Pempek", "Pempek Kapal Selam (1 porsi / 200g)", "Karbohidrat & Ikan", 295, 42.0, 11.0, 9.0, "Diabetes", "Tinggi tepung tapioka dan kuah cuko yang mengandung gula aren."),
        ("Rawon", "Rawon Daging (1 mangkok / 250g)", "Makanan Lengkap", 330, 14.0, 22.0, 20.0, "Kolesterol, Hipertensi", "Menggunakan potongan daging sapi berlemak dan bumbu kaldu tinggi garam."),
        ("Rendang", "Rendang Daging (1 potong / 100g)", "Lauk Utama", 468, 9.0, 22.0, 38.0, "Kolesterol, Hipertensi", "Sangat padat energi dan lemak jenuh dari santan kental yang dimasak lama."),
        ("Sate Madura", "Sate Ayam Madura (10 tusuk / 150g)", "Lauk Utama", 345, 22.0, 26.0, 17.0, "Alergi Kacang, Diabetes", "Sumber protein baik, namun bumbu kacang dan kecap manis tinggi gula."),
        ("Sate Padang", "Sate Padang (10 tusuk / 180g)", "Lauk Utama", 360, 26.0, 23.0, 18.0, "Kolesterol, Hipertensi", "Kuah kental bertepung dan menggunakan daging/lidah sapi berlemak."),
        ("Soto", "Soto Ayam (1 mangkok / 250g)", "Makanan Lengkap", 275, 24.0, 19.0, 11.0, "Hipertensi", "Kalori relatif terkendali, namun perhatikan asupan natrium pada kuah kaldu.")
    ]


    c.executemany("""
        INSERT INTO food_database 
        (label_yolo, nama_indonesia, kategori, kalori, karbo, protein, lemak, tag_pantangan, deskripsi_sehat)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, makanan_awal)
    conn.commit()

def register_user(username, password, nama_lengkap, usia, gender, bb, tb, aktivitas, kondisi, target_kalori):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("""
            INSERT INTO users 
            (username, password, nama_lengkap, usia, gender, berat_badan, tinggi_badan, aktivitas, kondisi_kesehatan, target_kalori)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (username, hash_password(password), nama_lengkap, usia, gender, bb, tb, aktivitas, kondisi, target_kalori))
        conn.commit()
        return True, "Registrasi berhasil! Silakan login."
    except sqlite3.IntegrityError:
        return False, "Username sudah digunakan, silakan pilih username lain."
    finally:
        conn.close()

def login_user(username, password):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE username = ? AND password = ?", (username, hash_password(password)))
    user = c.fetchone()
    conn.close()
    return user

def get_all_foods():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM food_database")
    rows = c.fetchall()
    conn.close()
    foods = {}
    for r in rows:
        foods[r[1]] = {
            "id": r[0], "label": r[1], "nama": r[2], "kategori": r[3],
            "kalori": r[4], "karbo": r[5], "protein": r[6], "lemak": r[7],
            "pantangan": r[8], "deskripsi": r[9]
        }
    return foods

def save_food_log(user_id, daftar_makanan, total_kal, total_karbo, total_prot, total_lemak, status_peringatan):
    conn = get_connection()
    c = conn.cursor()
    now = datetime.now()
    tanggal = now.strftime("%Y-%m-%d")
    waktu = now.strftime("%H:%M:%S")
    c.execute("""
        INSERT INTO food_logs 
        (user_id, tanggal, waktu, daftar_makanan, total_kalori, total_karbo, total_protein, total_lemak, status_peringatan)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (user_id, tanggal, waktu, daftar_makanan, total_kal, total_karbo, total_prot, total_lemak, status_peringatan))
    conn.commit()
    conn.close()

def get_today_calories(user_id):
    conn = get_connection()
    c = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    c.execute("SELECT SUM(total_kalori) FROM food_logs WHERE user_id = ? AND tanggal = ?", (user_id, today))
    res = c.fetchone()[0]
    conn.close()
    return res if res else 0.0

def get_user_logs(user_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT tanggal, waktu, daftar_makanan, total_kalori, total_karbo, total_protein, total_lemak, status_peringatan FROM food_logs WHERE user_id = ? ORDER BY id DESC", (user_id,))
    rows = c.fetchall()
    conn.close()
    return rows