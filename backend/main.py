from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from services.drawing_storage import StorageError
from routers.users import router as users_router
from routers.auth import router as auth_router
from routers.projects import router as projects_router
from routers.floor_plans import router as floor_plans_router
from routers.boms import router as boms_router

app = FastAPI(
    title="Intelligent Material Estimator API",
    description="Backend API for the Intelligent Material Estimator",
    version="0.1.0"
)


app.include_router(users_router)
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(floor_plans_router)
app.include_router(boms_router)


@app.exception_handler(StorageError)
async def storage_error_handler(request, exc: StorageError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc: RequestValidationError):
    # Validation details can contain the submitted password in the input field.
    return JSONResponse(status_code=422, content={"detail": [
        {key: error[key] for key in ("type", "loc", "msg")}
        for error in exc.errors()
    ]})  


@app.get("/health")
def health():
    return {"status": "online"}
