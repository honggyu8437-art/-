#!/usr/bin/env python3
"""Thin wrapper so `python main.py [--crawl]` works from the repo root."""
from src.monitor.cli import main

if __name__ == "__main__":
    main()
