from app.services.item_service import list_items


def test_list_items_is_callable():
    assert callable(list_items)
