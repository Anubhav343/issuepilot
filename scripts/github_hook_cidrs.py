"""Prints the IPv4 address ranges GitHub sends webhooks from, one per line, for the server's firewall rule.
The list changes over time, so check it again before relying on an old copy.
"""

import json
import urllib.request

with urllib.request.urlopen("https://api.github.com/meta", timeout=15) as response:
    meta = json.load(response)

for cidr in meta["hooks"]:
    if ":" not in cidr:  # IPv6 ranges contain colons; the instance is IPv4 only
        print(cidr)
