import io
import base64
from fastapi import FastAPI, File, UploadFile, Form
from PIL import Image
from ultralytics import YOLO

app = FastAPI()
model = YOLO("best.pt")

NUTRITION_KEYS = {
    "ayam_bakar", "ayam_betutu", "ayam_goreng", "ayam_pop", "bakso",
    "coto_makassar", "gado_gado", "gudeg", "nasi_goreng", "pempek",
    "rawon", "rendang", "sate_madura", "sate_padang", "soto"
}

def match_class_to_key(raw_name: str):
    key = raw_name.lower().strip().replace(" ", "_").replace("-", "_")
    if key in NUTRITION_KEYS:
        return key
    for k in NUTRITION_KEYS:
        if k in key or key in k:
            return k
    return None

@app.post("/predict")
async def predict_food(file: UploadFile = File(...), conf: float = Form(0.25)):
    contents = await file.read()
    image = Image.open(io.BytesIO(contents)).convert("RGB")

    results = model.predict(image, conf=conf, iou=0.45, agnostic_nms=True, max_det=10, verbose=False)
    res = results[0]

    plotted_bgr = res.plot()
    plotted_rgb = Image.fromarray(plotted_bgr[..., ::-1])
    buffered = io.BytesIO()
    plotted_rgb.save(buffered, format="JPEG", quality=85)
    img_base64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

    detections = []
    for box in res.boxes:
        cls_id = int(box.cls[0])
        matched_key = match_class_to_key(res.names[cls_id])
        if matched_key:
            detections.append({
                "db_key": matched_key,
                "confidence": round(float(box.conf[0]), 4),
                "porsi": 1.0
            })

    return {
        "detections": detections,
        "annotated_image": f"data:image/jpeg;base64,{img_base64}"
    }