from fastapi import FastAPI

from app.routes import items

app = FastAPI(title="Inventory")
app.include_router(items.router)
