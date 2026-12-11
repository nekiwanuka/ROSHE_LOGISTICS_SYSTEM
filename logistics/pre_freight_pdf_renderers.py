# Frozen renderers from 64ec90d, before LFC/HFC changes. Do not modernize these layouts.
from . import views as _views
globals().update({name: value for name, value in vars(_views).items() if not name.startswith('__')})

def payment_invoice(request, pk):
    payment = get_object_or_404(
        Payment.objects.select_related("loading__client").prefetch_related(
            "loading__container_lines"
        ),
        pk=pk,
    )
    preview_param = (request.GET.get("preview") or "").strip().lower()
    preview = preview_param in {"1", "true", "yes", "y"}
    buffer = BytesIO()
    loading = payment.loading
    client = loading.client
    is_air_cargo = getattr(loading, "cargo_type", None) == "air_cargo"

    issue_date = payment.created_at if payment.created_at else timezone.now()
    due_date = issue_date + timedelta(days=7)
    amount_due = payment.balance
    fee = (
        loading.handling_fees if is_air_cargo else payment.document_handling_fee
    ) or 0
    pvoc_total = Decimal("0") if is_air_cargo else payment.pvoc_total
    currency = loading.currency or "USD"

    primary = colors.HexColor("#003366")
    accent = colors.HexColor("#f2cb3f")

    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    normal.fontName = "Helvetica"
    normal.fontSize = 9
    normal.leading = 12

    heading = styles["Heading4"]
    heading.fontName = "Helvetica-Bold"
    heading.fontSize = 10
    heading.leading = 12
    heading.textColor = primary

    small = styles["BodyText"]
    small.fontName = "Helvetica"
    small.fontSize = 8
    small.leading = 10

    table_text = normal.clone("InvoiceTableText")
    table_text.fontSize = 8.5
    table_text.leading = 10.5
    table_text.wordWrap = "CJK"

    table_number = table_text.clone("InvoiceTableNumber")
    table_number.alignment = TA_RIGHT

    def table_cell(value, style=table_text):
        return Paragraph(escape(str(value)), style)

    def table_markup(markup, style=table_text):
        return Paragraph(markup, style)

    def draw_header(canvas_obj, doc):
        width, height = A4
        left = doc.leftMargin
        right = width - doc.rightMargin
        top = height - doc.topMargin + 95

        # Logo with blue background (only behind the logo)
        _draw_svg_logo_in_box(
            canvas_obj=canvas_obj, left=left, top=top, primary=primary
        )

        # Company block
        company_x = left + 60
        canvas_obj.setFillColor(colors.black)
        canvas_obj.setFont("Helvetica-Bold", 12)
        canvas_obj.drawString(company_x, top, "ROSHE LOGISTICS")
        canvas_obj.setFont("Helvetica", 8.5)
        canvas_obj.setFillColor(colors.black)
        canvas_obj.drawString(
            company_x,
            top - 12,
            "Plot 13 Mukwano Courts, Buganda Road · Floor 2 · Rooms 201–202",
        )
        canvas_obj.drawString(
            company_x,
            top - 24,
            "+256 788 239000 · +86 134 1613 7544 · info@roshegroup.com",
        )
        canvas_obj.drawString(company_x, top - 36, "www.roshegroup.com")

        # Keep the invoice label on its own row below the company contact block.
        label_text = (
            f"AIR CARGO INVOICE {payment.invoice_number}"
            if is_air_cargo
            else f"OCEAN FREIGHT INVOICE {payment.invoice_number}"
        )
        canvas_obj.setFont("Helvetica-Bold", 11)
        label_w = canvas_obj.stringWidth(label_text, "Helvetica-Bold", 11) + 16
        label_h = 20
        label_x = right - label_w
        label_y = top - 55
        canvas_obj.setFillColor(accent)
        canvas_obj.roundRect(
            label_x, label_y - label_h + 4, label_w, label_h, 4, fill=1, stroke=0
        )
        canvas_obj.setFillColor(colors.black)
        canvas_obj.drawString(label_x + 8, label_y - 10, label_text)

        # Accent separator line
        canvas_obj.setStrokeColor(accent)
        canvas_obj.setLineWidth(2)
        canvas_obj.line(left, top - 82, right, top - 82)

    def draw_footer(canvas_obj, doc):
        _draw_brand_footer(canvas_obj, doc, primary=primary, accent=accent)

    def draw_page(canvas_obj, doc):
        draw_header(canvas_obj, doc)
        draw_footer(canvas_obj, doc)

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=150,
        bottomMargin=45,
        title=f"{'Air Cargo Invoice' if is_air_cargo else 'Ocean Freight Invoice'} {payment.invoice_number}",
    )

    bill_to_lines = [
        "<b>BILL TO</b>",
        *([escape(client.company_name)] if client.company_name else []),
        escape(client.name),
        f"Phone: {client.phone}",
    ]
    if client.email:
        bill_to_lines.append(f"Email: {client.email}")
    if client.address:
        bill_to_lines.append(client.address)
    bill_to = Paragraph("<br/>".join(bill_to_lines), normal)

    invoice_meta_lines = [
        f"<b>{'Air Cargo Invoice No' if is_air_cargo else 'Ocean Freight Invoice No'}:</b> {payment.invoice_number}",
        f"<b>Invoice Date:</b> {issue_date.strftime('%Y-%m-%d')}",
        f"<b>Payment Due:</b> {due_date.strftime('%Y-%m-%d')}",
        f"<b>Payment Terms:</b> {loading.payment_terms or '100% Before Delivery'}",
        f"<b>Currency:</b> {currency}",
        f"<b>Amount Due ({currency}):</b> {amount_due:,.2f}",
    ]
    if is_air_cargo or loading.flow_type == "lcl":
        invoice_meta_lines.insert(
            4,
            f"<b>No. Of Packages:</b> {escape(_packages_display(loading))}",
        )
    invoice_meta = Paragraph("<br/>".join(invoice_meta_lines), normal)

    flow = getattr(loading, "flow_type", None)
    container_lines = list(loading.container_lines.all()) if flow == "fcl" else []

    def display_date(value):
        return value.strftime("%Y-%m-%d") if value else ""

    if is_air_cargo:
        cargo_detail_rows = [
            ["AIR CARGO DETAILS", "", "", ""],
            [
                "Origin",
                _display(loading.origin),
                "Destination",
                _display(loading.destination),
            ],
            [
                "No. Of Packages",
                _packages_display(loading),
                "Gross Weight",
                (
                    f"{loading.gross_weight:.2f} KGS"
                    if loading.gross_weight is not None
                    else "—"
                ),
            ],
        ]
        cargo_detail_spans = [("SPAN", (0, 0), (-1, 0))]
        cargo_detail_col_widths = [
            doc.width * 0.18,
            doc.width * 0.32,
            doc.width * 0.18,
            doc.width * 0.32,
        ]
        cargo_detail_label_columns = [0, 2]
    else:
        cargo_detail_rows = [
            ["FREIGHT DETAILS", "", "", ""],
            [
                "Loading Date",
                _fmt_date(loading.loading_date),
                "ETA (Estimated)",
                _fmt_date(loading.eta),
            ],
            [
                "Cargo Type",
                _display(loading.commodity),
                "No. Of Packages" if flow == "lcl" else "Total Containers",
                (
                    _display(loading.no_of_packages)
                    if flow == "lcl"
                    else loading.fcl_container_count or 1
                ),
            ],
        ]
        cargo_detail_spans = [
            ("SPAN", (0, 0), (-1, 0)),
        ]
        cargo_detail_col_widths = [
            doc.width * 0.16,
            doc.width * 0.34,
            doc.width * 0.16,
            doc.width * 0.34,
        ]
        cargo_detail_label_columns = [0, 2]

    cargo_detail_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), primary),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#C9D3DD")),
        ("INNERGRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#D9E1E8")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        *cargo_detail_spans,
    ]
    for label_column in cargo_detail_label_columns:
        cargo_detail_styles.extend(
            [
                (
                    "BACKGROUND",
                    (label_column, 1),
                    (label_column, -1),
                    colors.HexColor("#F7F7F7"),
                ),
                ("FONTNAME", (label_column, 1), (label_column, -1), "Helvetica-Bold"),
            ]
        )

    cargo_details_table = Table(
        cargo_detail_rows,
        colWidths=cargo_detail_col_widths,
        hAlign="LEFT",
        cornerRadii=(3, 3, 3, 3),
    )
    cargo_details_table.setStyle(TableStyle(cargo_detail_styles))

    card_style = TableStyle(
        [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#C9D3DD")),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]
    )
    bill_to_card = Table(
        [[bill_to]],
        colWidths=[doc.width * 0.47],
        rowHeights=[110],
        cornerRadii=(6, 6, 6, 6),
    )
    bill_to_card.setStyle(card_style)
    invoice_meta_card = Table(
        [[invoice_meta]],
        colWidths=[doc.width * 0.47],
        rowHeights=[110],
        cornerRadii=(6, 6, 6, 6),
    )
    invoice_meta_card.setStyle(card_style)
    info_table = Table(
        [[bill_to_card, "", invoice_meta_card]],
        colWidths=[doc.width * 0.47, doc.width * 0.06, doc.width * 0.47],
        hAlign="LEFT",
    )
    info_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )

    freight_route_table = None
    if not is_air_cargo:
        freight_route_table = Table(
            [
                ["POL", "Destination"],
                [
                    _display(loading.port_of_loading),
                    _display(loading.port_of_discharge),
                ],
            ],
            colWidths=[doc.width * 0.5, doc.width * 0.5],
            hAlign="LEFT",
            cornerRadii=(3, 3, 3, 3),
        )
        freight_route_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF0F4")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#C9D3DD")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#D9E1E8")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )

    if is_air_cargo:
        qty_label = (
            _fmt_number(loading.air_rate_quantity, decimals=2)
            if loading.air_rate_quantity is not None
            else "—"
        )
        rate_label = (
            f"{loading.rate_per_kg:,.2f}" if loading.rate_per_kg is not None else "—"
        )
        freight_amount = (
            (loading.air_rate_quantity * loading.rate_per_kg)
            if (
                loading.air_rate_quantity is not None
                and loading.rate_per_kg is not None
            )
            else None
        )
    elif flow == "lcl":
        qty_label = f"{loading.weight:.2f}" if loading.weight is not None else "—"
        rate_label = (
            f"{payment.rate_per_cbm:,.2f}" if payment.rate_per_cbm is not None else "—"
        )
        freight_amount = (
            (loading.weight * payment.rate_per_cbm)
            if (loading.weight is not None and payment.rate_per_cbm is not None)
            else None
        )
    else:
        qty_label = "1"
        rate_label = (
            f"{payment.rate_per_container:,.2f}"
            if payment.rate_per_container is not None
            else "—"
        )
        freight_amount = (
            payment.rate_per_container
            if payment.rate_per_container is not None
            else None
        )

    freight_amount_label = (
        f"{freight_amount:,.2f}" if freight_amount is not None else "—"
    )

    if is_air_cargo:
        freight_item_cell = table_markup("<b>Air Cargo Freight Charges</b>")
        unit_label = loading.air_rate_unit_label
    else:
        freight_item_cell = table_cell("Ocean Freight Charges")
        unit_label = "Container" if flow == "fcl" else "CBM"

    is_fcl_invoice = flow == "fcl" and not is_air_cargo
    if is_fcl_invoice:
        items = [
            [
                "ITEM NO.",
                "CONTAINER NO",
                "CONTAINER TYPE",
                "RATE PER CONTAINER",
                "PVOC",
                "AMOUNT",
            ]
        ]
        item_number = 1
        invoice_container_lines = container_lines or [None]
        for line in invoice_container_lines:
            quantity = line.quantity if line else 1
            container_numbers = (
                [
                    part.strip()
                    for part in line.container_numbers.split(",")
                    if part.strip()
                ]
                if line and line.container_numbers
                else []
            )
            container_type = (
                line.get_container_size_display()
                if line
                else loading.get_container_size_display() or "—"
            )
            rate = line.rate_per_container if line else payment.rate_per_container
            pvoc = (
                (line.pvoc_per_container or Decimal("0"))
                if line
                else (payment.pvoc_fee or Decimal("0"))
            )
            for container_index in range(quantity):
                container_number = (
                    container_numbers[container_index]
                    if container_index < len(container_numbers)
                    else "TBC"
                )
                items.append(
                    [
                        table_cell(item_number),
                        table_cell(container_number),
                        table_cell(container_type),
                        table_cell(
                            f"{rate:,.2f}" if rate is not None else "—", table_number
                        ),
                        table_cell(
                            f"{pvoc:,.2f}",
                            table_number,
                        ),
                        table_cell(
                            (f"{rate + pvoc:,.2f}" if rate is not None else "—"),
                            table_number,
                        ),
                    ]
                )
                item_number += 1
    else:
        items = [["Description", "Qty", "Unit", "Rate", "Amount"]]
        items.append(
            [
                freight_item_cell,
                table_cell(qty_label, table_number),
                table_cell(unit_label),
                table_cell(rate_label, table_number),
                table_cell(freight_amount_label, table_number),
            ]
        )
    if fee and fee > 0 and not is_fcl_invoice:
        items.append(
            [
                table_cell(
                    "Handling Fees" if is_air_cargo else "Document & Handling Fees"
                ),
                "",
                "",
                "",
                table_cell(f"{fee:,.2f}", table_number),
            ]
        )
        fee_row_index = len(items) - 1
    else:
        fee_row_index = None
    if pvoc_total and pvoc_total > 0 and not is_fcl_invoice:
        items.append(
            [
                table_cell("PVOC"),
                "",
                "",
                "",
                table_cell(f"{pvoc_total:,.2f}", table_number),
            ]
        )
        pvoc_row_index = len(items) - 1
    else:
        pvoc_row_index = None

    item_col_widths = (
        [
            doc.width * 0.09,
            doc.width * 0.20,
            doc.width * 0.18,
            doc.width * 0.20,
            doc.width * 0.15,
            doc.width * 0.18,
        ]
        if is_fcl_invoice
        else [
            doc.width * 0.40,
            doc.width * 0.13,
            doc.width * 0.13,
            doc.width * 0.16,
            doc.width * 0.18,
        ]
    )
    items_table = Table(
        items,
        colWidths=item_col_widths,
        hAlign="LEFT",
        cornerRadii=(3, 3, 3, 3),
    )
    item_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF0F4")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (0, 1), (0, -1), "CENTER"),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#C9D3DD")),
        ("INNERGRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#D9E1E8")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    for row_index in (fee_row_index, pvoc_row_index):
        if row_index is not None:
            item_styles.append(("SPAN", (0, row_index), (3, row_index)))
    items_table.setStyle(TableStyle(item_styles))

    total_amount = payment.amount_charged
    if is_fcl_invoice:
        total_rows = []
        if fee and fee > 0:
            total_rows.append(
                ["", "", "", "", "Document & Handling Fees", f"{fee:,.2f}"]
            )
        total_rows.extend(
            [
                ["", "", "", "", "Total", f"{total_amount:,.2f}"],
                [
                    "",
                    "",
                    "",
                    "",
                    f"Amount Due ({currency})",
                    f"{amount_due:,.2f}",
                ],
            ]
        )
        totals_table = Table(
            total_rows,
            colWidths=item_col_widths,
            hAlign="LEFT",
            cornerRadii=(3, 3, 3, 3),
        )
        total_label_column = 4
    else:
        totals_table = Table(
            [
                ["", "", "", "Total", f"{total_amount:,.2f}"],
                ["", "", "", f"Amount Due ({currency})", f"{amount_due:,.2f}"],
            ],
            colWidths=item_col_widths,
            hAlign="LEFT",
            cornerRadii=(3, 3, 3, 3),
        )
        total_label_column = 3
    totals_table.setStyle(
        TableStyle(
            [
                (
                    "FONTNAME",
                    (total_label_column, 0),
                    (total_label_column, -1),
                    "Helvetica-Bold",
                ),
                ("ALIGN", (total_label_column, 0), (-1, -1), "RIGHT"),
                ("LINEABOVE", (total_label_column, 0), (-1, 0), 0.7, colors.black),
                ("LINEBELOW", (total_label_column, -1), (-1, -1), 0.7, colors.black),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )

    payment_information = Paragraph(
        "<font color='#003366'><b>UGX Account:</b></font><br/>"
        "<b>Bank:</b> Equity Bank<br/>"
        "<b>Account Name:</b> Roshe Group Limited<br/>"
        "<b>Account Number:</b> 1042202034704<br/><br/>"
        "<font color='#003366'><b>USD Account:</b></font><br/>"
        "<b>Bank:</b> Equity Bank<br/>"
        "<b>Account Name:</b> Roshe Group Limited<br/>"
        "<b>Account Number:</b> 1042202234713",
        small,
    )
    invoice_terms = Paragraph(
        "<br/>".join(
            [
                "&bull; Payment is due by the stated due date.",
                "&bull; Quote the invoice number when making payment.",
                "&bull; Services will be delivered according to the agreed project terms.",
                "&bull; Additional work outside the agreed scope will be quoted separately.",
                "&bull; Retain this invoice as proof of transaction.",
            ]
        ),
        small,
    )
    payment_and_terms_table = Table(
        [
            [
                Paragraph("Payment Information", heading),
                Paragraph("Notes &amp; Terms", heading),
            ],
            [payment_information, invoice_terms],
        ],
        colWidths=[doc.width * 0.5, doc.width * 0.5],
        hAlign="LEFT",
        cornerRadii=(6, 6, 6, 6),
    )
    payment_and_terms_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F5F9")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#C9D3DD")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D9E1E8")),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#C9D3DD")),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )

    story = [info_table, Spacer(1, 8)]
    if is_air_cargo:
        story.extend([cargo_details_table, Spacer(1, 7)])
    elif freight_route_table:
        story.extend([freight_route_table, Spacer(1, 7)])
    freight_heading_label = None
    if is_air_cargo:
        freight_heading_label = "AIR CARGO FREIGHT DETAILS"
    elif is_fcl_invoice:
        freight_heading_label = "FCL FREIGHT DETAILS"
    elif flow == "lcl":
        freight_heading_label = "LCL FREIGHT DETAILS"
    if freight_heading_label:
        freight_heading_table = Table(
            [[freight_heading_label]],
            colWidths=[doc.width],
            hAlign="LEFT",
            cornerRadii=(3, 3, 3, 3),
        )
        freight_heading_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), primary),
                    ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.extend([freight_heading_table, Spacer(1, 4)])
    story.extend(
        [
            items_table,
            Spacer(1, 6),
            totals_table,
            Spacer(1, 10),
            payment_and_terms_table,
        ]
    )

    # Header + branded footer on all pages
    doc.build(
        story,
        onFirstPage=draw_page,
        onLaterPages=draw_page,
        canvasmaker=_paid_invoice_canvasmaker(payment, doc),
    )

    buffer.seek(0)
    response = HttpResponse(buffer.read(), content_type="application/pdf")
    disposition = "inline" if preview else "attachment"
    client_id = getattr(client, "client_id", None) or "NOCLIENT"
    response["Content-Disposition"] = (
        f'{disposition}; filename="{client_id}_INV_{payment.invoice_number}.pdf"'
    )
    return response


def payment_receipt(request, transaction_id):
    transaction = get_object_or_404(
        PaymentTransaction.objects.select_related(
            "payment__loading__client", "created_by", "verified_by"
        ).prefetch_related("payment__loading__container_lines"),
        pk=transaction_id,
    )
    preview_param = (request.GET.get("preview") or "").strip().lower()
    preview = preview_param in {"1", "true", "yes", "y"}
    payment = transaction.payment
    if getattr(transaction, "is_voided", False):
        messages.error(request, "This receipt has been voided.")
        return redirect("payment_detail", pk=payment.pk)
    if transaction.verification_status != "approved":
        messages.error(request, "This payment has not been verified yet.")
        return redirect("payment_detail", pk=payment.pk)
    paid_up_to = (
        payment.transactions.filter(
            pk__lte=transaction.pk, verification_status="approved", is_voided=False
        ).aggregate(total=Sum("amount"))["total"]
        or transaction.amount
    )
    balance_after = payment.amount_charged - paid_up_to

    buffer = BytesIO()
    loading = payment.loading
    client = loading.client

    primary = colors.HexColor("#003366")
    accent = colors.HexColor("#f2cb3f")

    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    normal.fontName = "Helvetica"
    normal.fontSize = 9
    normal.leading = 12

    heading = styles["Heading4"]
    heading.fontName = "Helvetica-Bold"
    heading.fontSize = 10
    heading.leading = 12
    heading.textColor = primary

    small = styles["BodyText"]
    small.fontName = "Helvetica"
    small.fontSize = 8
    small.leading = 10

    section_label = small.clone("ReceiptSectionLabel")
    section_label.fontName = "Helvetica-Bold"
    section_label.fontSize = 7.5
    section_label.textColor = primary

    detail_text = normal.clone("ReceiptDetailText")
    detail_text.fontSize = 8.5
    detail_text.leading = 11

    def draw_header(canvas_obj, doc):
        width, height = A4
        left = doc.leftMargin
        right = width - doc.rightMargin
        top = height - doc.topMargin + 95

        # Logo with blue background (only behind the logo)
        _draw_svg_logo_in_box(
            canvas_obj=canvas_obj, left=left, top=top, primary=primary
        )

        # Company block
        company_x = left + 60
        canvas_obj.setFillColor(colors.black)
        canvas_obj.setFont("Helvetica-Bold", 12)
        canvas_obj.drawString(company_x, top, "ROSHE LOGISTICS")
        canvas_obj.setFont("Helvetica", 8.5)
        canvas_obj.drawString(
            company_x,
            top - 12,
            "Plot 13 Mukwano Courts, Buganda Road · Floor 2 · Rooms 201–202",
        )
        canvas_obj.drawString(
            company_x,
            top - 24,
            "+256 788 239000 · +86 134 1613 7544 · info@roshegroup.com",
        )
        canvas_obj.drawString(company_x, top - 36, "www.roshegroup.com")

        canvas_obj.setFillColor(primary)
        canvas_obj.setFont("Helvetica-Bold", 15)
        canvas_obj.drawRightString(right, top - 4, "PAYMENT RECEIPT")
        canvas_obj.setFont("Helvetica-Bold", 9)
        canvas_obj.drawRightString(right, top - 19, transaction.receipt_number)
        canvas_obj.setFont("Helvetica", 7.5)
        canvas_obj.setFillColor(colors.HexColor("#536475"))
        canvas_obj.drawRightString(right, top - 32, "OFFICIAL PAYMENT RECORD")

        canvas_obj.setStrokeColor(accent)
        canvas_obj.setLineWidth(2)
        canvas_obj.line(left, top - 52, right, top - 52)

    def draw_footer(canvas_obj, doc):
        _draw_brand_footer(canvas_obj, doc, primary=primary, accent=accent)

    def draw_page(canvas_obj, doc):
        draw_header(canvas_obj, doc)
        draw_footer(canvas_obj, doc)

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=150,
        bottomMargin=55,
        title=f"Payment Receipt {transaction.receipt_number}",
    )

    received_from = Paragraph(
        "<br/>".join(
            [
                *([escape(client.company_name)] if client.company_name else []),
                f"<b>{escape(client.name)}</b>",
                f"Phone: {escape(client.phone or '—')}",
            ]
        ),
        detail_text,
    )

    is_air_cargo = getattr(loading, "cargo_type", None) == "air_cargo"
    payment_lines = [
        f"Invoice: <b>{payment.invoice_number}</b>",
        f"Date: {transaction.payment_date.strftime('%Y-%m-%d %H:%M')}",
        f"Method: {transaction.get_payment_method_display()}",
    ]
    if is_air_cargo or getattr(loading, "flow_type", None) == "lcl":
        payment_lines.append(
            f"No. Of Packages: <b>{escape(_packages_display(loading))}</b>"
        )
    if transaction.reference:
        payment_lines.append(f"Reference: {transaction.reference}")
    payment_details = Paragraph("<br/>".join(payment_lines), detail_text)

    top_table = Table(
        [
            [
                Paragraph("RECEIVED FROM", section_label),
                Paragraph("PAYMENT DETAILS", section_label),
            ],
            [received_from, payment_details],
        ],
        colWidths=[doc.width * 0.55, doc.width * 0.45],
        hAlign="LEFT",
    )
    top_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#D5DEE6")),
                ("LINEBEFORE", (1, 0), (1, -1), 0.6, colors.HexColor("#D5DEE6")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
                ("TOPPADDING", (0, 1), (-1, 1), 2),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 9),
            ]
        )
    )

    flow = getattr(loading, "flow_type", None)
    fee = (
        loading.handling_fees if is_air_cargo else payment.document_handling_fee
    ) or Decimal("0")
    invoice_charge_rows = []
    if is_air_cargo:
        quantity = loading.air_rate_quantity
        rate = loading.rate_per_kg
        if quantity is not None and rate is not None:
            invoice_charge_rows.append(("Air Cargo Freight Charges", quantity * rate))
    elif flow == "fcl":
        container_lines = list(loading.container_lines.all())
        if container_lines:
            for line in container_lines:
                container_numbers = [
                    part.strip()
                    for part in line.container_numbers.split(",")
                    if part.strip()
                ]
                for index in range(line.quantity):
                    container_number = (
                        container_numbers[index]
                        if index < len(container_numbers)
                        else "TBC"
                    )
                    invoice_charge_rows.append(
                        (
                            f"Ocean Freight - {container_number} ({line.get_container_size_display()})",
                            line.rate_per_container
                            + (line.pvoc_per_container or Decimal("0")),
                        )
                    )
        elif payment.rate_per_container is not None:
            invoice_charge_rows.append(
                (
                    "Ocean Freight Charges",
                    payment.rate_per_container + (payment.pvoc_fee or Decimal("0")),
                )
            )
    elif loading.weight is not None and payment.rate_per_cbm is not None:
        invoice_charge_rows.append(
            ("Ocean Freight Charges", loading.weight * payment.rate_per_cbm)
        )

    if fee > 0:
        invoice_charge_rows.append(
            (
                "Handling Fees" if is_air_cargo else "Document & Handling Fees",
                fee,
            )
        )
    if not is_air_cargo and flow != "fcl":
        pvoc_total = payment.pvoc_total
        if pvoc_total > 0:
            invoice_charge_rows.append(("PVOC", pvoc_total))
    if not invoice_charge_rows:
        invoice_charge_rows.append(("Invoice Charges", payment.amount_charged))

    charge_table_rows = [
        ["PAYMENT APPLIES TO", f"INVOICE AMOUNT ({loading.currency or 'USD'})"],
        *[
            [Paragraph(escape(description), detail_text), f"{amount:,.2f}"]
            for description, amount in invoice_charge_rows
        ],
        ["Invoice Total", f"{payment.amount_charged:,.2f}"],
    ]
    charge_table = Table(
        charge_table_rows,
        colWidths=[doc.width * 0.68, doc.width * 0.32],
        hAlign="LEFT",
    )
    charge_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF0F4")),
                ("TEXTCOLOR", (0, 0), (-1, 0), primary),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#D5DEE6")),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#D5DEE6")),
                ("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.HexColor("#D5DEE6")),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F8FAFC")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )

    summary_rows = [
        ["PAYMENT SUMMARY", f"AMOUNT ({loading.currency or 'USD'})"],
        ["Amount Paid (this receipt)", f"{transaction.amount:,.2f}"],
        ["Paid Up To", f"{paid_up_to:,.2f}"],
        ["Outstanding After Payment", f"{max(balance_after, Decimal('0')):,.2f}"],
    ]
    if balance_after < 0:
        summary_rows.append(["Change", f"{-balance_after:,.2f}"])
    summary_table = Table(
        summary_rows,
        colWidths=[doc.width * 0.65, doc.width * 0.35],
        hAlign="LEFT",
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), primary),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#C9D3DD")),
                ("LINEBELOW", (0, 1), (-1, -2), 0.4, colors.HexColor("#E1E7EC")),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F8FAFC")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )

    verification_note = "Verified"
    if transaction.verified_by:
        verification_note = (
            f"Verified by {transaction.verified_by.username} on "
            f"{transaction.verified_at.strftime('%Y-%m-%d %H:%M') if transaction.verified_at else '—'}"
        )

    verification_details = [
        Paragraph("PAYMENT VERIFIED", section_label),
        Spacer(1, 6),
        Paragraph(verification_note, small),
        Spacer(1, 7),
        Paragraph(
            f"Payment received by <b>{escape(transaction.received_by or transaction.created_by.get_full_name() or transaction.created_by.username)}</b>",
            small,
        ),
        Spacer(1, 3),
        Paragraph(
            f"Receipt issued {transaction.payment_date.strftime('%Y-%m-%d %H:%M')}",
            small,
        ),
    ]
    stamp_width = 36 * mm
    stamp_height = 36 * mm
    stamp = PaymentVerificationStamp(
        receipt_number=transaction.receipt_number,
        invoice_number=payment.invoice_number,
        payment_date=timezone.localtime(transaction.payment_date),
        fully_paid=balance_after <= 0,
        logo_path=finders.find("images/roshe_logo.svg"),
        diameter=stamp_height,
        width=stamp_width,
        height=stamp_height,
        rotation_degrees=1.5,
        horizontal_offset=50,
    )
    verification_content = verification_details + [Spacer(1, -24), stamp]
    verification_section = Table(
        [[verification_content]],
        colWidths=[235],
        hAlign="LEFT",
    )
    verification_section.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )

    story = [
        top_table,
        Spacer(1, 12),
        charge_table,
        Spacer(1, 12),
        summary_table,
        Spacer(1, 7),
        verification_section,
    ]

    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    buffer.seek(0)
    response = HttpResponse(buffer.read(), content_type="application/pdf")
    disposition = "inline" if preview else "attachment"
    client_id = getattr(client, "client_id", None) or "NOCLIENT"
    receipt_digits = _numeric_part(
        transaction.receipt_number, default=f"{transaction.pk:05d}"
    )
    response["Content-Disposition"] = (
        f'{disposition}; filename="{client_id}_RCT_{receipt_digits}.pdf"'
    )
    return response


def quote_pdf(request, quote_id):
    quote = get_object_or_404(
        Quote.objects.select_related("client").prefetch_related("container_lines"),
        pk=quote_id,
    )
    client = quote.client
    client_id = getattr(client, "client_id", None) or "NOCLIENT"
    preview = request.GET.get("preview") == "1"
    quote_no = _quote_number(quote)

    primary = colors.HexColor("#003366")
    accent = colors.HexColor("#f2cb3f")

    styles = getSampleStyleSheet()
    normal = styles["BodyText"]
    normal.fontName = "Helvetica"
    normal.fontSize = 9
    normal.leading = 12

    heading = styles["Heading4"]
    heading.fontName = "Helvetica-Bold"
    heading.fontSize = 10
    heading.leading = 12
    heading.textColor = primary

    small = styles["BodyText"]
    small.fontName = "Helvetica"
    small.fontSize = 8
    small.leading = 10

    def draw_header(canvas_obj, doc):
        width, height = A4
        left = doc.leftMargin
        right = width - doc.rightMargin
        top = height - doc.topMargin + 95

        logo_box = 44
        canvas_obj.setFillColor(primary)
        canvas_obj.rect(left, top - logo_box + 8, logo_box, logo_box, fill=1, stroke=0)

        logo_path = finders.find("images/roshe_logo.svg")
        if logo_path:
            try:
                from svglib.svglib import svg2rlg
                from reportlab.graphics import renderPDF

                drawing = svg2rlg(logo_path)
                desired_h = 34
                if drawing and drawing.height:
                    scale = desired_h / float(drawing.height)
                    drawing.scale(scale, scale)
                    renderPDF.draw(drawing, canvas_obj, left + 5, top - desired_h + 10)
            except Exception:
                pass

        company_x = left + 60
        canvas_obj.setFillColor(colors.black)
        canvas_obj.setFont("Helvetica-Bold", 12)
        canvas_obj.drawString(company_x, top, "ROSHE LOGISTICS")
        canvas_obj.setFont("Helvetica", 8.5)
        canvas_obj.drawString(
            company_x,
            top - 12,
            "Plot 13 Mukwano Courts, Buganda Road · Floor 2 · Rooms 201–202",
        )
        canvas_obj.drawString(
            company_x,
            top - 24,
            "+256 788 239000 · +86 134 1613 7544 · info@roshegroup.com",
        )
        canvas_obj.drawString(company_x, top - 36, "www.roshegroup.com")

        label_text = (
            f"AIR CARGO QUOTATION {quote_no}"
            if quote.cargo_type == "air_cargo"
            else f"FREIGHT QUOTATION {quote_no}"
        )
        canvas_obj.setFont("Helvetica-Bold", 11)
        label_w = canvas_obj.stringWidth(label_text, "Helvetica-Bold", 11) + 16
        label_h = 20
        label_x = right - label_w
        label_y = top - 55
        canvas_obj.setFillColor(accent)
        canvas_obj.roundRect(
            label_x, label_y - label_h + 4, label_w, label_h, 4, fill=1, stroke=0
        )
        canvas_obj.setFillColor(colors.black)
        canvas_obj.drawString(label_x + 8, label_y - 10, label_text)

        canvas_obj.setStrokeColor(accent)
        canvas_obj.setLineWidth(2)
        canvas_obj.line(left, top - 82, right, top - 82)

    def draw_page(canvas_obj, doc):
        draw_header(canvas_obj, doc)
        _draw_brand_footer(canvas_obj, doc, primary=primary, accent=accent)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=150,
        bottomMargin=55,
        title=f"{'Air Cargo' if quote.cargo_type == 'air_cargo' else 'Freight'} Quotation {quote_no}",
    )

    bill_to_lines = [
        "<b>BILL TO</b>",
        *([escape(client.company_name)] if client and client.company_name else []),
        escape(client.name) if client else "—",
        f"Client ID: {client_id}",
    ]
    if client and client.phone:
        bill_to_lines.append(f"Phone: {client.phone}")
    if client and client.email:
        bill_to_lines.append(f"Email: {client.email}")
    if client and client.address:
        bill_to_lines.append(client.address)
    bill_to = Paragraph("<br/>".join(bill_to_lines), normal)

    meta_lines = [
        f"<b>Quotation No:</b> {quote_no}",
        f"<b>Status:</b> {quote.get_status_display()}",
        f"<b>Date:</b> {_fmt_dt(quote.created_at) or '—'}",
        f"<b>Cargo Type:</b> {quote.get_cargo_type_display()}",
        f"<b>Payment Terms:</b> {quote.payment_terms or '100% Before Shipment'}",
        f"<b>Currency:</b> {quote.currency or 'USD'}",
    ]
    meta = Paragraph("<br/>".join(meta_lines), normal)

    info_table = Table(
        [[bill_to, meta]],
        colWidths=[doc.width * 0.55, doc.width * 0.45],
        hAlign="LEFT",
        cornerRadii=(6, 6, 6, 6),
    )
    info_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.black),
                ("INNERGRID", (0, 0), (-1, -1), 0.7, colors.black),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )

    if quote.cargo_type == "air_cargo":
        shipment_rows = [
            ["AIR CARGO DETAILS", "", "", ""],
            [
                "Origin",
                _display(quote.origin),
                "Destination",
                _display(quote.destination),
            ],
            [
                "No. Of Packages",
                _packages_display(quote),
                "Gross Weight",
                (
                    f"{quote.gross_weight:.2f} KGS"
                    if quote.gross_weight is not None
                    else "—"
                ),
            ],
        ]
    if quote.cargo_type == "air_cargo":
        shipment_table = Table(
            shipment_rows,
            colWidths=[
                doc.width * 0.18,
                doc.width * 0.32,
                doc.width * 0.18,
                doc.width * 0.32,
            ],
            hAlign="LEFT",
            cornerRadii=(3, 3, 3, 3),
        )
        shipment_styles = [
            ("SPAN", (0, 0), (-1, 0)),
            ("BACKGROUND", (0, 0), (-1, 0), primary),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 1), (2, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#C9D3DD")),
            ("INNERGRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#D9E1E8")),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        shipment_table.setStyle(TableStyle(shipment_styles))
    else:
        freight_heading = (
            "FCL FREIGHT DETAILS" if quote.flow_type == "fcl" else "SHIPMENT DETAILS"
        )
        shipment_rows = [
            [freight_heading, ""],
            ["POL", "Destination"],
            [
                _display(quote.port_of_loading),
                _display(quote.port_of_discharge),
            ],
        ] + (
            [["No. Of Packages", _display(quote.no_of_packages)]]
            if quote.flow_type == "lcl"
            else []
        )
        shipment_table = Table(
            shipment_rows,
            colWidths=[doc.width * 0.5, doc.width * 0.5],
            hAlign="LEFT",
            cornerRadii=(3, 3, 3, 3),
        )
        shipment_table.setStyle(
            TableStyle(
                [
                    ("SPAN", (0, 0), (-1, 0)),
                    ("BACKGROUND", (0, 0), (-1, 0), primary),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#EAF0F4")),
                    ("FONTNAME", (0, 0), (-1, 1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#C9D3DD")),
                    ("INNERGRID", (0, 1), (-1, -1), 0.7, colors.HexColor("#D9E1E8")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )

    is_air_cargo = quote.cargo_type == "air_cargo"
    fee = (
        quote.handling_fees if is_air_cargo else quote.document_handling_fee
    ) or Decimal("0")
    if is_air_cargo:
        qty_label = (
            _fmt_number(quote.air_rate_quantity, decimals=2)
            if quote.air_rate_quantity is not None
            else "—"
        )
        rate_label = (
            _fmt_number(quote.rate_per_kg, decimals=2)
            if quote.rate_per_kg is not None
            else "—"
        )
        freight_amount = (
            (quote.air_rate_quantity * quote.rate_per_kg)
            if (quote.air_rate_quantity is not None and quote.rate_per_kg is not None)
            else None
        )
        unit_label = quote.air_rate_unit_label
    elif quote.flow_type == "lcl":
        qty_label = _fmt_number(quote.cbm, decimals=2) if quote.cbm is not None else "—"
        rate_label = (
            _fmt_number(quote.rate_per_cbm, decimals=2)
            if quote.rate_per_cbm is not None
            else "—"
        )
        freight_amount = (
            (quote.cbm * quote.rate_per_cbm)
            if (quote.cbm is not None and quote.rate_per_cbm is not None)
            else None
        )
        unit_label = "CBM"
    else:
        container_lines = list(quote.container_lines.all())
        qty_label = str(sum(line.quantity for line in container_lines) or 1)
        rate_label = (
            _fmt_number(quote.rate_per_container, decimals=2)
            if quote.rate_per_container is not None
            else "—"
        )
        freight_amount = quote.fcl_freight_total
        if freight_amount is None:
            freight_amount = quote.rate_per_container
        unit_label = "Container"

    freight_amount_label = (
        _fmt_number(freight_amount, decimals=2) if freight_amount is not None else "—"
    )
    route = f"{quote.origin or '—'} to {quote.destination or '—'}"
    charge_label = "AIR CARGO" if is_air_cargo else "FREIGHT CHARGE"
    description_lines = [f"<b>{charge_label}</b>"]
    if quote.item_description and not is_air_cargo:
        description_lines.append(
            f"Description of Items: {escape(quote.item_description)}"
        )
    freight_item = Paragraph("<br/>".join(description_lines), normal)

    is_fcl_quote = quote.flow_type == "fcl" and not is_air_cargo
    if is_fcl_quote:
        items = [
            [
                "ITEM NO.",
                "CONTAINER NO",
                "CONTAINER TYPE",
                "RATE PER CONTAINER",
                "PVOC",
                "AMOUNT",
            ]
        ]
        item_number = 1
        for line in container_lines:
            container_numbers = [
                number.strip()
                for number in line.container_numbers.split(",")
                if number.strip()
            ]
            for container_index in range(line.quantity):
                container_number = (
                    container_numbers[container_index]
                    if container_index < len(container_numbers)
                    else "—"
                )
                items.append(
                    [
                        str(item_number),
                        container_number,
                        line.get_container_size_display(),
                        _fmt_number(line.rate_per_container, decimals=2),
                        _fmt_number(line.pvoc_per_container, decimals=2),
                        _fmt_number(
                            line.rate_per_container
                            + (line.pvoc_per_container or Decimal("0")),
                            decimals=2,
                        ),
                    ]
                )
                item_number += 1
    else:
        items = [["NO.", "DESCRIPTION", "QTY", "UNIT", "RATE", "AMOUNT"]]
        charge_rows = [
            [freight_item, qty_label, unit_label, rate_label, freight_amount_label]
        ]
        if fee and fee > 0:
            fee_label = "HANDLING FEES" if is_air_cargo else "DOCUMENTS FEE"
            charge_rows.append([fee_label, "", "", "", _fmt_number(fee, decimals=2)])
        for index, (detail, qty, unit, rate, amount) in enumerate(charge_rows, start=1):
            items.append([str(index), detail, qty, unit, rate, amount])

    quote_item_col_widths = (
        [
            doc.width * 0.09,
            doc.width * 0.20,
            doc.width * 0.18,
            doc.width * 0.20,
            doc.width * 0.15,
            doc.width * 0.18,
        ]
        if is_fcl_quote
        else [
            doc.width * 0.08,
            doc.width * 0.40,
            doc.width * 0.12,
            doc.width * 0.12,
            doc.width * 0.13,
            doc.width * 0.15,
        ]
    )

    items_table = Table(
        items,
        colWidths=quote_item_col_widths,
        hAlign="LEFT",
        cornerRadii=(3, 3, 3, 3),
    )
    quote_item_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF0F4")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (0, 1), (0, -1), "CENTER"),
        ("ALIGN", (3 if is_fcl_quote else 4, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#C9D3DD")),
        ("INNERGRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#D9E1E8")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    if fee and fee > 0 and not is_fcl_quote:
        quote_item_styles.append(("SPAN", (1, len(items) - 1), (4, len(items) - 1)))
    items_table.setStyle(TableStyle(quote_item_styles))

    if is_fcl_quote:
        totals_table = Table(
            [
                [
                    "",
                    "",
                    "",
                    "",
                    f"Grand Total ({quote.currency or 'USD'})",
                    _fmt_number(quote.amount_quoted, decimals=2),
                ]
            ],
            colWidths=quote_item_col_widths,
            hAlign="LEFT",
            cornerRadii=(3, 3, 3, 3),
        )
        totals_table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (4, 0), (5, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (4, 0), (5, 0), 8),
                    ("ALIGN", (4, 0), (5, 0), "RIGHT"),
                    ("LINEABOVE", (4, 0), (5, 0), 0.7, colors.HexColor("#C9D3DD")),
                    ("LINEBELOW", (4, 0), (5, 0), 0.7, colors.HexColor("#C9D3DD")),
                    ("LINEBEFORE", (4, 0), (4, 0), 0.7, colors.HexColor("#C9D3DD")),
                    ("LINEBEFORE", (5, 0), (5, 0), 0.7, colors.HexColor("#D9E1E8")),
                    ("LINEAFTER", (5, 0), (5, 0), 0.7, colors.HexColor("#C9D3DD")),
                    ("LEFTPADDING", (4, 0), (5, 0), 4),
                    ("RIGHTPADDING", (4, 0), (5, 0), 6),
                    ("TOPPADDING", (4, 0), (5, 0), 5),
                    ("BOTTOMPADDING", (4, 0), (5, 0), 5),
                ]
            )
        )
    else:
        totals_table = Table(
            [
                [
                    f"Grand Total ({quote.currency or 'USD'})",
                    "",
                    "",
                    "",
                    "",
                    _fmt_number(quote.amount_quoted, decimals=2),
                ]
            ],
            colWidths=quote_item_col_widths,
            hAlign="LEFT",
            cornerRadii=(3, 3, 3, 3),
        )
        totals_table.setStyle(
            TableStyle(
                [
                    ("SPAN", (0, 0), (4, 0)),
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                    ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                    ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#C9D3DD")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#D9E1E8")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )

    notes = [
        Paragraph("<b>Notes / Terms</b>", heading),
        Paragraph("1. Quotation valid for 7 days from date of issue.", small),
        Paragraph("2. Prices may change due to carrier / customs adjustments.", small),
        Paragraph("3. Thank you for choosing ROSHE LOGISTICS.", small),
    ]

    story = [
        info_table,
        Spacer(1, 8),
    ]
    story.extend([shipment_table, Spacer(1, 7)])
    story.extend(
        [
            items_table,
            Spacer(1, 0 if is_fcl_quote else 6),
            totals_table,
            Spacer(1, 10),
            *notes,
        ]
    )

    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)

    buffer.seek(0)
    response = HttpResponse(buffer.read(), content_type="application/pdf")
    disposition = "inline" if preview else "attachment"
    response["Content-Disposition"] = (
        f'{disposition}; filename="{client_id}_QTN_{quote.pk:05d}.pdf"'
    )
    return response
