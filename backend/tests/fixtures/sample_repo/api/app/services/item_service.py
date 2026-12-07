from app.repositories.item_repository import fetch_all, insert


def list_items():
    return fetch_all()


def create_item(name: str):
    return insert(name)
