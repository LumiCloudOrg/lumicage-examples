def total(items, discount_percent=0):
    """Sum of price * quantity for (price, quantity) pairs, less a percentage discount, rounded to cents."""
    subtotal = sum(price * quantity for price, quantity in items)
    return round(subtotal * (1 - discount_percent), 2)
