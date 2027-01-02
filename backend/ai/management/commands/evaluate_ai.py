"""Validate the evaluation corpus offline or run a bounded explicit live evaluation."""

import json
import os

from django.core.management.base import BaseCommand, CommandError

from ai.client import get_llm_client
from ai.configuration import PROVIDER_URLS, LLMConfig
from ai.errors import LLMConfigurationError
from ai.evaluation.dataset import DATASET_VERSION, TASKS, load_evaluation_dataset
from ai.evaluation.runner import run_evaluation
from ai.schemas import valid_model

MAX_LIVE_CASES = 50


class Command(BaseCommand):
    help = "Validate the synthetic AI evaluation data locally, or run a bounded evaluation with --live."

    def add_arguments(self, parser):
        parser.add_argument(
            "--live",
            action="store_true",
            help="Invoke the configured LLM provider. This may incur charges.",
        )
        parser.add_argument(
            "--task", choices=sorted(TASKS), help="Evaluate only one task type."
        )
        parser.add_argument(
            "--limit",
            type=int,
            help=f"Maximum live cases (required with --live; 1-{MAX_LIVE_CASES}).",
        )

    def handle(self, *args, **options):
        try:
            cases = load_evaluation_dataset()
        except Exception as error:
            raise CommandError("The local evaluation dataset is invalid.") from error

        provider = os.getenv("LLM_PROVIDER", "openai")
        supported = provider in PROVIDER_URLS
        model = os.getenv(f"{provider.upper()}_MODEL", "") if supported else ""
        local_configuration = {
            "provider": provider,
            "provider_supported": supported,
            "model_configured": bool(valid_model(model)),
            "credentials_present": supported
            and bool(os.getenv(f"{provider.upper()}_API_KEY")),
            "live_request_sent": False,
        }

        if not options["live"]:
            report = {
                "mode": "offline_validation",
                "dataset_version": DATASET_VERSION,
                "case_count": len(cases),
                "task_counts": {
                    task: sum(case.task == task for case in cases)
                    for task in sorted(TASKS)
                },
                "configuration": local_configuration,
                "message": "Dataset validated. No provider request was sent.",
            }
            self.stdout.write(json.dumps(report, ensure_ascii=False, sort_keys=True))
            return

        limit = options["limit"]
        if type(limit) is not int or not 1 <= limit <= MAX_LIVE_CASES:
            raise CommandError(
                f"Live evaluation requires --limit from 1 to {MAX_LIVE_CASES}."
            )
        if (
            not local_configuration["provider_supported"]
            or not local_configuration["model_configured"]
        ):
            raise CommandError(
                "Configure a supported LLM provider and model before live evaluation."
            )
        selected = [
            case
            for case in cases
            if options["task"] is None or case.task == options["task"]
        ]
        selected = selected[:limit]
        if not selected:
            raise CommandError("No evaluation cases match the selected task.")

        self.stdout.write(
            f"Live evaluation will make at most {len(selected)} logical request(s). Retries may add provider requests and cost."
        )
        try:
            config = LLMConfig.from_environment()
            client = get_llm_client(config)
        except LLMConfigurationError as error:
            raise CommandError("Live LLM configuration is invalid.") from error
        report = run_evaluation(
            tuple(selected), client, provider=config.provider, model=config.model
        )
        self.stdout.write(json.dumps(report, ensure_ascii=False, sort_keys=True))
