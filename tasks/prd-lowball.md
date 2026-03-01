# PRD: Lowball - Automated Vehicle Listing Lowball Offer CLI

## Introduction

Lowball is a Python CLI tool that scrapes vehicle listings (cars & motorcycles) from mobile.de and autoplius.lt, calculates a 30%-below-asking offer, and automatically sends SMS offers to sellers via macOS Messages.app (AppleScript). It tracks seller responses by reading the local Messages database. The user provides search URLs from each platform (pre-filtered on the site), and Lowball handles scraping, deduplication, offer calculation, message sending, and response tracking.

Messages are sent from the user's real iPhone SIM number via SMS forwarding to Mac, making them indistinguishable from normal texts. No Twilio, no costs, no webhook server.

## Goals

- Scrape vehicle listings from mobile.de and autoplius.lt search result pages
- Extract seller phone numbers, price, and vehicle details from listing pages
- Calculate and send 30%-below-asking SMS offers via macOS Messages.app (AppleScript)
- Auto-select message language: German for mobile.de, Lithuanian for autoplius.lt
- Track seller SMS replies by reading ~/Library/Messages/chat.db
- Enforce configurable daily send caps to avoid carrier throttling
- Store all listings and sent messages in SQLite
- Provide clear CLI commands for each step of the workflow

## User Stories

### US-001: Project scaffolding & config system
**Description:** As a developer, I need the Python project structure, dependencies, and config system so I can build on a solid foundation.

**Acceptance Criteria:**
- [ ] Python package with pyproject.toml (Typer, Playwright, Rich)
- [ ] Config file (~/.lowball/config.toml) with: daily_send_cap (default 20), offer_percentage (default 30), send_delay_seconds (default 5)
- [ ] `lowball config show` prints current config
- [ ] `lowball config set <key> <value>` updates config values

### US-002: SQLite database schema & initialization
**Description:** As a developer, I need a database to persist listings and messages across runs.

**Acceptance Criteria:**
- [ ] Auto-creates SQLite DB at ~/.lowball/lowball.db on first run
- [ ] Tables: `searches` (id, url, platform, added_at), `listings` (id, platform, external_id, url, title, make, model, year, mileage, price_asking, currency, seller_phone, seller_name, scraped_at, status), `messages` (id, listing_id, phone_to, body, offer_amount, sent_at, status)
- [ ] Unique constraint on (platform, external_id) to prevent duplicates
- [ ] Enable WAL mode
- [ ] DB migrations handled via simple schema_version table

### US-003: Add/remove search URLs
**Description:** As a user, I want to manage my saved search URLs so the tool knows what to scrape.

**Acceptance Criteria:**
- [ ] `lowball search add <url>` validates and saves a mobile.de or autoplius.lt search URL
- [ ] Auto-detects platform from URL hostname
- [ ] `lowball search list` shows all saved searches
- [ ] `lowball search remove <id>` deletes a saved search
- [ ] Rejects URLs from unsupported platforms with clear error

### US-004: Scrape mobile.de search results
**Description:** As a user, I want to scrape listings from my saved mobile.de search URLs so I can find vehicles to lowball.

**Acceptance Criteria:**
- [ ] Uses Playwright to load mobile.de search pages (handles JS rendering)
- [ ] Paginates through all result pages
- [ ] Extracts from each listing page: title, make, model, year, mileage, asking price, currency, seller phone number, seller name, listing URL
- [ ] Skips listings that already exist in DB (by external_id)
- [ ] Handles cookie consent banners and anti-bot measures (retries, delays)
- [ ] Shows progress bar during scrape
- [ ] `lowball scrape` runs all saved searches; `lowball scrape --url <url>` runs one

### US-005: Scrape autoplius.lt search results
**Description:** As a user, I want to scrape listings from my saved autoplius.lt search URLs.

**Acceptance Criteria:**
- [ ] Same Playwright-based approach as mobile.de but with autoplius.lt selectors
- [ ] Extracts: title, make, model, year, mileage, asking price, currency, seller phone, seller name, listing URL
- [ ] Paginates through results
- [ ] Deduplicates against existing DB entries
- [ ] Handles autoplius.lt-specific page structure
- [ ] Shows progress bar

### US-006: Messages.app SMS sender module
**Description:** As a developer, I need a module that sends SMS via macOS Messages.app using AppleScript, leveraging the iPhone's SIM for SMS forwarding.

**Acceptance Criteria:**
- [ ] `send_sms(to, body)` function sends SMS via AppleScript `osascript` calling Messages.app
- [ ] Handles phone number formatting (international format)
- [ ] Configurable delay between sends (default 5s) to avoid carrier throttling
- [ ] Verifies Messages.app is running before sending
- [ ] `lowball sms test <phone>` sends a test SMS to verify SMS forwarding works
- [ ] Graceful error handling if Messages.app isn't available or SMS forwarding is off
- [ ] Logs each sent message

**Prerequisites:** User must have:
- iPhone paired with Mac for SMS forwarding (Settings > Messages > Text Message Forwarding)
- Messages.app open on Mac
- Terminal granted Accessibility permissions for AppleScript automation

### US-007: Message template system
**Description:** As a user, I want pre-built German and Lithuanian message templates that include vehicle details and my offer.

**Acceptance Criteria:**
- [ ] German template for mobile.de sellers with: greeting, vehicle reference (make/model/year), offer amount, polite closing
- [ ] Lithuanian template for autoplius.lt sellers with same structure
- [ ] Templates support variables: {make}, {model}, {year}, {price_asking}, {offer_amount}, {currency}
- [ ] `lowball template show <platform>` previews the template with sample data
- [ ] Templates stored as strings in code (auto by platform)
- [ ] Keep under 160 chars where possible

### US-008: Send lowball offers
**Description:** As a user, I want to send 30%-below-asking SMS offers to scraped sellers so I can negotiate deals.

**Acceptance Criteria:**
- [ ] `lowball send` shows pending listings (not yet messaged), asks for confirmation
- [ ] `lowball send --confirm` sends without interactive prompt
- [ ] Calculates offer = asking_price * (1 - offer_percentage/100)
- [ ] Composes message from platform-appropriate template
- [ ] Respects daily send cap from config; stops and warns when cap reached
- [ ] Records each sent message in DB
- [ ] Marks listing status as "messaged"
- [ ] Skips listings without a phone number (logs warning)
- [ ] Delays between sends (configurable, default 5s)
- [ ] Shows summary after: X sent, Y skipped (no phone), Z skipped (cap reached)

### US-009: Response tracking via Messages.app database
**Description:** As a user, I want to see seller replies in the CLI so I can follow up on interested sellers.

**Acceptance Criteria:**
- [ ] Reads ~/Library/Messages/chat.db (macOS Messages SQLite DB)
- [ ] Matches incoming messages to sellers by phone number (cross-ref with messages table)
- [ ] `lowball responses` shows replies from sellers we've messaged
- [ ] Updates listing status to "responded" when a reply is detected
- [ ] Shows response timestamp and body
- [ ] Handles Full Disk Access permission requirement (explains to user if access denied)

### US-010: View listings, messages, and responses
**Description:** As a user, I want to see my scraped listings, sent messages, and received responses in the CLI.

**Acceptance Criteria:**
- [ ] `lowball listings` shows all listings in a table (make, model, year, price, status, phone)
- [ ] `lowball listings --status pending|messaged|responded` filters by status
- [ ] `lowball messages` shows sent messages
- [ ] `lowball responses` shows received replies with original listing info
- [ ] `lowball stats` shows summary: total scraped, messaged, responded, response rate
- [ ] Tables are formatted with rich for readability

### US-011: Dry-run & safety features
**Description:** As a user, I want safeguards to prevent accidentally spamming sellers.

**Acceptance Criteria:**
- [ ] `lowball send --dry-run` shows what would be sent without sending
- [ ] Daily cap enforced (default 20/day), configurable via config
- [ ] `lowball send` (without --confirm) always shows preview first and asks y/n
- [ ] Duplicate message prevention: never send to same phone number twice
- [ ] Delay between sends to avoid carrier throttling

## Functional Requirements

- FR-1: Parse and validate mobile.de and autoplius.lt search URLs
- FR-2: Scrape listing pages using Playwright with pagination support
- FR-3: Extract vehicle details and seller phone from individual listing pages
- FR-4: Store listings in SQLite with deduplication by (platform, external_id)
- FR-5: Calculate offer as asking_price * (1 - configurable_percentage / 100)
- FR-6: Send SMS via macOS Messages.app AppleScript (uses iPhone SIM via SMS forwarding)
- FR-7: Select message template by platform (German/Lithuanian)
- FR-8: Enforce configurable daily send cap with clear warnings
- FR-9: Read ~/Library/Messages/chat.db to detect seller replies
- FR-10: Match incoming replies to original outbound messages by phone number
- FR-11: Display listings, messages, and responses in formatted CLI tables
- FR-12: Support dry-run mode for all send operations

## Non-Goals

- No web UI or dashboard (CLI only)
- No Twilio or third-party SMS gateway (Messages.app only)
- No WhatsApp or email integration
- No AI-powered auto-negotiation or auto-reply
- No user-editable templates (hardcoded per-platform for v1)
- No scheduling/cron (user runs commands manually)
- No proxy rotation or advanced anti-bot bypassing
- No multi-user support
- No Windows/Linux support (macOS only, requires Messages.app)

## Technical Considerations

- **Messages.app AppleScript**: Python calls `osascript` with AppleScript to send SMS. Requires: (1) iPhone paired for SMS forwarding, (2) Messages.app running, (3) Terminal/app granted Accessibility permissions in System Settings > Privacy & Security > Accessibility. The AppleScript is roughly: `tell application "Messages" to send "<body>" to buddy "<phone>" of service "SMS"`.
- **Carrier throttling**: Sending too many SMS quickly may trigger carrier rate limits. Default 5s delay between sends. Daily cap of 20 provides additional safety.
- **Messages.app chat.db**: macOS stores all messages at ~/Library/Messages/chat.db. Reading it requires Full Disk Access permission for Terminal. The schema uses `handle` table for phone numbers and `message` table for content. Join on `chat_handle_join` and `chat_message_join`.
- **Anti-scraping**: mobile.de has aggressive bot detection. Playwright with stealth settings, random delays (2-5s between pages), and realistic user-agent strings. May need playwright-stealth plugin. Autoplius.lt is less protected.
- **Phone number extraction**: Seller phone numbers may be hidden behind "show number" buttons. Playwright needs to click these and wait for reveal. Skip listings without phone numbers.
- **Phone number normalization**: Seller phones from scraping and Messages.app DB may be in different formats (+370xxxx vs 8xxxx vs 370xxxx). Normalize all to E.164 format for matching.

## Success Metrics

- Can scrape 100+ listings from a single search URL without getting blocked
- SMS sends successfully via Messages.app with no manual intervention
- End-to-end workflow (scrape -> send -> view responses) completable in under 5 minutes
- Response rate trackable via `lowball stats`

## Open Questions

1. **mobile.de anti-bot**: How aggressive is mobile.de's detection? May need residential proxies if Playwright stealth isn't enough.
2. **"Show number" button**: Do both platforms require clicking a button to reveal seller phone? Need to verify during scraper development.
3. **Messages.app SMS service name**: The AppleScript service identifier for SMS may vary ("SMS", "E:", etc.). Need to test on actual machine.
4. **chat.db schema changes**: Apple occasionally changes the Messages DB schema across macOS versions. May need version-specific queries.
5. **SIM card situation**: Does user have DE and LT SIMs, or just one? If only one SIM, messages to the other country's sellers will still go through but from a foreign number.
