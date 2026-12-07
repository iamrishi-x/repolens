from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.models import Item, NewItem
from app.services import item_service

router = APIRouter(prefix="/api")


@router.get("/items", response_model=list[Item])
def list_items():
    return item_service.list_items()


@router.post("/items", response_model=Item)
def create_item(body: NewItem, user=Depends(get_current_user)):
    return item_service.create_item(body.name)
