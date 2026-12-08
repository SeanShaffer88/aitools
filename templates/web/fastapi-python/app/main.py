from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="FastAPI Starter")


class EchoIn(BaseModel):
    message: str


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/echo")
def echo(payload: EchoIn) -> dict:
    return {"echo": payload.message}
