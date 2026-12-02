from shopcart import total


def test_no_discount():
    assert total([(20, 2), (10, 1)]) == 50.0


def test_empty_cart():
    assert total([]) == 0


def test_ten_percent_discount():
    assert total([(20, 2), (10, 1)], discount_percent=10) == 45.0
