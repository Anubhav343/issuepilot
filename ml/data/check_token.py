"""Calls GitHub's rate-limit endpoint with the token from .env and prints the remaining core requests.
Exits early if GITHUB_TOKEN is missing; the token is never printed.
"""

import os

import requests
from dotenv import load_dotenv

load_dotenv()

token = os.environ.get("GITHUB_TOKEN")
if not token:
    raise SystemExit("GITHUB_TOKEN is missing. Check your .env file.")

headers = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {token}",
}

response = requests.get("https://api.github.com/rate_limit", headers=headers, timeout=30)
print("status:", response.status_code)
response.raise_for_status()

core = response.json()["resources"]["core"]
print("limit:", core["limit"], "remaining:", core["remaining"])
