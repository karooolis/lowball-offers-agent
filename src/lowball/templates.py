"""Lithuanian message template for lowball offers."""

TEMPLATE = (
    "Sveiki, mačiau Jūsų skelbimą - {make} {model} ({year}), "
    "{price_asking} {currency}. Galėčiau pasiūlyti {offer_amount} {currency}. "
    "Ar būtų galimybė susitarti?"
)


def render(
    *,
    make: str,
    model: str,
    year: int,
    price_asking: int,
    offer_amount: int,
    currency: str = "EUR",
) -> str:
    return TEMPLATE.format(
        make=make,
        model=model,
        year=year,
        price_asking=price_asking,
        offer_amount=offer_amount,
        currency=currency,
    )
