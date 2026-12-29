from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from ai.embeddings import EmbeddingError
from ai.errors import LLMConfigurationError
from config.workspace import shared_workspace_mode
from support.semantic_knowledge import index_knowledge_document


class Command(BaseCommand):
    help = "Index semantic vectors for one allowlisted knowledge document."

    def add_arguments(self, parser):
        parser.add_argument("--document", type=UUID, required=True)
        parser.add_argument(
            "--live", action="store_true", help="Authorize paid embedding requests."
        )
        parser.add_argument(
            "--rebuild", action="store_true", help="Replace current embeddings."
        )

    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError(
                "Use the standalone workspace settings for semantic indexing."
            )
        if not options["live"]:
            raise CommandError("Pass --live to authorize embedding requests.")
        try:
            indexed = index_knowledge_document(
                options["document"], rebuild=options["rebuild"]
            )
        except (EmbeddingError, LLMConfigurationError) as error:
            raise CommandError(str(error)) from None
        except DatabaseError:
            raise CommandError(
                "Could not save the semantic index. Retry indexing."
            ) from None
        self.stdout.write(f"Semantic passages indexed: {indexed}")
