"""Typer CLI app — all commands."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from lowball import config, db

app = typer.Typer(name="lowball", help="Lowball offer CLI for autoplius.lt")
console = Console()

# Ensure DB exists on startup
db.init_db()

# ── Config ──────────────────────────────────────────────────────────────

config_app = typer.Typer(help="Manage configuration")
app.add_typer(config_app, name="config")


@config_app.command("show")
def config_show():
    """Show current configuration."""
    cfg = config.load()
    table = Table(title="Configuration")
    table.add_column("Key")
    table.add_column("Value")
    for k, v in sorted(cfg.items()):
        table.add_row(k, str(v))
    console.print(table)


@config_app.command("set")
def config_set(key: str, value: str):
    """Set a configuration value."""
    try:
        parsed = config.set_value(key, value)
        console.print(f"[green]Set {key} = {parsed}[/green]")
    except KeyError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)


# ── Search ──────────────────────────────────────────────────────────────

search_app = typer.Typer(help="Manage saved search URLs")
app.add_typer(search_app, name="search")


@search_app.command("add")
def search_add(url: str):
    """Add an autoplius.lt search URL."""
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if "autoplius.lt" not in (parsed.hostname or ""):
        console.print("[red]URL must be from autoplius.lt[/red]")
        raise typer.Exit(1)
    try:
        search_id = db.add_search(url)
        console.print(f"[green]Search #{search_id} added.[/green]")
    except Exception:
        console.print("[yellow]URL already saved.[/yellow]")


@search_app.command("list")
def search_list():
    """List saved search URLs."""
    rows = db.list_searches()
    if not rows:
        console.print("[dim]No saved searches.[/dim]")
        return
    table = Table(title="Saved Searches")
    table.add_column("ID", style="cyan")
    table.add_column("URL")
    table.add_column("Added")
    for r in rows:
        table.add_row(str(r["id"]), r["url"], r["created_at"])
    console.print(table)


@search_app.command("remove")
def search_remove(search_id: int):
    """Remove a saved search by ID."""
    if db.remove_search(search_id):
        console.print(f"[green]Search #{search_id} removed.[/green]")
    else:
        console.print(f"[red]Search #{search_id} not found.[/red]")
        raise typer.Exit(1)


# ── Scrape ──────────────────────────────────────────────────────────────

@app.command()
def scrape(url: str | None = typer.Option(None, help="Scrape a single URL instead of all saved searches")):
    """Scrape autoplius.lt listings."""
    from lowball.scraper import run_scrape

    if url:
        from urllib.parse import urlparse

        parsed = urlparse(url)
        if "autoplius.lt" not in (parsed.hostname or ""):
            console.print("[red]URL must be from autoplius.lt[/red]")
            raise typer.Exit(1)
        urls = [(None, url)]
    else:
        searches = db.list_searches()
        if not searches:
            console.print("[yellow]No saved searches. Add one with: lowball search add <url>[/yellow]")
            raise typer.Exit(1)
        urls = [(s["id"], s["url"]) for s in searches]

    total_new = 0
    total_skipped = 0
    for search_id, search_url in urls:
        console.print(f"\n[bold]Scraping:[/bold] {search_url}")
        new, skipped = run_scrape(search_id, search_url, console)
        total_new += new
        total_skipped += skipped

    console.print(f"\n[green]Done.[/green] {total_new} new listings, {total_skipped} already existed.")


# ── Template ────────────────────────────────────────────────────────────

@app.command()
def template():
    """Show the message template with sample data."""
    from lowball.templates import render, TEMPLATE

    console.print(f"[bold]Template:[/bold]\n{TEMPLATE}\n")
    sample = render(make="BMW", model="530d", year=2018, price_asking=15000, offer_amount=10500, currency="EUR")
    console.print(f"[bold]Sample:[/bold]\n{sample}")
    console.print(f"[dim]Length: {len(sample)} chars[/dim]")


# ── SMS ─────────────────────────────────────────────────────────────────

sms_app = typer.Typer(help="SMS via Messages.app")
app.add_typer(sms_app, name="sms")


@sms_app.command("test")
def sms_test(phone: str):
    """Send a test SMS to verify Messages.app forwarding."""
    from lowball.sms import send_sms, normalize_phone

    normalized = normalize_phone(phone)
    console.print(f"Sending test to [bold]{normalized}[/bold]...")
    ok, detail = send_sms(normalized, "Test from Lowball CLI 🚗")
    if ok:
        console.print(f"[green]Sent![/green] {detail}")
    else:
        console.print(f"[red]Failed:[/red] {detail}")
        raise typer.Exit(1)


# ── Send ────────────────────────────────────────────────────────────────

@app.command()
def send(
    confirm: bool = typer.Option(False, "--confirm", help="Skip confirmation prompt"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview only, don't send"),
):
    """Send lowball offers to pending listings."""
    from lowball.sender import run_send

    run_send(console, confirm=confirm, dry_run=dry_run)


# ── Viewer commands ─────────────────────────────────────────────────────

@app.command()
def listings(status: str | None = typer.Option(None, help="Filter: pending, messaged, responded")):
    """Show scraped listings."""
    from lowball.views import show_listings

    show_listings(console, status=status)


@app.command()
def messages():
    """Show sent messages."""
    from lowball.views import show_messages

    show_messages(console)


@app.command()
def responses():
    """Show seller replies from Messages.app."""
    from lowball.responses import get_responses
    from lowball.views import show_responses

    try:
        resps = get_responses()
    except PermissionError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)
    show_responses(console, resps)


@app.command()
def stats():
    """Show summary statistics."""
    from lowball.views import show_stats

    show_stats(console)
