
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import os
from routes import voice, document, faq
from config import validate_config

@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_config()
    print("✅ Config validated — all required API keys present")
    yield

app = FastAPI(
    title="Swasthya Setu API",
    description="Multilingual Medical Voice Assistant & Document Understanding",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(voice.router, prefix="/api/voice", tags=["Voice"])
app.include_router(document.router, prefix="/api/document", tags=["Document"])
app.include_router(faq.router, prefix="/api/faq", tags=["FAQ"])

@app.get("/health")
def health_check():
    return {"status": "ok", "app": "Swasthya Setu"}

# Determine frontend path: works for both local dev and Docker/HF Spaces
_frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
if not os.path.isdir(_frontend_dir):
    _frontend_dir = "/app/frontend"
app.mount("/", StaticFiles(directory=_frontend_dir, html=True), name="frontend")