from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.materials import router as materials_router


app = FastAPI(
    title="GapFinder AI API",
    description="AI-powered study gap diagnosis and personalized revision platform.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(materials_router)


@app.get("/")
def root():
    return {
        "message": "Welcome to GapFinder AI API",
        "status": "running",
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "application": "GapFinder AI",
        "version": "1.0.0",
    }
