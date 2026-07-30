"""CLI entrypoint: config/seed -> (optional crawl) -> xlsx.

Usage:
    python main.py                              # seed data only, no crawl
    python main.py --crawl                      # crawl live prices/구성/혜택 first
    python main.py --config config/sites.yaml --seed data/seed_data.yaml \
        --output output/타사모니터링_20260730.xlsx
"""
from __future__ import annotations

import argparse
import datetime as _dt
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from monitor.config_loader import build_monitoring_data, load_seed_data, load_site_config
from monitor.excel_writer import save_workbook

DEFAULT_CONFIG = "config/sites.yaml"
DEFAULT_SEED = "data/seed_data.yaml"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="타사모니터링 엑셀 자동 생성")
    parser.add_argument("--config", default=None, help="사이트 설정 yaml 경로")
    parser.add_argument("--seed", default=DEFAULT_SEED, help="시드 데이터 yaml 경로")
    parser.add_argument("--output", default=None, help="출력 xlsx 경로")
    parser.add_argument("--crawl", action="store_true", help="Playwright로 실제 크롤링 수행")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def resolve_config_path(explicit: str | None) -> str:
    return explicit or DEFAULT_CONFIG


def main(argv=None) -> str:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)

    config_path = resolve_config_path(args.config)
    site_config = load_site_config(config_path)
    seed = load_seed_data(args.seed)
    data = build_monitoring_data(site_config, seed)

    if args.crawl:
        from monitor.crawler import crawl_all

        output_dir = Path(args.output).parent if args.output else Path("output")
        data = crawl_all(data, site_config, output_dir)

    output_path = args.output
    if not output_path:
        today = _dt.date.today().strftime("%Y%m%d")
        output_path = f"output/타사모니터링_{today}.xlsx"

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    save_workbook(data, output_path)
    print(f"생성 완료: {output_path}")
    return output_path


if __name__ == "__main__":
    main()
