import calendar

from odoo import fields, models, api
from datetime import timedelta, datetime, date
from dateutil.relativedelta import relativedelta
from xlsxwriter.utility import xl_range
from xlsxwriter.utility import xl_rowcol_to_cell
import calendar
from odoo.tools.misc import DEFAULT_SERVER_DATE_FORMAT
from odoo.exceptions import RedirectWarning, UserError, ValidationError

class XfSoaReportXlsx(models.AbstractModel):
	_name = 'report.xingfloor_custom.xf_soa_report_xlsx'
	_description = 'Xingfloor SOA Report Xlsx'
	_inherit = 'report.report_xlsx.abstract'


	def generate_xlsx_report(self, workbook, data, wizards):
		def _one_line(text):
			if not text:
				return ''
			# buang newline dan rapatkan spasi
			return ' '.join(text.split())

		wizard = wizards[0]
		partners = wizard.partner_ids
		company = wizard.company_id

		# ===== Formats =====
		title = workbook.add_format({'bold': True, 'font_size': 11, 'align': 'center', 'valign': 'vcenter'})
		sub_title = workbook.add_format({'bold': True, 'font_size': 9, 'align': 'center', 'valign': 'vcenter'})
		left_txt = workbook.add_format({'align': 'left', 'font_size': 8})
		right_txt = workbook.add_format({'align': 'right', 'font_size': 8})
		center_txt = workbook.add_format({'align': 'center', 'font_size': 8})

		bold_9_left = workbook.add_format({'bold': True, 'align': 'left', 'font_size': 9})
		bold_9_right = workbook.add_format({'bold': True, 'align': 'right', 'font_size': 9})

		box_hdr = workbook.add_format({'align': 'center', 'font_size': 8})   # no border, no bold
		box_val = workbook.add_format({'align': 'center', 'font_size': 8})

		table_hdr = workbook.add_format({'bold': True, 'align': 'center', 'top': 1, 'bottom': 1, 'font_size': 8})
		sgd_hdr = workbook.add_format({'align': 'center', 'bottom': 1, 'font_size': 8})

		cell = workbook.add_format({'align': 'left', 'valign': 'vcenter', 'font_size': 8, 'text_wrap': True})
		cell_num = workbook.add_format({'align': 'right', 'valign': 'vcenter', 'font_size': 8, 'num_format': '#,##0.00'})
		cell_bottom = workbook.add_format({'align': 'left', 'valign': 'vcenter', 'font_size': 8, 'bottom': 1, 'text_wrap': True})
		cell_bottom_num = workbook.add_format({'align': 'right', 'valign': 'vcenter', 'font_size': 8, 'bottom': 1, 'num_format': '#,##0.00'})

		total_text_fmt = workbook.add_format({'align': 'left', 'font_size': 8})
		total_amount_fmt = workbook.add_format({'bold': True, 'align': 'right', 'font_size': 8, 'num_format': '#,##0.00'})

		aging_hdr = workbook.add_format({'align': 'center', 'border': 1, 'font_size': 8})   # no bold
		aging_val = workbook.add_format({'align': 'center', 'border': 1, 'num_format': '#,##0.00', 'font_size': 8})

		note_left = workbook.add_format({'align': 'left', 'font_size': 8})

		for partner in partners:
			sheet_name = partner.name[:31].replace('/', '_').replace('\\', '_')
			sheet = workbook.add_worksheet(sheet_name)
			sheet.set_default_row(14)

			# Column widths
			sheet.set_column('A:A', 11)
			sheet.set_column('B:B', 18)
			sheet.set_column('C:C', 65)
			sheet.set_column('D:D', 13)
			sheet.set_column('E:E', 13)
			sheet.set_column('F:F', 15)

			row = 0

			# ===== Company Header =====
			sheet.set_row(row, 20)
			sheet.merge_range(row, 0, row, 5, "XING TEK FLOORING PTE LTD", title)
			row += 1
			# Company GST / UEN
			company_reg = company.company_registry or ""  # Company Registration / GST
			if company_reg:
				sheet.merge_range(row, 0, row, 5, company_reg, center_txt)
				row += 1

			# Company address (split jadi 2 baris)
			addr_line1 = ""
			addr_line2 = ""

			if company.street:
				addr_line1 = company.street

			if company.street2:
				addr_line2 = company.street2

			city_zip = ""
			if company.city:
				city_zip += company.city
			if company.zip:
				if city_zip:
					city_zip += " "
				city_zip += company.zip

			if addr_line1:
				sheet.merge_range(row, 0, row, 5, addr_line1, center_txt)
				row += 1

			if addr_line2:
				sheet.merge_range(row, 0, row, 5, addr_line2, center_txt)
				row += 1

			# Phone / Fax line
			phone_line = ""
			if company.phone:
				phone_line = f"Tel No. : {company.phone}"

			if phone_line:
				sheet.merge_range(row, 0, row, 5, phone_line, center_txt)
				row += 2
			else:
				row += 1

			# ===== Customer + Title =====
			sheet.merge_range(row, 0, row, 2, partner.name or "", bold_9_left)
			sheet.merge_range(row, 3, row, 5, "STATEMENT OF ACCOUNT", bold_9_right)
			row += 1

			# Street line 1
			if partner.street:
				sheet.merge_range(row, 0, row, 2, partner.street, left_txt)
				row += 1

			# Street line 2 (unit / tower / etc)
			if partner.street2:
				sheet.merge_range(row, 0, row, 2, partner.street2, left_txt)
				row += 1

			# City + ZIP
			city_line = ""
			if partner.city:
				city_line += partner.city
			if partner.zip:
				if city_line:
					city_line += " "
				city_line += partner.zip

			if city_line:
				sheet.merge_range(row, 0, row, 2, city_line, left_txt)
				row += 1

			row += 1


			# ===== Term / Month / Date (no border, no bold) =====
			term = partner.property_payment_term_id.name or ""
			month = wizard.end_date.strftime("%b %Y") if wizard.end_date else ""
			date_printed = wizard.date.strftime("%d/%m/%Y") if wizard.date else ""

			sheet.write(row, 3, "TERM", box_hdr)
			sheet.write(row, 4, "MONTH", box_hdr)
			sheet.write(row, 5, "DATE", box_hdr)
			row += 1
			sheet.write(row, 3, term, box_val)
			sheet.write(row, 4, month, box_val)
			sheet.write(row, 5, date_printed, box_val)
			row += 2

			# ===== Table Header =====
			sheet.write(row, 0, "DATE", table_hdr)
			sheet.write(row, 1, "REF NO.", table_hdr)
			sheet.write(row, 2, "DESCRIPTION", table_hdr)
			sheet.write(row, 3, "DEBIT", table_hdr)
			sheet.write(row, 4, "CREDIT", table_hdr)
			sheet.write(row, 5, "BALANCE", table_hdr)
			row += 1
			sheet.write(row, 3, "SGD", sgd_hdr)
			sheet.write(row, 4, "SGD", sgd_hdr)
			sheet.write(row, 5, "SGD", sgd_hdr)
			row += 1

			# ===== Lines =====
			lines_dict = wizard._get_lines(partner)
			values = lines_dict.get("value", [])
			total_rows = len(values)

			for i, line in enumerate(values):
				fmt_txt = cell_bottom if i == total_rows - 1 else cell
				fmt_num = cell_bottom_num if i == total_rows - 1 else cell_num

				sheet.write(row, 0, line['date'] or "", fmt_txt)
				sheet.write(row, 1, line['ref_no'] or "", fmt_txt)
				
				desc = _one_line(line.get('description'))

				move = None
				memo = ""

				if line.get('move_id'):
					move = self.env['account.move'].browse(line.get('move_id'))

				if not move and line.get('payment_id'):
					pay = self.env['account.payment'].browse(line.get('payment_id'))
					memo = pay.ref or ""

				if move and move.payment_id:
					memo = move.payment_id.ref or ""

				if memo:
					desc = f"{desc} # {memo}"

				sheet.write(row, 2, desc, fmt_txt)

				if line['debit'] > 0:
					sheet.write(row, 3, line['debit'], fmt_num)
				else:
					sheet.write(row, 3, "-", fmt_txt)

				if line['credit'] > 0:
					sheet.write(row, 4, line['credit'], fmt_num)
				else:
					sheet.write(row, 4, "-", fmt_txt)

				sheet.write(row, 5, line['balance'] or 0.0, fmt_num)
				row += 1

			row += 1

			# ===== Total row (no bold on text, align like description) =====
			total_balance = lines_dict.get("total_balance") or 0.0
			total_text = wizard._get_total_balance_string(total_balance)

			sheet.write(row, 0, "SINGAPORE DOLLAR :", left_txt)
			sheet.merge_range(row, 1, row, 4, total_text, left_txt)
			sheet.write(row, 5, total_balance, total_amount_fmt)
			row += 2

			# ===== Aging (no bold, centered, normal width) =====
			aging = [
				("> 150 DAYS", lines_dict.get('more_than_150_days') or 0.0),
				("121 - 150 DAYS", lines_dict.get('121_to_150_days') or 0.0),
				("91 - 120 DAYS", lines_dict.get('91_to_120_days') or 0.0),
				("61 - 90 DAYS", lines_dict.get('61_to_90_days') or 0.0),
				("31 - 60 DAYS", lines_dict.get('31_to_60_days') or 0.0),
				("CURRENT", lines_dict.get('current') or 0.0),
			]

			start_col = 0
			for i, (label_txt, _) in enumerate(aging):
				sheet.write(row, start_col + i, label_txt, aging_hdr)
			row += 1

			for i, (_, amount) in enumerate(aging):
				sheet.write(row, start_col + i, amount, aging_val)
			row += 2

			# ===== Notes (2 lines, manual split) =====
			sheet.merge_range(
				row, 0, row, 5,
				"We shall be grateful if you will let us have payment as soon as possible.",
				note_left
			)
			row += 1
			sheet.merge_range(
				row, 0, row, 5,
				"Any discrepancy in this statement please inform us in writing within 10 days.",
				note_left
			)
			row += 1
