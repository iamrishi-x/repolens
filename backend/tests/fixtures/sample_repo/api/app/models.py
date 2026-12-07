from pydantic import BaseModel


class Item(BaseModel):
    id: int
    name: str


class NewItem(BaseModel):
    name: str
