from odoo import models

class XFSOAReportXlsx(models.AbstractModel):
    _name = 'report.xingfloor_custom.xf_soa_report_xlsx'
    _inherit = 'report.report_xlsx.abstract'

    def generate_xlsx_report(self, workbook, data, wizards):
        wizard = wizards[0]
        partners = wizard.partner_ids
        company = wizard.company_id

        title = workbook.add_format({
            'bold': True,
            'font_size': 11,
            'align': 'center',
            'valign': 'vcenter',
        })

        sub_title = workbook.add_format({
            'bold': True,
            'font_size': 9,
            'align': 'center',
            'valign': 'vcenter',
        })

        top_bottom_border_center = workbook.add_format({
            'align': 'center',
            'valign': 'vcenter',
            'top': 1,
            'bottom': 1,
            'font_size': 8,
        })

        top_bottom_border_left = workbook.add_format({
            'bold': True,
            'align': 'left',
            'valign': 'vcenter',
            'top': 1,
            'bottom': 1,
            'font_size': 8,
        })

        header = workbook.add_format({
            'bold': True,
            'align': 'center',
            'valign': 'vcenter',
            'font_size': 8,
            'top': 1,
            'bottom': 1,
        })

        cell_center_no_border = workbook.add_format({
            'align': 'center',
            'valign': 'vcenter',
            'font_size': 8,
        })

        cell_center_bottom_border = workbook.add_format({
            'align': 'center',
            'valign': 'vcenter',
            'font_size': 8,
            'bottom': 1,
        })

        bold_left = workbook.add_format({
            'bold': True,
            'align': 'left',
            'valign': 'vcenter',
            'font_size': 8,
        })

        bold_right = workbook.add_format({
            'bold': True,
            'align': 'right',
            'valign': 'vcenter',
            'font_size': 8,
            'num_format': '#,##0.00',
        })

        for partner in partners:
            sheet_name = partner.name[:31].replace('/', '_').replace('\\', '_')
            sheet = workbook.add_worksheet(sheet_name)
            sheet.set_default_row(14)

            sheet.set_column('A:A', 12)
            sheet.set_column('B:B', 17)
            sheet.set_column('C:C', 55)
            sheet.set_column('D:D', 15)
            sheet.set_column('E:E', 15)
            sheet.set_column('F:F', 18)

            row = 0

            sheet.set_row(row, 22)
            sheet.merge_range(row, 0, row, 5, "XING TEK FLOORING PTE LTD", title)
            row += 1

            start_date = wizard.start_date.strftime("%d/%m/%Y") if wizard.start_date else ""
            end_date = wizard.end_date.strftime("%d/%m/%Y") if wizard.end_date else ""
            report_title = f"SOA - {partner.name} (Period : {start_date} - {end_date})"
            sheet.set_row(row, 20)
            sheet.merge_range(row, 0, row, 5, report_title, sub_title)
            row += 2

            term = partner.property_payment_term_id.name or ""
            month = wizard.end_date.strftime("%b %Y")
            date_printed = wizard.date.strftime("%d/%m/%Y")

            sheet.write(row, 0, "Term", top_bottom_border_left)
            sheet.write(row, 1, term, top_bottom_border_center)
            sheet.write(row, 2, "Month", top_bottom_border_left)
            sheet.write(row, 3, month, top_bottom_border_center)
            sheet.write(row, 4, "Date", top_bottom_border_left)
            sheet.write(row, 5, date_printed, top_bottom_border_center)
            row += 2

            headers = ["Date", "Ref No.", "Description", "Debit", "Credit", "Balance"]
            sheet.set_row(row, 16)
            for col, h in enumerate(headers):
                sheet.write(row, col, h, header)
            row += 1

            lines_dict = wizard._get_lines(partner)
            values = lines_dict.get("value", [])
            total_rows = len(values)

            for i, line in enumerate(values):
                sheet.set_row(row, 15)
                fmt = cell_center_bottom_border if i == total_rows - 1 else cell_center_no_border

                sheet.write(row, 0, line['date'], fmt)
                sheet.write(row, 1, line['ref_no'], fmt)
                sheet.write(row, 2, line['description'], fmt)
                sheet.write(row, 3, line['debit'] if line['debit'] > 0 else "", fmt)
                sheet.write(row, 4, line['credit'] if line['credit'] > 0 else "", fmt)
                sheet.write(row, 5, line['balance'], fmt)
                row += 1

            row += 1

            total_balance = lines_dict.get("total_balance") or 0
            total_text = wizard._get_total_balance_string(total_balance)
            sheet.merge_range(row, 0, row, 4, f"Singapore Dollar: {total_text}", bold_left)
            sheet.write(row, 5, total_balance, bold_right)
            row += 3

            aging = [
                ("> 150 Days", lines_dict.get('more_than_150_days')),
                ("121 - 150 Days", lines_dict.get('121_to_150_days')),
                ("91 - 120 Days", lines_dict.get('91_to_120_days')),
                ("61 - 90 Days", lines_dict.get('61_to_90_days')),
                ("31 - 60 Days", lines_dict.get('31_to_60_days')),
                ("Current", lines_dict.get('current')),
            ]

            # Right-aligned header format
            aging_header = workbook.add_format({
                'align': 'right',
                'valign': 'vcenter',
                'top': 1,
                'bottom': 1,
                'font_size': 8,
            })

            # Right-aligned number format (with bottom border)
            aging_value = workbook.add_format({
                'align': 'right',
                'valign': 'vcenter',
                'bottom': 1,
                'font_size': 8,
                'num_format': '#,##0.00',
            })

            # Write aging labels (top row)
            start_col = 0
            sheet.set_row(row, 18)
            for i, (label_txt, _) in enumerate(aging):
                sheet.write(row, start_col + i, label_txt, aging_header)
            row += 1

            # Write aging values (bottom row)
            sheet.set_row(row, 18)
            for i, (_, amount) in enumerate(aging):
                sheet.write(row, start_col + i, amount or 0.00, aging_value)
            row += 2

            if company.xf_soa_note:
                note = company.xf_soa_note.replace("\n", " ")
                sheet.merge_range(row, 0, row, 5, note, cell_center_no_border)
                row += 1
