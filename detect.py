import cv2
import base64
import requests
import mysql.connector
import os
import time
import random
import string
from datetime import datetime
from inference_sdk import InferenceHTTPClient

# ============================================================
# KONFIGURASI - Sesuaikan dengan setting kamu
# ============================================================
ROBOFLOW_API_KEY = "uOS3hDdX2LxB2qcbxk5U"
ROBOFLOW_WORKSPACE = "sams-workspace-rishh"
ROBOFLOW_WORKFLOW_ID = "clear-o-traffic-enforcement-detection-tracking-and-alpr-1777899785707"

DB_HOST     = "localhost"
DB_USER     = "root"
DB_PASSWORD = ""
DB_NAME     = "clear_o"

# ID CCTV di database (sesuaikan, cek tabel cctv)
CCTV_ID   = 1
CCTV_NAMA = "CCTV-01"
LOKASI    = "Jl. Sudirman No.1"

# Folder simpan foto bukti (di dalam folder CLEAR-O)
UPLOAD_DIR = r"C:\Dev\Environments\xampp\htdocs\CLEAR-O-roboflow\uploads"

# Denda parkir sembarangan (Rupiah)
DENDA_PARKIR = 250000

# Setiap berapa detik cek parkir sembarangan (0 = tiap frame, 5 = tiap 5 detik)
CEK_INTERVAL = 2

# Minimum detik kendaraan diam sebelum dianggap parkir sembarangan
MIN_PARKIR_DETIK = 10
# ============================================================

os.makedirs(UPLOAD_DIR, exist_ok=True)

# Koneksi Roboflow
client = InferenceHTTPClient(
    api_url="https://serverless.roboflow.com",
    api_key=ROBOFLOW_API_KEY
)

def koneksi_db():
    return mysql.connector.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME
    )

def simpan_pelanggaran(nomor_plat, foto_path, deskripsi):
    """Simpan pelanggaran ke database"""
    try:
        db = koneksi_db()
        cursor = db.cursor()

        kode = "TRF-" + datetime.now().strftime("%Y") + "-" + ''.join(random.choices(string.digits, k=4))
        waktu = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Cek apakah nomor plat terdaftar
        cursor.execute("SELECT id FROM users WHERE nomor_plat=%s AND role='warga'", (nomor_plat,))
        user = cursor.fetchone()
        user_id = user[0] if user else None

        # Nama file foto saja (bukan full path)
        foto_nama = os.path.basename(foto_path) if foto_path else None

        cursor.execute("""
            INSERT INTO pelanggaran 
            (kode, nomor_plat, lokasi, jenis, status, waktu, denda, user_id, cctv_id, deskripsi, foto)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            kode, nomor_plat, LOKASI, "Parkir Sembarangan",
            "belum_diproses", waktu, DENDA_PARKIR,
            user_id, CCTV_ID, deskripsi, foto_nama
        ))
        db.commit()
        print(f"[✅] Pelanggaran disimpan: {kode} | Plat: {nomor_plat}")
        cursor.close()
        db.close()
        return kode
    except Exception as e:
        print(f"[❌] Gagal simpan DB: {e}")
        return None

def frame_ke_base64(frame):
    _, buffer = cv2.imencode('.jpg', frame)
    return base64.b64encode(buffer).decode('utf-8')

def simpan_foto(frame, nama_prefix="pelanggaran"):
    nama_file = f"{nama_prefix}_{int(time.time())}.jpg"
    path_lengkap = os.path.join(UPLOAD_DIR, nama_file)
    cv2.imwrite(path_lengkap, frame)
    return path_lengkap

def proses_video(video_path):
    """Proses video file untuk deteksi parkir sembarangan"""
    print(f"\n[🎬] Memproses video: {video_path}")
    
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print("[❌] Gagal membuka video!")
        return

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    total_frame = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"[ℹ️] FPS: {fps} | Total frame: {total_frame}")

    # Track kendaraan yang sudah dilaporkan (hindari duplikat)
    sudah_dilaporkan = set()
    # Track waktu pertama kali kendaraan terdeteksi diam
    waktu_deteksi = {}

    frame_count = 0
    last_cek = 0

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        frame_count += 1
        waktu_sekarang = frame_count / fps  # detik dalam video

        # Cek setiap CEK_INTERVAL detik
        if waktu_sekarang - last_cek < CEK_INTERVAL:
            continue
        last_cek = waktu_sekarang

        print(f"[🔍] Menganalisa detik ke-{waktu_sekarang:.1f} / {total_frame/fps:.1f}")

        try:
            # Kirim frame ke Roboflow Workflow
            img_b64 = frame_ke_base64(frame)
            
            result = client.run_workflow(
                workspace_name=ROBOFLOW_WORKSPACE,
                workflow_id=ROBOFLOW_WORKFLOW_ID,
                images={"image": img_b64},
                use_cache=False
            )

            # Ambil hasil deteksi
            if not result or len(result) == 0:
                continue

            data = result[0] if isinstance(result, list) else result

            # Ambil prediksi kendaraan
            vehicle_preds = data.get("vehicle_predictions", {})
            plate_texts   = data.get("plate_ocr_text", [])

            predictions = []
            if isinstance(vehicle_preds, dict):
                predictions = vehicle_preds.get("predictions", [])
            elif isinstance(vehicle_preds, list):
                predictions = vehicle_preds

            print(f"   → Kendaraan terdeteksi: {len(predictions)}")

            for i, pred in enumerate(predictions):
                # Ambil nomor plat jika ada
                nomor_plat = "TIDAK TERBACA"
                if plate_texts and i < len(plate_texts):
                    teks = plate_texts[i]
                    if isinstance(teks, str) and len(teks) >= 3:
                        nomor_plat = teks.upper().strip()

                kelas = pred.get("class", "vehicle")
                confidence = pred.get("confidence", 0)

                # Buat ID unik untuk kendaraan ini berdasarkan posisi
                x = int(pred.get("x", 0))
                y = int(pred.get("y", 0))
                vehicle_key = f"{x//50}_{y//50}"  # grid 50px

                print(f"   → [{i+1}] Plat: {nomor_plat} | Kelas: {kelas} | Conf: {confidence:.2f}")

                # Cek apakah kendaraan sudah diam cukup lama
                if vehicle_key not in waktu_deteksi:
                    waktu_deteksi[vehicle_key] = waktu_sekarang
                
                lama_diam = waktu_sekarang - waktu_deteksi[vehicle_key]

                # Jika sudah diam >= MIN_PARKIR_DETIK dan belum dilaporkan
                if lama_diam >= MIN_PARKIR_DETIK and nomor_plat not in sudah_dilaporkan:
                    print(f"   🚨 PARKIR SEMBARANGAN! Plat: {nomor_plat} | Diam: {lama_diam:.0f} detik")
                    
                    # Simpan foto bukti
                    foto_path = simpan_foto(frame, f"pelanggaran_{nomor_plat.replace(' ','_')}")
                    
                    deskripsi = (
                        f"Terdeteksi otomatis oleh CCTV {CCTV_NAMA}. "
                        f"Kendaraan [{kelas}] parkir di area terlarang selama {lama_diam:.0f} detik. "
                        f"Confidence: {confidence:.0%}."
                    )
                    
                    kode = simpan_pelanggaran(nomor_plat, foto_path, deskripsi)
                    if kode:
                        sudah_dilaporkan.add(nomor_plat)

        except Exception as e:
            print(f"[⚠️] Error deteksi frame: {e}")
            continue

    cap.release()
    print(f"\n[✅] Selesai! Total pelanggaran ditemukan: {len(sudah_dilaporkan)}")
    if sudah_dilaporkan:
        print(f"   Plat: {', '.join(sudah_dilaporkan)}")

# ============================================================
# JALANKAN
# ============================================================
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("=" * 50)
        print("  CLEAR-O — Deteksi Parkir Sembarangan")
        print("=" * 50)
        print("\nCara pakai:")
        print("  py -3.11 detect.py video_kamu.mp4")
        print("\nContoh:")
        print("  py -3.11 detect.py C:\\Users\\LENOVO\\Videos\\cctv.mp4")
        print("=" * 50)
    else:
        video_path = sys.argv[1]
        if not os.path.exists(video_path):
            print(f"[❌] File tidak ditemukan: {video_path}")
        else:
            proses_video(video_path)