"""Normalize spoken website names and supported search providers."""
import re


SITES = {
    "gmail": "mail.google.com", "maps": "maps.google.com", "googlemaps": "maps.google.com",
    "googlemeet": "meet.google.com", "googledrive": "drive.google.com", "wikipedia": "wikipedia.org",
    "whatsapp": "web.whatsapp.com", "spotify": "open.spotify.com", "amazon": "amazon.in",
}
SEARCH_URLS = {
    "youtube": "https://www.youtube.com/results?search_query=",
    "github": "https://github.com/search?q=",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
    "google": "https://www.google.com/search?q=",
}


def destination(name):
    compact = re.sub(r"\s+", "", re.sub(r"\b(?:dot|period)\b", ".", name.lower()))
    compact = compact.replace("'", "")
    domain = SITES.get(compact, compact if "." in compact else compact + ".com")
    if len(domain) > 253 or not re.fullmatch(r"([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain):
        raise ValueError("Say a website name or a domain.")
    return "https://" + domain + "/"
