"""Django command-line entry point."""

import os
import sys
from pathlib import Path

from django.core.management import execute_from_command_line


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    if os.getenv("DJANGO_ENV") == "development":
        local_settings = Path(__file__).with_name(".env.local")
        if local_settings.is_file():
            for line in local_settings.read_text(encoding="utf-8-sig").splitlines():
                name, separator, value = line.partition("=")
                if separator and name in {
                    "LLM_PROVIDER",
                    "DEEPSEEK_MODEL",
                    "DEEPSEEK_API_KEY",
                    "LLM_MAX_RETRIES",
                }:
                    os.environ.setdefault(name, value)
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
