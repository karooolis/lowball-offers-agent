"""Send command — compose and dispatch lowball offers."""

from __future__ import annotations

import time

from rich.console import Console
from rich.table import Table

from lowball import config, db
from lowball.sms import normalize_phone, send_sms
from lowball.templates import render


def run_send(console: Console, *, confirm: bool = False, dry_run: bool = False) -> None:
    cfg = config.load()
    offer_pct = cfg["offer_percentage"]
    daily_cap = int(cfg["daily_send_cap"])
    delay = cfg["send_delay_seconds"]

    already_sent = db.count_messages_today()
    remaining_cap = max(0, daily_cap - already_sent)
    messaged_phones = db.get_messaged_phones()
    listings = db.get_listings(status="pending")

    if not listings:
        console.print("[dim]No pending listings to send.[/dim]")
        return

    # Build send queue
    queue: list[dict] = []
    skipped_no_phone = 0
    skipped_dup = 0

    for row in listings:
        if not row["seller_phone"]:
            skipped_no_phone += 1
            continue
        try:
            phone = normalize_phone(row["seller_phone"])
        except ValueError:
            skipped_no_phone += 1
            continue
        if phone in messaged_phones:
            skipped_dup += 1
            continue

        price = row["price"]
        if not price:
            skipped_no_phone += 1
            continue

        offer = int(price * (1 - offer_pct / 100))
        body = render(
            make=row["make"] or "?",
            model=row["model"] or "?",
            year=row["year"] or 0,
            price_asking=price,
            offer_amount=offer,
            currency=row["currency"] or "EUR",
        )

        queue.append({
            "listing_id": row["id"],
            "phone": phone,
            "body": body,
            "offer": offer,
            "title": row["title"],
            "price": price,
        })
        messaged_phones.add(phone)  # prevent dupes within batch

    # Cap enforcement
    cap_skipped = 0
    if len(queue) > remaining_cap:
        cap_skipped = len(queue) - remaining_cap
        queue = queue[:remaining_cap]

    if not queue:
        console.print(f"[yellow]Nothing to send.[/yellow] "
                       f"No phone: {skipped_no_phone}, duplicate: {skipped_dup}, cap: {cap_skipped}")
        return

    # Preview table
    table = Table(title=f"{'[DRY RUN] ' if dry_run else ''}Offers to Send ({len(queue)})")
    table.add_column("#", style="dim")
    table.add_column("Listing")
    table.add_column("Phone")
    table.add_column("Asking", justify="right")
    table.add_column("Offer", justify="right", style="green")
    table.add_column("Message")

    for i, item in enumerate(queue, 1):
        table.add_row(
            str(i),
            item["title"] or "?",
            item["phone"],
            str(item["price"]),
            str(item["offer"]),
            item["body"][:60] + "..." if len(item["body"]) > 60 else item["body"],
        )
    console.print(table)

    console.print(f"\n[dim]Skipped: {skipped_no_phone} no phone, {skipped_dup} duplicate, {cap_skipped} cap[/dim]")

    if dry_run:
        console.print("[yellow]Dry run — no messages sent.[/yellow]")
        return

    if not confirm:
        resp = console.input(f"\nSend {len(queue)} messages? [y/N] ")
        if resp.lower() != "y":
            console.print("[dim]Cancelled.[/dim]")
            return

    # Send
    sent = 0
    failed = 0
    for item in queue:
        ok, detail = send_sms(item["phone"], item["body"])
        if ok:
            db.record_message(item["listing_id"], item["phone"], item["body"], item["offer"])
            db.update_listing_status(item["listing_id"], "messaged")
            sent += 1
            console.print(f"  [green]✓[/green] {item['phone']}")
        else:
            failed += 1
            console.print(f"  [red]✗[/red] {item['phone']}: {detail}")

        if item != queue[-1]:
            time.sleep(delay)

    console.print(f"\n[bold]Done:[/bold] {sent} sent, {failed} failed, "
                   f"{skipped_no_phone} no phone, {skipped_dup} duplicate, {cap_skipped} cap")
