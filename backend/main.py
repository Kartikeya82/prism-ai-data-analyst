"""Backend entry point. From the repository root: uvicorn backend.main:app --reload"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.datasets import router as datasets_router
from backend.api.health import router as health_router

app = FastAPI(title="Prism")
app.add_middleware(
    CORSMiddleware,
    # Both spellings: the Vite dev server may be opened as either.
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(health_router)
app.include_router(datasets_router)
