import re
from urllib.parse import urlsplit
from fnmatch import fnmatchcase


def normalize_octets(value: str) -> str:
    """Compare escaped and literal unreserved octets without decoding reserved separators."""
    from urllib.parse import quote

    def decode(match):
        char = chr(int(match[1], 16))
        return (
            char
            if char.isascii() and (char.isalnum() or char in "-._~")
            else match[0].upper()
        )

    return re.sub(r"%([a-fA-F0-9]{2})", decode, quote(value, safe="/:?@!$&'()*+,;=%[]"))


class Policy:
    def __init__(self, text: str):
        self.groups = []
        self.maps = []
        agents = []
        rules = []
        for line in text.splitlines():
            k, _, v = line.partition("#")[0].partition(":")
            k, v = k.strip().lower(), v.strip()
            if k == "sitemap" and v:
                self.maps.append(v)
            if k == "user-agent" and v:
                if rules:
                    agents, rules = [], []
                if not agents:
                    self.groups.append((agents, rules))
                agents.append(v.lower())
            elif agents and k in ("allow", "disallow", "crawl-delay"):
                rules.append((k, v, line))

    def group(self, bot: str):
        specific = [r for a, r in self.groups if bot.lower() in a]
        return [
            item
            for group in specific or [r for a, r in self.groups if "*" in a]
            for item in group
        ]

    def delay(self, bot: str) -> float:
        return max(
            [0.5]
            + [
                float(v)
                for k, v, _ in self.group(bot)
                if k == "crawl-delay" and re.fullmatch(r"\d+(\.\d+)?", v)
            ]
        )

    def blocked(self, url: str, bot: str) -> str:
        parts = urlsplit(url)
        path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        path = normalize_octets(path)
        matches = []
        for k, v, line in self.group(bot):
            if k == "crawl-delay" or not v:
                continue
            v = normalize_octets(v)
            pattern = v[:-1] if v.endswith("$") else v + "*"
            if fnmatchcase(path, pattern.replace("[", "[[]").replace("?", "[?]")):
                matches.append((len(v), k == "allow", line))
        _, allowed, line = max(matches, default=(0, True, ""))
        return "" if allowed else line
