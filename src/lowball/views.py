"""Rich table formatters for CLI output."""

from __future__ import annotations

from rich.console import Console
from rich.table import Table

from lowball import db


def show_listings(console: Console, *, status: str | None = None) -> None:
    rows = db.get_listings(status=status)
    if not rows:
        console.print(f"[dim]No listings{f' with status={status}' if status else ''}.[/dim]")
        return

    table = Table(title=f"Listings{f' ({status})' if status else ''}")
    table.add_column("ID", style="cyan")
    table.add_column("Title")
    table.add_column("Year")
    table.add_column("Price", justify="right")
    table.add_column("Phone")
    table.add_column("Status")
    table.add_column("URL", style="dim")

    for r in rows:
        table.add_row(
            str(r["id"]),
            r["title"] or f"{r['make'] or '?'} {r['model'] or '?'}",
            str(r["year"] or ""),
            f"{r['price'] or '?'} {r['currency'] or ''}",
            r["seller_phone"] or "[dim]—[/dim]",
            _status_style(r["status"]),
            r["url"] or "",
        )
    console.print(table)


def show_messages(console: Console) -> None:
    rows = db.get_messages()
    if not rows:
        console.print("[dim]No messages sent yet.[/dim]")
        return

    table = Table(title="Sent Messages")
    table.add_column("ID", style="cyan")
    table.add_column("Listing")
    table.add_column("Phone")
    table.add_column("Offer", justify="right", style="green")
    table.add_column("Sent At")
    table.add_column("Message")

    for r in rows:
        table.add_row(
            str(r["id"]),
            r["title"] or f"{r['make'] or '?'} {r['model'] or '?'}",
            r["phone"],
            str(r["offer_amount"]),
            r["sent_at"],
            r["body"][:50] + "..." if len(r["body"]) > 50 else r["body"],
        )
    console.print(table)


def show_responses(console: Console, responses: list[dict]) -> None:
    if not responses:
        console.print("[dim]No responses yet.[/dim]")
        return

    table = Table(title="Seller Responses")
    table.add_column("Phone")
    table.add_column("Listing")
    table.add_column("Response")
    table.add_column("Date")

    for r in responses:
        listing = r.get("listing", {})
        listing_str = listing.get("title") or f"{listing.get('make', '?')} {listing.get('model', '?')}"
        table.add_row(
            r["phone"],
            listing_str,
            r["text"],
            r["date"],
        )
    console.print(table)


def show_stats(console: Console) -> None:
    all_listings = db.get_listings()
    pending = [l for l in all_listings if l["status"] == "pending"]
    messaged = [l for l in all_listings if l["status"] == "messaged"]
    responded = [l for l in all_listings if l["status"] == "responded"]
    messages = db.get_messages()
    today_count = db.count_messages_today()

    total = len(all_listings)
    response_rate = (len(responded) / len(messaged) * 100) if messaged else 0

    table = Table(title="Stats")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Total listings", str(total))
    table.add_row("Pending", str(len(pending)))
    table.add_row("Messaged", str(len(messaged)))
    table.add_row("Responded", str(len(responded)))
    table.add_row("Total messages sent", str(len(messages)))
    table.add_row("Messages today", str(today_count))
    table.add_row("Response rate", f"{response_rate:.1f}%")
    console.print(table)


def _status_style(status: str) -> str:
    styles = {
        "pending": "[dim]pending[/dim]",
        "messaged": "[yellow]messaged[/yellow]",
        "responded": "[green]responded[/green]",
    }
    return styles.get(status, status)
