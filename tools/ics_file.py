"""A calendar file (.ics, RFC 5545) from the timeline. Any calendar app can open it."""


def escape(text):
    for old, new in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\r\n", "\\n"), ("\r", "\\n"), ("\n", "\\n")):
        text = text.replace(old, new)
    return text


def fold(line):
    """No line over 75 bytes, and never a letter cut in half."""
    parts, part, size = [], "", 0
    for letter in line:
        width = len(letter.encode("utf-8"))
        if size + width > 75:
            parts.append(part)
            part, size = " ", 1
        part, size = part + letter, size + width
    return "\r\n".join(parts + [part])


def render(events, today):
    from datetime import date, timedelta
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AI Academic Search//EN", "CALSCALE:GREGORIAN"]
    for event in events:
        day = date.fromisoformat(event["date"])
        about = [event["title"]] + ([] if event["confirmed"] else ["This date is not confirmed. Check the official page."])
        about += [event["note"]] if event.get("note") else []  # often the time of day
        lines += ["BEGIN:VEVENT", f"UID:{event['key']}-{event['kind']}{'-' + event['step'] if event['step'] else ''}@ai-academic-search",
                  f"DTSTAMP:{today:%Y%m%d}T000000Z", f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{escape(('Done: ' if event['done'] else '') + event['what'] + ' - ' + event['title'])}",
                  f"DESCRIPTION:{escape(chr(10).join(about + ([event['url']] if event['url'] else [])))}",
                  "TRANSP:TRANSPARENT", "END:VEVENT"]
    return "".join(fold(line) + "\r\n" for line in lines + ["END:VCALENDAR"])
