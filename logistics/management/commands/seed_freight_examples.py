"""Small, repeatable LCL examples for testing light and heavy freight."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from logistics.models import Client, Loading, Payment, Quote


class Command(BaseCommand):
    help = "Seed two test clients with LFC/HFC cargo, invoices, and quotations."

    def add_arguments(self, parser):
        parser.add_argument("--created-by", default="admin")

    @transaction.atomic
    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options["created_by"]).first()
        if user is None:
            raise CommandError("Create the specified user before seeding freight examples.")

        examples = [
            ("LFC TEST CLIENT", "Amina Test", "0700000101", "LFC-TEST-001", "cbm", Decimal("1.00"), Decimal("230.00"), "Light consolidated cargo"),
            ("HFC TEST CLIENT", "Brian Test", "0700000102", "HFC-KG-TEST-001", "kg", Decimal("4800.00"), Decimal("240.00"), "Heavy cargo entered in kilograms"),
            ("HFC TEST CLIENT", "Brian Test", "0700000102", "HFC-TON-TEST-001", "ton", Decimal("2.50"), Decimal("240.00"), "Heavy cargo entered in metric tonnes"),
        ]
        for name, contact, phone, container, unit, measurement, rate, description in examples:
            client, _ = Client.objects.get_or_create(
                name=name,
                defaults={
                    "company_name": name,
                    "contact_person": contact,
                    "phone": phone,
                    "email": f"{name.split()[0].lower()}-test@example.com",
                    "address": "Kampala, Uganda",
                    "country": "Uganda",
                    "remarks": "[SAMPLE_DATA] LCL freight testing",
                    "created_by": user,
                },
            )
            loading, _ = Loading.objects.get_or_create(
                container_number=container,
                defaults={
                    "client": client,
                    "cargo_type": "freight_cargo",
                    "flow_type": "lcl",
                    "loading_date": timezone.now(),
                    "item_description": f"[SAMPLE_DATA] {description}",
                    "weight": measurement,
                    "lcl_unit": unit,
                    "no_of_packages": "10 packages",
                    "currency": "USD",
                    "port_of_loading": "Nansha",
                    "port_of_discharge": "Kampala",
                    "origin": "Nansha",
                    "destination": "Kampala",
                    "payment_terms": "100% Before Delivery",
                    "created_by": user,
                },
            )
            Payment.objects.get_or_create(
                loading=loading,
                defaults={
                    "rate_per_cbm": rate,
                    "document_handling_fee": Decimal("30.00"),
                    "amount_charged": Decimal("0.00"),
                    "balance": Decimal("0.00"),
                    "created_by": user,
                },
            )
            Quote.objects.get_or_create(
                client=client,
                container_number=container,
                notes="[SAMPLE_DATA] LCL freight testing",
                defaults={
                    "cargo_type": "freight_cargo",
                    "flow_type": "lcl",
                    "item_description": f"[SAMPLE_DATA] {description}",
                    "cbm": measurement,
                    "lcl_unit": unit,
                    "rate_per_cbm": rate,
                    "document_handling_fee": Decimal("30.00"),
                    "port_of_loading": "Nansha",
                    "port_of_discharge": "Kampala",
                    "origin": "Nansha",
                    "destination": "Kampala",
                    "currency": "USD",
                    "created_by": user,
                },
            )

        mixed_client = Client.objects.get(name="LFC TEST CLIENT")
        mixed_lines = [
            {"description": "Light cartons", "quantity": "1.00", "unit": "cbm", "rate": "230.00", "pvoc_rate": "0"},
            {"description": "Heavy equipment", "quantity": "4800.00", "unit": "kg", "rate": "240.00", "pvoc_rate": "0"},
        ]
        mixed_loading, _ = Loading.objects.get_or_create(
            container_number="MIXED-LCL-TEST-001",
            defaults={
                "client": mixed_client, "cargo_type": "freight_cargo", "flow_type": "lcl",
                "loading_date": timezone.now(), "item_description": "[SAMPLE_DATA] Mixed LFC and HFC items",
                "currency": "USD", "port_of_loading": "Nansha", "port_of_discharge": "Kampala",
                "origin": "Nansha", "destination": "Kampala", "created_by": user,
            },
        )
        Payment.objects.get_or_create(
            loading=mixed_loading,
            defaults={"lcl_lines": mixed_lines, "document_handling_fee": Decimal("30.00"), "amount_charged": 0, "balance": 0, "created_by": user},
        )
        Quote.objects.get_or_create(
            client=mixed_client, container_number="MIXED-LCL-TEST-001", notes="[SAMPLE_DATA] Mixed LFC and HFC items",
            defaults={
                "cargo_type": "freight_cargo", "flow_type": "lcl", "lcl_lines": mixed_lines,
                "document_handling_fee": Decimal("30.00"), "origin": "Nansha", "destination": "Kampala",
                "port_of_loading": "Nansha", "port_of_discharge": "Kampala", "currency": "USD", "created_by": user,
            },
        )

        self.stdout.write(self.style.SUCCESS("LFC/HFC examples ready: 2 clients, 4 cargo records, 4 invoices, 4 quotations (including one mixed invoice)."))
