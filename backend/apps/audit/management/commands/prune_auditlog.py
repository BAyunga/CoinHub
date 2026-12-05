"""Delete audit entries older than a number of days (default 730 = two years)."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.audit.models import AuditLog


class Command(BaseCommand):
    help = "Delete audit log entries older than --days (default 730). Use --dry-run to only count them."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=730)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=options["days"])
        old = AuditLog.objects.filter(timestamp__lt=cutoff)
        count = old.count()
        if options["dry_run"]:
            self.stdout.write(f"{count} entries are older than {options['days']} days (nothing deleted).")
            return
        # QuerySet.delete() is used on purpose: deleting a single entry through the model is blocked.
        old.delete()
        self.stdout.write(f"Deleted {count} entries older than {options['days']} days.")
