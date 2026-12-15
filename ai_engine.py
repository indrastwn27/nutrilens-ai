def hitung_imt_dan_target_kalori(bb, tb_cm, usia, gender, aktivitas, kondisi):
    # 1. Hitung IMT (Standar Resmi Kemenkes RI)
    tb_m = tb_cm / 100.0
    imt = bb / (tb_m ** 2)

    if imt < 18.5:
        status_imt = "Kurus (Underweight)"
    elif 18.5 <= imt <= 25.0:
        status_imt = "Normal (Ideal)"
    elif 25.1 <= imt <= 27.0:
        status_imt = "Gemuk Ringan (Overweight)"
    else:
        status_imt = "Gemuk Berat (Obesitas)"

    # 2. Hitung BMR (Rumus Mifflin-St Jeor)
    if gender == "Laki-laki":
        bmr = (10 * bb) + (6.25 * tb_cm) - (5 * usia) + 5
    else:
        bmr = (10 * bb) + (6.25 * tb_cm) - (5 * usia) - 161

    # 3. Faktor Aktivitas Fisik (TDEE)
    faktor_aktivitas = {
        "Jarang Olahraga (Sedentary)": 1.2,
        "Olahraga Ringan (1-3x/minggu)": 1.375,
        "Olahraga Sedang (3-5x/minggu)": 1.55,
        "Olahraga Berat (6-7x/minggu)": 1.725
    }
    tdee = bmr * faktor_aktivitas.get(aktivitas, 1.2)

    # 4. Penyesuaian Target Kalori (Berdasarkan Status IMT Kemenkes)
    if imt < 18.5:
        target_kalori = tdee + 300  # Surplus kalori bertahap
    elif imt > 25.0:
        target_kalori = tdee - 400  # Defisit kalori aman (300-500 kkal/hari)
    else:
        target_kalori = tdee

    return round(imt, 1), status_imt, round(target_kalori, 0)


def evaluasi_kesehatan_makanan(detected_labels, food_db, kondisi_user, sisa_kalori):
    total_kal = 0
    total_karbo = 0
    total_prot = 0
    total_lemak = 0
    peringatan_list = []
    nama_terdeteksi = []

    for label in detected_labels:
        if label in food_db:
            item = food_db[label]
            nama_terdeteksi.append(item["nama"])
            total_kal += item["kalori"]
            total_karbo += item["karbo"]
            total_prot += item["protein"]
            total_lemak += item["lemak"]

            # Cek apakah melanggar pantangan kesehatan akun
            if kondisi_user != "Normal" and kondisi_user in item["pantangan"]:
                peringatan_list.append(
                    f"⚠️ BAHAYA ({kondisi_user}): {item['nama']} tidak disarankan! ({item['deskripsi']})"
                )

    # Cek apakah melebihi sisa kuota kalori harian
    if total_kal > sisa_kalori:
        peringatan_list.append(
            f"⚠️ OVER-CALORIE: Total {total_kal:.0f} kkal melebihi sisa kuota harian Anda ({sisa_kalori:.0f} kkal)!"
        )

    status_akhir = "AMAN & SEHAT" if not peringatan_list else " | ".join(peringatan_list)
    return {
        "nama_list": nama_terdeteksi,
        "total_kalori": total_kal,
        "total_karbo": total_karbo,
        "total_protein": total_prot,
        "total_lemak": total_lemak,
        "peringatan": peringatan_list,
        "status_akhir": status_akhir
    }

def auto_meal_planner(food_db, kondisi_user, sisa_kalori, status_imt):
    """
    Algoritma rekomendasi menu sehat (Constraint-Based + Optimization)
    Menyaring makanan yang aman untuk kondisi kesehatan user dan mendekati target sisa kalori.
    """
    # 1. Filter makanan yang aman (tidak mengandung pantangan user)
    makanan_aman = []
    for label, item in food_db.items():
        if kondisi_user == "Normal" or kondisi_user not in item["pantangan"]:
            makanan_aman.append(item)

    if not makanan_aman:
        return []

    # 2. Target kalori per porsi makan (maksimal 50% dari sisa kalori harian atau max 500 kkal)
    target_porsi = min(max(sisa_kalori * 0.5, 250), 600)

    # 3. Urutkan makanan berdasarkan kedekatan kalori dengan target porsi & prioritas nutrisi
    rekomendasi = sorted(
        makanan_aman,
        key=lambda x: abs(x["kalori"] - target_porsi) - (x["protein"] * 2)
    )

    return rekomendasi[:4]  # Ambil 4 rekomendasi menu terbaik