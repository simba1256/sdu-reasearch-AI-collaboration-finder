from fastapi import APIRouter
from .routers import auth, users, queries, researchers, academic, collaboration, admin

api_router = APIRouter()
for router in (auth.router, users.router, queries.router, researchers.router, academic.router, collaboration.router, admin.router):
    api_router.include_router(router)
