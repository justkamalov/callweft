from checkout.orders import submit_order


def test_twice():
    assert submit_order(["book"]) == submit_order(["book"])
