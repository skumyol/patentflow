#!/usr/bin/env python3
"""PatentFlow Marksoft Local Connector (ADR-0010 / spec 026).

Runs on the customer's Marksoft machine. Polls the local Marksoft Web API
and pushes matter data to the PatentFlow VPS via outbound HTTPS.

Usage:
    python connector.py [--config connector.ini]

Configuration (connector.ini):
    [patentflow]
    vps_url = https://patentflow.example.com
    api_key = <per-firm API key>

    [marksoft]
    url = http://localhost:8080
    username = <marksoft_user>
    password = <marksoft_password>

    [sync]
    poll_interval = 300
    table = viewmarkalarim
"""

from __future__ import annotations

import argparse
import configparser
import logging
import sys
import time
from pathlib import Path

import httpx

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("patentflow-connector")


def load_config(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser()
    if not path.is_file():
        logger.error("Config file not found: %s", path)
        sys.exit(1)
    cp.read(path)
    return cp


def fetch_marksoft_matters(
    base_url: str, username: str, password: str, table: str
) -> list[dict]:
    """Query the Marksoft local Web API for matter data."""
    url = f"{base_url.rstrip('/')}/getdata"
    params = {"table": table}
    auth = httpx.BasicAuth(username, password)

    with httpx.Client(timeout=30) as client:
        resp = client.get(url, params=params, auth=auth)
        resp.raise_for_status()
        data = resp.json()

    if not isinstance(data, list):
        logger.error("Unexpected Marksoft response: expected list, got %s", type(data))
        return []

    matters = []
    for row in data:
        app_no = row.get("basvuruno") or row.get("BASVURUNO")
        if not app_no:
            continue
        matters.append(
            {
                "application_no": str(app_no),
                "title": row.get("baslik") or row.get("BASLIK"),
                "applicant": row.get("basvuru_sahibi") or row.get("BASVURU_SAHIBI"),
                "ip_type": row.get("tur") or row.get("TUR"),
                "status": row.get("durum") or row.get("DURUM"),
                "raw_data": row,
            }
        )
    return matters


def push_to_vps(vps_url: str, api_key: str, matters: list[dict]) -> dict:
    """POST the matter list to the PatentFlow VPS sync endpoint."""
    url = f"{vps_url.rstrip('/')}/api/marksoft/sync"
    headers = {"X-Firm-API-Key": api_key}
    payload = {"matters": matters}

    with httpx.Client(timeout=60) as client:
        resp = client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()


def run_sync(config: configparser.ConfigParser) -> None:
    """One sync cycle: fetch from Marksoft, push to VPS."""
    vps_url = config.get("patentflow", "vps_url")
    api_key = config.get("patentflow", "api_key")
    ms_url = config.get("marksoft", "url", fallback="http://localhost:8080")
    ms_user = config.get("marksoft", "username")
    ms_pass = config.get("marksoft", "password")
    table = config.get("sync", "table", fallback="viewmarkalarim")

    logger.info("Fetching matters from Marksoft at %s", ms_url)
    matters = fetch_marksoft_matters(ms_url, ms_user, ms_pass, table)
    logger.info("Fetched %d matters from Marksoft", len(matters))

    if not matters:
        logger.warning("No matters fetched — skipping sync")
        return

    logger.info("Pushing %d matters to VPS at %s", len(matters), vps_url)
    result = push_to_vps(vps_url, api_key, matters)
    logger.info("Sync complete: %d synced, %d pruned", result.get("synced", 0), result.get("pruned", 0))


def main() -> None:
    parser = argparse.ArgumentParser(description="PatentFlow Marksoft Local Connector")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).parent / "connector.ini",
        help="Path to connector.ini config file",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single sync cycle and exit (default: loop)",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    poll_interval = config.getint("sync", "poll_interval", fallback=300)

    if args.once:
        run_sync(config)
        return

    logger.info("Starting connector loop (poll every %ds)", poll_interval)
    while True:
        try:
            run_sync(config)
        except Exception:
            logger.exception("Sync cycle failed — will retry")
        time.sleep(poll_interval)


if __name__ == "__main__":
    main()
