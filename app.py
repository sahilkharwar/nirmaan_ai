from fastapi import FastAPI, HTTPException
import csv, os

app = FastAPI(title="pincode-lookup")
DATA_PATH = os.getenv("PINCODE_CSV", "data/pincodes.csv")
_index = {}

def load():
    with open(DATA_PATH, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            _index.setdefault(row["pincode"], []).append(
                {"office": row["officename"], "district": row["district"], "state": row["statename"]}
            )

@app.on_event("startup")
def startup():
    load()

@app.get("/v1/pincode/{pin}")
def lookup(pin: str):
    if not (len(pin) == 6 and pin.isdigit() and pin[0] != "0"):
        raise HTTPException(status_code=400, detail="PIN must be 6 digits and not start with 0")
    offices = _index.get(pin)
    if not offices:
        raise HTTPException(status_code=404, detail="PIN not found")
    return {"pin": pin, "offices": offices}

@app.get("/healthz")
def health():
    return {"ok": True, "pins_loaded": len(_index)}