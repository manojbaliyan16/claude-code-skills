"""A tiny shop: print the bill for a basket."""
from pricing import total

BASKET = ["tea", "tea", "bread"]


def main():
    """Print what the basket costs."""
    print(f"Total: {total(BASKET)}")


if __name__ == "__main__":
    main()
