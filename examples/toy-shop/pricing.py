"""Prices and the bill."""

PRICES = {"tea": 120, "bread": 45}


def price(item):
    """Look up one price."""
    if item not in PRICES:
        raise ValueError(f"No price for {item}")
    return PRICES[item]


def total(basket):
    """Add up the basket."""
    return sum(price(item) for item in basket)
