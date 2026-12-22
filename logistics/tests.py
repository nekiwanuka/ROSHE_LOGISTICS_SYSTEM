from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph as ReportLabParagraph
from reportlab.platypus import Table as ReportLabTable

from .forms import (
    ClientForm,
    InvoiceContainerFormSet,
    LoadingForm,
    PaymentTransactionForm,
    QuoteContainerFormSet,
    QuoteForm,
    QuoteInvoiceConversionForm,
)
from .models import Client, CustomUser, Loading, Payment, PaymentTransaction, Quote
from .payment_stamp import PaymentVerificationStamp, draw_payment_verification_stamp


class LCLFreightBasisTests(TestCase):
    def test_kg_is_billed_as_metric_tonnes_and_cbm_remains_unchanged(self):
        loading = Loading(flow_type="lcl", weight=Decimal("4800"), lcl_unit="kg")
        quote = Quote(flow_type="lcl", cbm=Decimal("4800"), lcl_unit="kg", rate_per_cbm=Decimal("240"))
        self.assertEqual(loading.lcl_billable_quantity, Decimal("4.8"))
        self.assertEqual(loading.lcl_invoice_unit, "TON")
        self.assertEqual(quote.lcl_billable_quantity * quote.rate_per_cbm, Decimal("1152"))
        loading.lcl_unit = "cbm"
        loading.weight = Decimal("1")
        self.assertEqual(loading.lcl_billable_quantity, Decimal("1"))
        self.assertEqual(loading.lcl_invoice_unit, "CBM")

    @override_settings(STATICFILES_STORAGE="django.contrib.staticfiles.storage.StaticFilesStorage")
    def test_mixed_lcl_quote_and_invoice_total_and_pdf(self):
        user = CustomUser.objects.create_superuser(username="mixed-admin", password="test-password")
        self.client.force_login(user)
        customer = Client.objects.create(name="Mixed Freight Client", contact_person="Test", phone="0700000000", address="Kampala", created_by=user)
        lines = [
            {"description": "Light cartons", "quantity": "1.00", "unit": "cbm", "rate": "230.00", "pvoc_rate": "0"},
            {"description": "Heavy equipment", "quantity": "4800.00", "unit": "kg", "rate": "240.00", "pvoc_rate": "0"},
        ]
        loading = Loading.objects.create(client=customer, cargo_type="freight_cargo", flow_type="lcl", loading_date=timezone.now(), container_number="MIXED-TEST-001", origin="Nansha", destination="Kampala", weight=None, created_by=user)
        payment = Payment.objects.create(loading=loading, lcl_lines=lines, document_handling_fee=Decimal("30"), amount_charged=0, balance=0, created_by=user)
        quote = Quote.objects.create(client=customer, cargo_type="freight_cargo", flow_type="lcl", lcl_lines=lines, document_handling_fee=Decimal("30"), origin="Nansha", destination="Kampala", created_by=user)
        self.assertEqual(payment.amount_charged, Decimal("1412.00"))
        self.assertEqual(quote.amount_quoted, Decimal("1412.00"))
        self.assertEqual([row["unit"] for row in payment.lcl_charge_rows], ["CBM", "TON"])
        self.assertEqual(self.client.get(reverse("payment_invoice", args=[payment.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("quote_pdf", args=[quote.pk])).status_code, 200)
        quote.status = "accepted"
        quote.save()
        response = self.client.post(reverse("quote_convert_to_invoice", args=[quote.pk]), {
            "currency": "USD", "port_of_loading": "Nansha", "port_of_discharge": "Kampala",
            "container_number": "MIXED-CONVERT-001", "document_handling_fee": "30.00",
        })
        self.assertEqual(response.status_code, 302)
        quote.refresh_from_db()
        converted = Payment.objects.get(loading=quote.loading)
        self.assertEqual(converted.lcl_lines, lines)
        self.assertEqual(converted.amount_charged, Decimal("1412.00"))



class MixedFCLDocumentTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_superuser(
            username="fcl-admin", password="test-password"
        )
        self.client.force_login(self.user)
        self.customer = Client.objects.create(
            name="Mixed Container Client",
            contact_person="Accounts",
            phone="0700000000",
            address="Kampala",
            created_by=self.user,
        )

    def test_new_freight_documents_use_revised_wording_and_preserve_prior_versions(self):
        loading = Loading.objects.create(
            client=self.customer,
            cargo_type="freight_cargo",
            flow_type="lcl",
            loading_date=timezone.now(),
            container_number="TEST-NANSHA",
            origin="Nasha port",
            destination="Kampala",
            port_of_loading="Nasha port",
            port_of_discharge="Mombasa",
            final_destination="Kampala",
            weight=Decimal("2.00"),
            created_by=self.user,
        )
        lines = [
            {"description": "Cartons", "quantity": "2", "unit": "cbm", "rate": "100"},
            {"description": "Equipment", "quantity": "1000", "unit": "kg", "rate": "150"},
        ]
        payment = Payment.objects.create(
            loading=loading, lcl_lines=lines, document_handling_fee=Decimal("30"),
            amount_charged=0, balance=0, created_by=self.user,
        )
        quote = Quote.objects.create(
            client=self.customer, cargo_type="freight_cargo", flow_type="lcl",
            port_of_loading="Nasha port", port_of_discharge="Mombasa",
            final_destination="Kampala", lcl_lines=lines,
            document_handling_fee=Decimal("30"), created_by=self.user,
        )
        receipt = PaymentTransaction.objects.create(
            payment=payment, amount=Decimal("100"), payment_method="cash",
            received_by="Accounts", verification_status="approved", created_by=self.user,
        )
        self.assertEqual(payment.amount_charged, Decimal("380"))
        self.assertEqual(quote.amount_quoted, Decimal("380"))

        for document, route in ((payment, "payment_invoice"), (quote, "quote_pdf"), (receipt, "payment_receipt")):
            with self.subTest(route=route):
                self.assertEqual(document.document_version, "freight_v3")
                url = reverse(route, args=[document.pk])
                with patch("logistics.views.Paragraph", wraps=ReportLabParagraph) as paragraphs, patch("logistics.views.Table", wraps=ReportLabTable) as tables:
                    response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                paragraph_text = " ".join(str(call.args[0]) for call in paragraphs.call_args_list)
                table_text = " ".join(str(call.args[0]) for call in tables.call_args_list)
                self.assertIn("LCL Ocean Freight – Volume Based", paragraph_text)
                self.assertIn("Heavy Freight Cargo (HFC)", paragraph_text)
                self.assertIn("Documentation", paragraph_text + table_text)
                if route != "payment_receipt":
                    self.assertIn("Port of Loading (POL)", table_text)
                    self.assertIn("Final Destination", table_text)
                    self.assertIn("Nansha Port, China", table_text)
                    self.assertIn("Kampala", table_text)
                    self.assertIn("100% payment before container departure from Mombasa.", paragraph_text)
                    self.assertIn("Freight charges are due upon arrival at Mombasa Port.", paragraph_text)
                    self.assertIn("Pay only to designated company bank accounts", paragraph_text)
                    self.assertIn("UGX payments are subject to Roshe Logistics’ communicated exchange rate.", paragraph_text)
                    self.assertIn("A one-time 5% surcharge applies to overdue balances, as agreed.", paragraph_text)
                    self.assertIn("No cargo release before full payment.", paragraph_text)

                document.document_version = "freight_v2"
                document.save(update_fields=["document_version"])
                with patch("logistics.views.Paragraph", wraps=ReportLabParagraph) as paragraphs:
                    response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                paragraph_text = " ".join(str(call.args[0]) for call in paragraphs.call_args_list)
                self.assertIn("Light Freight Cargo (LFC)", paragraph_text)
                self.assertNotIn("LCL Ocean Freight – Volume Based", paragraph_text)
                self.assertNotIn("100% payment before container departure from Mombasa.", paragraph_text)

    def test_client_company_is_optional_and_shown_on_documents(self):
        form = ClientForm(
            data={
                "name": "Individual Client",
                "contact_person": "Accounts",
                "phone": "0700000000",
                "address": "Kampala",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["company_name"], "")

        self.customer.company_name = "Example Company"
        self.customer.save()
        loading = Loading.objects.create(
            client=self.customer,
            cargo_type="freight_cargo",
            flow_type="lcl",
            loading_date=timezone.now(),
            origin="Mombasa",
            destination="Kampala",
            weight=Decimal("1.00"),
            created_by=self.user,
        )
        payment = Payment.objects.create(
            loading=loading,
            rate_per_cbm=Decimal("100.00"),
            amount_charged=Decimal("100.00"),
            amount_paid=0,
            balance=Decimal("100.00"),
            created_by=self.user,
        )
        transaction = PaymentTransaction.objects.create(
            payment=payment,
            amount=Decimal("100.00"),
            payment_method="cash",
            received_by="Amina N.",
            verification_status="approved",
            created_by=self.user,
        )
        quote_response = self.client.post(
            reverse("quote_create"),
            {
                "client": str(self.customer.pk),
                "cargo_type": "air_cargo",
                "flow_type": "lcl",
                "origin": "Guangzhou",
                "destination": "Entebbe",
                "ctns": "12",
                "gross_weight": "10.00",
                "rate_per_kg": "5.00",
                "status": "draft",
            },
        )
        self.assertEqual(quote_response.status_code, 302)
        quote = Quote.objects.get()

        document_urls = (
            reverse("payment_invoice", args=[payment.pk]),
            reverse("payment_receipt", args=[transaction.pk]),
            reverse("quote_pdf", args=[quote.pk]),
        )
        for document_url in document_urls:
            with self.subTest(document_url=document_url):
                with patch(
                    "logistics.views.Paragraph", wraps=ReportLabParagraph
                ) as paragraph:
                    response = self.client.get(document_url)

                self.assertEqual(response.status_code, 200)
                self.assertTrue(
                    any(
                        "EXAMPLE COMPANY" in str(call.args[0])
                        and "MIXED CONTAINER CLIENT" in str(call.args[0])
                        for call in paragraph.call_args_list
                    )
                )

    def _container_management_data(self):
        return {
            "containers-TOTAL_FORMS": "3",
            "containers-INITIAL_FORMS": "0",
            "containers-MIN_NUM_FORMS": "0",
            "containers-MAX_NUM_FORMS": "1000",
            "containers-0-quantity": "1",
            "containers-0-container_size": "20ft",
            "containers-0-rate_per_container": "1000.00",
            "containers-0-pvoc_per_container": "10.00",
            "containers-0-container_numbers": "MSCU001",
            "containers-1-quantity": "1",
            "containers-1-container_size": "20ft",
            "containers-1-rate_per_container": "1000.00",
            "containers-1-pvoc_per_container": "10.00",
            "containers-1-container_numbers": "MSCU002",
            "containers-2-quantity": "1",
            "containers-2-container_size": "40ft_hc",
            "containers-2-rate_per_container": "1800.00",
            "containers-2-pvoc_per_container": "20.00",
            "containers-2-container_numbers": "MSCU003",
        }

    def test_stamp_dividers_are_continuous_and_symmetric(self):
        pdf_canvas = Canvas(BytesIO())
        with patch.object(pdf_canvas, "line", wraps=pdf_canvas.line) as draw_line:
            draw_payment_verification_stamp(
                pdf_canvas,
                center_x=100,
                center_y=100,
                diameter=100,
                receipt_number="RCT-00001",
                invoice_number="2610001",
                payment_date=timezone.now(),
                fully_paid=True,
            )

        divider_lines = [call.args for call in draw_line.call_args_list]
        self.assertEqual(len(divider_lines), 2)
        self.assertEqual(divider_lines[0][0], divider_lines[1][0])
        self.assertEqual(divider_lines[0][2], divider_lines[1][2])
        self.assertTrue(all(line[1] == line[3] for line in divider_lines))

    def test_stamp_numbers_remain_full_size_when_values_fit(self):
        payment_date = timezone.now()
        pdf_canvas = Canvas(BytesIO())
        original_draw_centred = pdf_canvas.drawCentredString
        rendered_font_sizes = {}
        rendered_fonts = {}

        def capture_font_size(x, y, text):
            rendered_font_sizes[text] = pdf_canvas._fontsize
            rendered_fonts[text] = pdf_canvas._fontname
            return original_draw_centred(x, y, text)

        with patch.object(
            pdf_canvas,
            "drawCentredString",
            side_effect=capture_font_size,
        ):
            draw_payment_verification_stamp(
                pdf_canvas,
                center_x=100,
                center_y=100,
                diameter=100,
                receipt_number="RCT-00001",
                invoice_number="2610001",
                payment_date=payment_date,
                fully_paid=True,
            )

        expected_font_size = 100 * 0.0735
        self.assertEqual(rendered_font_sizes["2610001"], expected_font_size)
        self.assertEqual(
            rendered_font_sizes[payment_date.strftime("%Y-%m-%d")],
            expected_font_size,
        )
        self.assertEqual(rendered_fonts["2610001"], "Helvetica")
        self.assertEqual(
            rendered_fonts[payment_date.strftime("%Y-%m-%d")],
            "Helvetica",
        )

    def test_quote_form_includes_air_route_and_excludes_loading_date(self):
        form = QuoteForm()

        self.assertIn("origin", form.fields)
        self.assertIn("destination", form.fields)
        self.assertNotIn("loading_date", form.fields)
        self.assertEqual(
            form.fields["port_of_loading"].widget.attrs["placeholder"], "POL"
        )
        self.assertEqual(
            form.fields["port_of_discharge"].widget.attrs["placeholder"],
            "Destination",
        )

    def test_air_cargo_quote_create_needs_no_retired_shipment_fields(self):
        response = self.client.post(
            reverse("quote_create"),
            {
                "client": str(self.customer.pk),
                "cargo_type": "air_cargo",
                "flow_type": "lcl",
                "origin": "Guangzhou",
                "destination": "Entebbe",
                "ctns": "12",
                "no_of_packages": "12 cartons",
                "gross_weight": "245.50",
                "air_rate_basis": "package",
                "rate_per_kg": "18.00",
                "handling_fees": "25.00",
                "currency": "USD",
                "status": "draft",
            },
        )

        self.assertEqual(response.status_code, 302)
        quote = Quote.objects.get()
        self.assertEqual(quote.origin, "Guangzhou")
        self.assertEqual(quote.destination, "Entebbe")
        self.assertEqual(quote.ctns, 12)
        self.assertEqual(quote.no_of_packages, "")
        self.assertEqual(quote.gross_weight, Decimal("245.50"))
        quote_pdf_response = self.client.get(reverse("quote_pdf", args=[quote.pk]))
        self.assertEqual(quote_pdf_response.status_code, 200)
        self.assertEqual(quote_pdf_response["Content-Type"], "application/pdf")
        self.assertEqual(quote.item_number, "")
        self.assertEqual(quote.item_description, "")
        self.assertEqual(quote.airline, "")
        self.assertEqual(quote.awb_number, "")
        self.assertEqual(quote.commodity, "")
        self.assertIsNone(quote.flight_date)
        self.assertIsNone(quote.estimated_arrival)

    def test_fcl_quote_row_hides_optional_container_number(self):
        form = QuoteContainerFormSet(prefix="containers").empty_form

        self.assertEqual(form.fields["container_numbers"].widget.input_type, "hidden")
        self.assertFalse(form.fields["container_numbers"].required)
        self.assertIn("pvoc_per_container", form.fields)
        self.assertEqual(form.fields["quantity"].max_value, 1)
        self.assertTrue(form.fields["quantity"].widget.is_hidden)

    def test_fcl_conversion_row_requires_container_number(self):
        form = InvoiceContainerFormSet(prefix="containers").empty_form

        self.assertEqual(form.fields["container_numbers"].widget.input_type, "text")
        self.assertTrue(form.fields["container_numbers"].required)

    @override_settings(
        STORAGES={
            "default": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
            },
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
            },
        }
    )
    def test_loading_form_keeps_packages_for_lcl_and_air_but_clears_fcl(self):
        response = self.client.get(reverse("loading_create"))
        self.assertContains(response, "No. Of Packages")

        common_data = {
            "client": str(self.customer.pk),
            "loading_date": "2026-10-25T10:00",
            "origin": "Mombasa",
            "destination": "Kampala",
            "no_of_packages": "12 cartons",
        }
        lcl_form = LoadingForm(
            data={
                **common_data,
                "cargo_type": "freight_cargo",
                "flow_type": "lcl",
                "container_number": "LCL-TEST-01",
                "port_of_loading": "Mombasa",
                "port_of_discharge": "Kampala",
                "weight": "1.00",
            }
        )
        self.assertTrue(lcl_form.is_valid(), lcl_form.errors)
        self.assertEqual(lcl_form.cleaned_data["no_of_packages"], "12 cartons")

        air_form = LoadingForm(
            data={
                **common_data,
                "cargo_type": "air_cargo",
                "flow_type": "lcl",
                "ctns": "12",
                "gross_weight": "10.00",
                "rate_per_kg": "5.00",
            }
        )
        self.assertTrue(air_form.is_valid(), air_form.errors)
        self.assertEqual(air_form.cleaned_data["ctns"], 12)
        self.assertEqual(air_form.cleaned_data["no_of_packages"], "")

        fcl_form = LoadingForm(
            data={
                **common_data,
                "cargo_type": "freight_cargo",
                "flow_type": "fcl",
                "port_of_loading": "Mombasa",
                "port_of_discharge": "Kampala",
                "container_size": "20ft",
            },
            uses_container_lines=True,
        )
        self.assertTrue(fcl_form.is_valid(), fcl_form.errors)
        self.assertEqual(fcl_form.cleaned_data["no_of_packages"], "")

    def test_invoice_conversion_excludes_route_fields_and_fcl_cbm(self):
        quote = Quote(cargo_type="freight_cargo", flow_type="fcl")
        form = QuoteInvoiceConversionForm(quote=quote, uses_container_lines=True)

        for field_name in (
            "loading_date",
            "origin",
            "destination",
            "final_destination",
            "vessel_voyage",
            "etd",
            "eta",
            "measurement",
            "incoterm",
            "no_of_packages",
        ):
            self.assertNotIn(field_name, form.fields)
        self.assertEqual(form.fields["port_of_loading"].label, "POL")
        self.assertEqual(form.fields["port_of_discharge"].label, "Destination")
        self.assertEqual(
            form.fields["port_of_discharge"].widget.attrs["placeholder"],
            "Destination",
        )

    def test_invoice_conversion_retains_cbm_for_lcl_only(self):
        quote = Quote(cargo_type="freight_cargo", flow_type="lcl")
        form = QuoteInvoiceConversionForm(quote=quote)

        self.assertIn("measurement", form.fields)
        self.assertIn("no_of_packages", form.fields)
        self.assertNotIn("container_number", form.fields)
        self.assertNotIn("container_size", form.fields)

    def test_air_cargo_invoice_conversion_form_omits_freight_fields(self):
        quote = Quote(cargo_type="air_cargo", flow_type="lcl")

        form = QuoteInvoiceConversionForm(quote=quote, uses_container_lines=True)

        self.assertIn("origin", form.fields)
        self.assertIn("destination", form.fields)
        self.assertIn("ctns", form.fields)
        self.assertNotIn("no_of_packages", form.fields)
        self.assertIn("gross_weight", form.fields)
        self.assertNotIn("item_number", form.fields)
        self.assertNotIn("item_description", form.fields)
        self.assertNotIn("cargo_unit", form.fields)
        self.assertNotIn("airline", form.fields)
        self.assertNotIn("measurement", form.fields)
        self.assertNotIn("container_number", form.fields)
        self.assertNotIn("container_size", form.fields)
        self.assertNotIn("port_of_loading", form.fields)
        self.assertNotIn("port_of_discharge", form.fields)

    @override_settings(
        STORAGES={
            "default": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
            },
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
            },
        }
    )
    def test_air_cargo_invoice_conversion_page_loads(self):
        quote = Quote.objects.create(
            client=self.customer,
            cargo_type="air_cargo",
            flow_type="lcl",
            status="accepted",
            created_by=self.user,
        )

        response = self.client.get(reverse("quote_convert_to_invoice", args=[quote.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Air Cargo Details")

    @override_settings(
        STORAGES={
            "default": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
            },
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
            },
        }
    )
    def test_air_cargo_conversion_saves_only_current_shipment_details(self):
        quote = Quote.objects.create(
            client=self.customer,
            cargo_type="air_cargo",
            flow_type="lcl",
            status="accepted",
            item_number="OLD-ITEM",
            item_description="Old description",
            airline="Old Airline",
            awb_number="OLD-AWB",
            flight_date=timezone.now(),
            estimated_arrival=timezone.now(),
            commodity="Old commodity",
            created_by=self.user,
        )

        response = self.client.post(
            reverse("quote_convert_to_invoice", args=[quote.pk]),
            {
                "origin": "Guangzhou",
                "destination": "Entebbe",
                "ctns": "12",
                "no_of_packages": "12 cartons",
                "gross_weight": "245.50",
                "air_rate_basis": "package",
                "rate_per_kg": "18.00",
                "handling_fees": "25.00",
                "currency": "USD",
            },
        )

        self.assertEqual(response.status_code, 302)
        quote.refresh_from_db()
        loading = quote.loading
        self.assertEqual(quote.origin, "Guangzhou")
        self.assertEqual(quote.destination, "Entebbe")
        self.assertEqual(quote.ctns, 12)
        self.assertEqual(quote.no_of_packages, "")
        self.assertEqual(quote.gross_weight, Decimal("245.50"))
        self.assertEqual(loading.origin, "Guangzhou")
        self.assertEqual(loading.destination, "Entebbe")
        self.assertEqual(loading.ctns, 12)
        self.assertEqual(loading.no_of_packages, "")
        self.assertEqual(loading.get_cargo_unit_display(), "CTNs")
        self.assertEqual(loading.gross_weight, Decimal("245.50"))
        for value in (
            quote.item_number,
            quote.item_description,
            quote.airline,
            quote.awb_number,
            quote.commodity,
            loading.item_number,
            loading.item_description,
            loading.airline,
            loading.awb_number,
            loading.commodity,
        ):
            self.assertEqual(value, "")
        self.assertIsNone(quote.flight_date)
        self.assertIsNone(quote.estimated_arrival)
        self.assertIsNone(loading.flight_date)
        self.assertIsNone(loading.estimated_arrival)

        payment = Payment.objects.get(loading=loading)
        pdf_response = self.client.get(reverse("payment_invoice", args=[payment.pk]))
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")

    def test_paid_invoice_and_receipt_draw_their_respective_stamps(self):
        loading = Loading.objects.create(
            client=self.customer,
            cargo_type="freight_cargo",
            flow_type="lcl",
            loading_date=timezone.now(),
            origin="Mombasa",
            destination="Kampala",
            weight=Decimal("1.00"),
            created_by=self.user,
        )
        payment = Payment.objects.create(
            loading=loading,
            rate_per_cbm=Decimal("100.00"),
            amount_charged=Decimal("100.00"),
            amount_paid=0,
            balance=Decimal("100.00"),
            created_by=self.user,
        )

        with patch("logistics.views._draw_invoice_paid_stamp") as draw_invoice_stamp:
            response = self.client.get(reverse("payment_invoice", args=[payment.pk]))
            self.assertEqual(response.status_code, 200)
            draw_invoice_stamp.assert_not_called()

        first_transaction = PaymentTransaction.objects.create(
            payment=payment,
            amount=Decimal("40.00"),
            payment_method="cash",
            received_by="Amina N.",
            reference="BANK-REF-040",
            verification_status="approved",
            created_by=self.user,
        )
        payment.refresh_from_db()
        self.assertEqual(payment.balance, Decimal("60.00"))

        with patch(
            "logistics.views.PaymentVerificationStamp",
            wraps=PaymentVerificationStamp,
        ) as receipt_stamp:
            response = self.client.get(
                reverse("payment_receipt", args=[first_transaction.pk])
            )
            self.assertEqual(response.status_code, 200)
            self.assertFalse(receipt_stamp.call_args.kwargs["fully_paid"])
            self.assertEqual(
                receipt_stamp.call_args.kwargs["receipt_number"],
                first_transaction.receipt_number,
            )
            self.assertEqual(
                receipt_stamp.call_args.kwargs["invoice_number"],
                payment.invoice_number,
            )
            first_rotation = receipt_stamp.call_args.kwargs["rotation_degrees"]
            self.assertEqual(first_rotation, 1.5)

        with patch(
            "logistics.views.PaymentVerificationStamp",
            wraps=PaymentVerificationStamp,
        ) as receipt_stamp:
            self.client.get(reverse("payment_receipt", args=[first_transaction.pk]))
            self.assertEqual(
                receipt_stamp.call_args.kwargs["rotation_degrees"],
                first_rotation,
            )

        with patch("logistics.views._draw_invoice_paid_stamp") as draw_invoice_stamp:
            response = self.client.get(reverse("payment_invoice", args=[payment.pk]))
            self.assertEqual(response.status_code, 200)
            draw_invoice_stamp.assert_called()
            self.assertEqual(draw_invoice_stamp.call_args.args[2].pk, payment.pk)
            self.assertEqual(
                [item.pk for item in draw_invoice_stamp.call_args.args[3]],
                [first_transaction.pk],
            )

        second_transaction = PaymentTransaction.objects.create(
            payment=payment,
            amount=Decimal("70.00"),
            payment_method="cash",
            received_by="Amina N.",
            reference="BANK-REF-070",
            verification_status="approved",
            created_by=self.user,
        )
        payment.refresh_from_db()
        self.assertEqual(payment.amount_paid, Decimal("110.00"))
        self.assertEqual(payment.balance, Decimal("-10.00"))

        with patch("logistics.views._draw_invoice_paid_stamp") as draw_invoice_stamp:
            response = self.client.get(reverse("payment_invoice", args=[payment.pk]))
            self.assertEqual(response.status_code, 200)
            draw_invoice_stamp.assert_called()
            self.assertEqual(
                [item.pk for item in draw_invoice_stamp.call_args.args[3]],
                [first_transaction.pk, second_transaction.pk],
            )

        with patch(
            "logistics.views.PaymentVerificationStamp",
            wraps=PaymentVerificationStamp,
        ) as receipt_stamp:
            response = self.client.get(
                reverse("payment_receipt", args=[second_transaction.pk])
            )
            self.assertEqual(response.status_code, 200)
            self.assertTrue(receipt_stamp.call_args.kwargs["fully_paid"])
            self.assertEqual(
                receipt_stamp.call_args.kwargs["receipt_number"],
                second_transaction.receipt_number,
            )
            second_rotation = receipt_stamp.call_args.kwargs["rotation_degrees"]
            self.assertEqual(second_rotation, 1.5)
            self.assertEqual(second_rotation, first_rotation)

        pdf_response = self.client.get(reverse("payment_invoice", args=[payment.pk]))
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")

        receipt_response = self.client.get(
            reverse("payment_receipt", args=[second_transaction.pk])
        )
        self.assertEqual(receipt_response.status_code, 200)
        self.assertEqual(receipt_response["Content-Type"], "application/pdf")

    def test_lcl_invoice_metadata_card_includes_package_count(self):
        loading = Loading.objects.create(
            client=self.customer,
            cargo_type="freight_cargo",
            flow_type="lcl",
            loading_date=timezone.now(),
            origin="Mombasa",
            destination="Kampala",
            weight=Decimal("1.00"),
            no_of_packages="12 cartons",
            created_by=self.user,
        )
        payment = Payment.objects.create(
            loading=loading,
            rate_per_cbm=Decimal("100.00"),
            amount_charged=Decimal("100.00"),
            amount_paid=0,
            balance=Decimal("100.00"),
            created_by=self.user,
        )
        from logistics.views import Paragraph as ReportParagraph

        with patch(
            "logistics.views.Paragraph",
            wraps=ReportParagraph,
        ) as paragraph:
            response = self.client.get(reverse("payment_invoice", args=[payment.pk]))

        self.assertEqual(response.status_code, 200)
        invoice_metadata = next(
            call.args[0]
            for call in paragraph.call_args_list
            if "Amount Due (USD)" in call.args[0]
        )
        self.assertIn("No. Of Packages:</b> 12 cartons", invoice_metadata)

    def test_air_invoice_metadata_card_includes_package_count(self):
        loading = Loading.objects.create(
            client=self.customer,
            cargo_type="air_cargo",
            flow_type="lcl",
            loading_date=timezone.now(),
            origin="Guangzhou",
            destination="Entebbe",
            ctns=12,
            no_of_packages="12 cartons",
            gross_weight=Decimal("10.00"),
            rate_per_kg=Decimal("5.00"),
            created_by=self.user,
        )
        payment = Payment.objects.create(
            loading=loading,
            amount_charged=Decimal("50.00"),
            amount_paid=0,
            balance=Decimal("50.00"),
            created_by=self.user,
        )
        from logistics.views import Paragraph as ReportParagraph

        with patch(
            "logistics.views.Paragraph",
            wraps=ReportParagraph,
        ) as paragraph:
            response = self.client.get(reverse("payment_invoice", args=[payment.pk]))

        self.assertEqual(response.status_code, 200)
        invoice_metadata = next(
            call.args[0]
            for call in paragraph.call_args_list
            if "Amount Due (USD)" in call.args[0]
        )
        self.assertIn("No. Of Packages:</b> 12", invoice_metadata)

    def test_payment_receiver_is_required(self):
        form = PaymentTransactionForm(
            data={
                "amount": "100.00",
                "payment_date": "2026-08-28T10:30",
                "payment_method": "cash",
                "received_by": "",
                "reference": "CASH-100",
                "notes": "",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("received_by", form.errors)

    def test_quote_create_saves_mixed_fcl_rows_and_total(self):
        data = {
            "client": str(self.customer.pk),
            "cargo_type": "freight_cargo",
            "flow_type": "fcl",
            "port_of_loading": "Mombasa",
            "port_of_discharge": "Kampala",
            "origin": "Mombasa",
            "destination": "Kampala",
            "currency": "USD",
            "document_handling_fee": "50.00",
            "status": "draft",
            **self._container_management_data(),
        }

        response = self.client.post(reverse("quote_create"), data)

        self.assertEqual(response.status_code, 302)
        quote = Quote.objects.get()
        self.assertEqual(quote.container_lines.count(), 3)
        self.assertEqual(quote.amount_quoted, Decimal("3890.00"))
        self.assertEqual(quote.container_lines.first().total_amount, Decimal("1010.00"))
        self.assertEqual(quote.container_size, "20ft")
        self.assertNotIn(
            "dry", quote.container_lines.first().get_container_size_display().lower()
        )
        pdf_response = self.client.get(reverse("quote_pdf", args=[quote.pk]))
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")

    def test_quote_create_accepts_missing_container_numbers(self):
        container_data = self._container_management_data()
        for index in range(3):
            container_data[f"containers-{index}-container_numbers"] = ""
        data = {
            "client": str(self.customer.pk),
            "cargo_type": "freight_cargo",
            "flow_type": "fcl",
            "port_of_loading": "Mombasa",
            "port_of_discharge": "Kampala",
            "currency": "USD",
            "status": "draft",
            **container_data,
        }

        response = self.client.post(reverse("quote_create"), data)

        self.assertEqual(response.status_code, 302)
        quote = Quote.objects.get()
        self.assertEqual(quote.container_lines.count(), 3)
        self.assertFalse(quote.container_lines.exclude(container_numbers="").exists())

    def test_conversion_copies_mixed_fcl_rows_to_one_invoice(self):
        quote = Quote.objects.create(
            client=self.customer,
            cargo_type="freight_cargo",
            flow_type="fcl",
            origin="Mombasa",
            destination="Kampala",
            document_handling_fee=Decimal("50.00"),
            status="accepted",
            created_by=self.user,
        )
        conversion_data = {
            "currency": "USD",
            "port_of_loading": "Mombasa",
            "port_of_discharge": "Kampala",
            "document_handling_fee": "50.00",
            "pvoc_fee": "25.00",
            **self._container_management_data(),
        }

        response = self.client.post(
            reverse("quote_convert_to_invoice", args=[quote.pk]), conversion_data
        )

        self.assertEqual(response.status_code, 302)
        quote.refresh_from_db()
        payment = Payment.objects.get(loading=quote.loading)
        self.assertEqual(quote.port_of_loading, "Mombasa")
        self.assertEqual(quote.port_of_discharge, "Kampala")
        self.assertEqual(payment.loading.port_of_loading, "Mombasa")
        self.assertEqual(payment.loading.port_of_discharge, "Kampala")
        self.assertEqual(payment.loading.container_lines.count(), 3)
        self.assertEqual(payment.amount_charged, Decimal("3890.00"))
        self.assertEqual(payment.pvoc_total, Decimal("40.00"))
        self.assertEqual(
            payment.loading.container_lines.first().total_amount,
            Decimal("1010.00"),
        )
        self.assertEqual(
            payment.loading.container_lines.last().container_size, "40ft_hc"
        )
        pdf_response = self.client.get(reverse("payment_invoice", args=[payment.pk]))
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")

    def test_loading_create_can_save_mixed_fcl_and_create_one_invoice(self):
        data = {
            "client": str(self.customer.pk),
            "cargo_type": "freight_cargo",
            "flow_type": "fcl",
            "port_of_loading": "Mombasa",
            "port_of_discharge": "Kampala",
            "loading_date": timezone.now().strftime("%Y-%m-%dT%H:%M"),
            "origin": "Mombasa",
            "destination": "Kampala",
            "currency": "USD",
            "create_invoice": "1",
            **self._container_management_data(),
        }

        response = self.client.post(reverse("loading_create"), data)

        self.assertEqual(response.status_code, 302)
        loading = Loading.objects.get()
        self.assertEqual(loading.container_lines.count(), 3)
        self.assertEqual(loading.fcl_container_count, 3)
        self.assertEqual(loading.fcl_freight_total, Decimal("3800.00"))
        payment = Payment.objects.get(loading=loading)
        self.assertEqual(payment.amount_charged, Decimal("3840.00"))
        self.assertEqual(payment.pvoc_total, Decimal("40.00"))
        self.assertEqual(response.url, reverse("payment_detail", args=[payment.pk]))

    def test_saved_mixed_fcl_can_be_invoiced_without_single_rate(self):
        loading = Loading.objects.create(
            client=self.customer,
            cargo_type="freight_cargo",
            flow_type="fcl",
            loading_date=timezone.now(),
            origin="Mombasa",
            destination="Kampala",
            created_by=self.user,
        )
        loading.container_lines.create(
            quantity=2,
            container_size="20ft",
            rate_per_container=Decimal("1000.00"),
            container_numbers="MSCU001, MSCU002",
        )
        loading.container_lines.create(
            quantity=1,
            container_size="40ft_hc",
            rate_per_container=Decimal("1800.00"),
            container_numbers="MSCU003",
        )

        response = self.client.post(
            reverse("payment_create_with_loading", args=[loading.pk]),
            {
                "loading": str(loading.pk),
                "document_handling_fee": "50.00",
                "pvoc_fee": "25.00",
            },
        )

        self.assertEqual(response.status_code, 302)
        payment = Payment.objects.get(loading=loading)
        self.assertEqual(payment.amount_charged, Decimal("3925.00"))
