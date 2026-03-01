"""Messages.app SMS sender via AppleScript."""

from __future__ import annotations

import re
import subprocess


def normalize_phone(phone: str) -> str:
    """Normalize a Lithuanian phone number to E.164 format (+370xxxxxxxx)."""
    cleaned = re.sub(r'[\s\-\(\)]', '', phone)

    if cleaned.startswith('+370') and len(cleaned) == 12:
        return cleaned
    if cleaned.startswith('370') and len(cleaned) == 11:
        return '+' + cleaned
    if cleaned.startswith('8') and len(cleaned) == 9:
        return '+370' + cleaned[1:]
    if cleaned.startswith('0') and len(cleaned) == 9:
        return '+370' + cleaned[1:]

    # Already has + prefix but not LT — return as-is
    if cleaned.startswith('+'):
        return cleaned

    raise ValueError(f"Cannot normalize phone number: {phone}")


def send_sms(phone: str, body: str) -> tuple[bool, str]:
    """Send SMS via Messages.app AppleScript.

    Tries the direct buddy approach first.
    Falls back to URL scheme + UI scripting if needed.

    Returns (success, detail_message).
    """
    # Escape for AppleScript
    escaped_body = body.replace('\\', '\\\\').replace('"', '\\"')
    escaped_phone = phone.replace('"', '\\"')

    # Approach 1: Direct Messages.app buddy send
    ok, detail = _send_via_buddy(escaped_phone, escaped_body)
    if ok:
        return True, detail

    # Approach 2: URL scheme to open pre-filled message + UI script send
    ok, detail = _send_via_url_scheme(escaped_phone, escaped_body)
    if ok:
        return True, detail

    return False, f"All send methods failed. Last error: {detail}"


def _send_via_buddy(phone: str, body: str) -> tuple[bool, str]:
    """Try sending via Messages.app buddy AppleScript."""
    script = f'''
        tell application "Messages"
            set targetService to 1st account whose service type = SMS
            set targetBuddy to participant "{phone}" of targetService
            send "{body}" to targetBuddy
        end tell
    '''
    return _run_applescript(script)


def _send_via_url_scheme(phone: str, body: str) -> tuple[bool, str]:
    """Open pre-filled SMS via URL scheme and click send via UI scripting."""
    import urllib.parse

    encoded_body = urllib.parse.quote(body.replace('\\"', '"'))
    clean_phone = phone.replace('\\"', '"')

    # Open the SMS compose window
    open_script = f'open location "sms:{clean_phone}&body={encoded_body}"'
    ok, detail = _run_applescript(open_script)
    if not ok:
        return False, detail

    # Wait for Messages.app to open and UI to be ready, then send
    send_script = '''
        delay 1
        tell application "System Events"
            tell process "Messages"
                set frontmost to true
                delay 0.5
                -- Press Enter to send the message
                key code 36
            end tell
        end tell
    '''
    return _run_applescript(send_script)


def _run_applescript(script: str) -> tuple[bool, str]:
    """Execute an AppleScript and return (success, output_or_error)."""
    result = subprocess.run(
        ['osascript', '-e', script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if result.returncode == 0:
        return True, result.stdout.strip()
    return False, result.stderr.strip()
