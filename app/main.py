from fastapi import FastAPI

app = FastAPI(title="Warm Spot")


@app.get("/health")
def health():
    return {"status": "ok", "app": "warm-spot"}