from ultralytics import YOLO

def main():
    # 1. Load pre-trained model YOLOv8 Nano
    model = YOLO("yolov8n.pt")

    # 2. Jalankan training menggunakan GPU Apple Silicon (device="mps")
    results = model.train(
        data="dataset_makanan/data.yaml",  # Pastikan path sesuai lokasi file data.yaml
        epochs=50,                         # 50 epoch sudah cukup bagus untuk fine-tuning
        imgsz=640,                         # Ukuran resolusi standar YOLO
        batch=16,                          # Aman untuk RAM 16GB di Mac M2
        device="mps",                      # Menggunakan GPU Apple M2
        project="runs_nutrilens",          # Folder penyimpanan hasil training
        name="model_makanan_indo"          # Nama sub-folder eksperimen
    )

if __name__ == "__main__":
    main()