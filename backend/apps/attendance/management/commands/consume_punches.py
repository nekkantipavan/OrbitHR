from django.core.management.base import BaseCommand

from apps.attendance import consumer


class Command(BaseCommand):
    help = "Store punches from the gateway's Redis stream and update attendance. Runs until stopped."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Handle what is waiting, then stop")
        parser.add_argument(
            "--retry-pending", action="store_true", help="Also retry entries read earlier but not finished"
        )
        parser.add_argument("--consumer", help="Worker name (default: this machine's name)")

    def handle(self, *args, once=False, retry_pending=False, **options):
        handled = consumer.run(once=once, retry_pending=retry_pending, consumer=options.get("consumer"))
        if once:
            self.stdout.write(f"{handled} punch entries handled.")
