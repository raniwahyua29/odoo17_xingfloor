import calendar

from odoo import fields, models, api
from datetime import timedelta, datetime, date
from dateutil.relativedelta import relativedelta
from xlsxwriter.utility import xl_range
from xlsxwriter.utility import xl_rowcol_to_cell
import calendar
from odoo.tools.misc import DEFAULT_SERVER_DATE_FORMAT
from odoo.exceptions import RedirectWarning, UserError, ValidationError

class XfAgingReportXlsx(models.AbstractModel):
	_name = 'report.xingfloor_custom.xf_aging_report_xlsx'
	_description = 'Xinfloor Aging Report Xlsx'
	_inherit = 'report.report_xlsx.abstract'


	def generate_xlsx_report(self, workbook, data, wizard):
		for obj in wizard:
			numbering = 0
			sheet = workbook.add_worksheet('Aging Report')
			sheet.set_landscape()
			link = 0

			sheet.set_row(0, 25)
			sheet.set_row(1, 25)
			sheet.set_row(4, 20)
			sheet.set_row(3, 35)
			sheet.set_column('A:A', 11)
			sheet.set_column('B:B', 15)
			sheet.set_column('C:C', 20)
			sheet.set_column('D:D', 11)
			sheet.set_column('E:E', 15)
			sheet.set_column('F:F', 15)
			sheet.set_column('G:G', 15)
			sheet.set_column('H:H', 15)
			sheet.set_column('I:I', 15)
			sheet.set_column('J:J', 11)
			sheet.set_column('K:K', 11)

			title1 = workbook.add_format()
			title1.set_bold()
			# title1.set_border(1)
			title1.set_align('center')
			title1.set_align('vcenter')
			title1.set_text_wrap()
			title1.set_font_size(10)
			title2 = workbook.add_format({'fg_color':'#95003a', 'font_color': '#FFFFFF','font_name': 'Montserrat Medium'})
			title2.set_font_size(10)
			title2.set_align('left')
			title2.set_align('vcenter')
			title2.set_text_wrap()
			title2.set_align('Arial')
			title2.set_bold()
			title3 = workbook.add_format()
			title3.set_bold()
			title3.set_border(1)
			title3.set_align('left')
			title3.set_align('vcenter')
			title3.set_text_wrap()
			title3.set_font_size(10)
			title4 = workbook.add_format()
			title4.set_bold()
			title4.set_align('center')
			title4.set_align('vcenter')
			title4.set_text_wrap()
			title4.set_font_size(8)
			title4.set_top(1)
			title4.set_bottom(1)
			title_blue = workbook.add_format({'fg_color': '#b4c6e7'})
			title_blue.set_bold()
			title_blue.set_border(1)
			title_blue.set_align('center')
			title_blue.set_align('vcenter')
			title_blue.set_text_wrap()
			title_blue.set_font_size(10)
			title_pink = workbook.add_format({'fg_color': '#FFB6C1'})
			title_pink.set_bold()
			title_pink.set_border(1)
			title_pink.set_align('center')
			title_pink.set_align('vcenter')
			title_pink.set_text_wrap()
			title_pink.set_font_size(10)
			content1 = workbook.add_format()
			# content1.set_border(1)
			content1.set_align('center')
			content1.set_align('vcenter')
			content1.set_text_wrap()
			content1.set_font_size(8)
			content2 = workbook.add_format()
			content2.set_border(1)
			content2.set_align('left')
			content2.set_align('vcenter')
			content2.set_text_wrap()
			content2.set_font_size(8)
			content3 = workbook.add_format()
			# content3.set_border(1)
			content3.set_align('right')
			content3.set_align('vcenter')
			content3.set_text_wrap()
			content3.set_font_size(8)
			content3_red = workbook.add_format()
			# content3.set_border(1)
			content3_red.set_align('right')
			content3_red.set_align('vcenter')
			content3_red.set_text_wrap()
			content3_red.set_font_size(8)
			content3_red.set_font_color('red')
			content3_orange = workbook.add_format()
			# content3.set_border(1)
			content3_orange.set_align('right')
			content3_orange.set_align('vcenter')
			content3_orange.set_text_wrap()
			content3_orange.set_font_size(8)
			content3_orange.set_font_color('blue')
			content_red = workbook.add_format()
			content_red.set_align('center')
			content_red.set_align('vcenter')
			content_red.set_text_wrap()
			content_red.set_font_size(8)
			content_red.set_font_color('red')
			content_orange = workbook.add_format()
			content_orange.set_align('center')
			content_orange.set_align('vcenter')
			content_orange.set_text_wrap()
			content_orange.set_font_size(8)
			content_orange.set_font_color('blue')
			content_blue = workbook.add_format({'fg_color': '#b4c6e7'})
			content_blue.set_border(1)
			content_blue.set_align('center')
			content_blue.set_align('vcenter')
			content_blue.set_text_wrap()
			content_blue.set_font_size(8)
			content_yellow = workbook.add_format({'fg_color': '#FFB6C1'})
			content_yellow.set_border(1)
			content_yellow.set_align('center')
			content_yellow.set_align('vcenter')
			content_yellow.set_text_wrap()
			content_yellow.set_font_size(8)
			table_currency_idr = workbook.add_format({'align': 'right','border':1, 'font_size':8, 'valign': 'vcenter','font_color': 'black'})
			table_currency_idr.set_num_format('_-"Rp"* #,##0_-;-"Rp"* #,##0_-;_-"Rp"* "-"_-;_-@')

			period_from = wizard.start_date.strftime('%d/%m/%Y')
			period_to = wizard.end_date.strftime('%d/%m/%Y')

			month_txt = f'Period: {period_from} - {period_to}'

			x = 0
			y = 0

			details = ''
			company = self.env.company
			if company and company.xf_aging_report_xlsx_details and company.xf_soa_report_xlsx_details:
				details = f"{company.xf_aging_report_xlsx_details} (Period: {month_txt})"
				sheet.merge_range('A2:K2', company.xf_soa_report_xlsx_details, title1)
				sheet.merge_range('A1:K1', details, title1)
			else:
				details = f"Aging Report (Period: {month_txt})"
				sheet.merge_range('A1:K1', 'XING TEK FLOORING PTE LTD', title1)
				sheet.merge_range('A2:K2', details, title1)


			x = 0
			y += 3
			
			# write to cell
			sheet.write(y, x, 'Date', title4)
			x += 1
			sheet.write(y, x, 'Bill No', title4)
			x += 1
			sheet.write(y, x, 'Jobsite Address', title4)
			x += 1
			sheet.write(y, x, 'Due Date', title4)
			x += 1
			sheet.write(y, x, 'Agent', title4)
			x += 1
			sheet.write(y, x, 'Net Figure', title4)
			x += 1
			sheet.write(y, x, 'C/N', title4)
			x += 1
			sheet.write(y, x, 'Current Payment', title4)
			x += 1
			sheet.write(y, x, 'Outstanding Payment', title4)
			x += 1
			sheet.write(y, x, 'Payment Terms', title4)
			x += 1
			sheet.write(y, x, 'Expiry Date', title4)
			x += 1

			x = 0
			y = 4

			for inv in obj.invoice_ids:
				numbering += 1
				
				company = self.env.company
				today_date = datetime.today()
				expiry_days = (today_date.date() - inv.invoice_date).days
				is_due = False
				if inv.invoice_date_due and today_date and inv.invoice_date_due < today_date.date():
					expiry_days_from_duedate = (today_date.date() - inv.invoice_date).days
					if company and expiry_days_from_duedate > company.xf_aging_range_due_date:
						is_due = True

				if int(expiry_days) < int(company.xf_aging_range_due_date):
					#Date
					invoice_date = inv.invoice_date
					if invoice_date:
						invoice_date = invoice_date.strftime('%d/%m/%Y')
					sheet.write(y, x, invoice_date or '', content1)
					x += 1

					#Bill No
					sheet.write(y, x, inv.name or '', content1)
					x += 1

					#Jobsite Address
					sheet.write(y, x, inv.jobsite_address or '', content1)
					x += 1

					#Due Date
					invoice_date_due = inv.invoice_date_due
					if invoice_date_due:
						invoice_date_due = invoice_date_due.strftime('%d/%m/%Y')
					sheet.write(y, x, invoice_date_due or '', content1)
					x += 1

					#Agent
					sheet.write(y, x, inv.partner_id.name or '', content1)
					x += 1

					#Net Fugure
					sheet.write(y, x, inv.amount_total_signed or '', content3)
					x += 1

					#C/N
					credit_notes = self.env['account.move'].sudo().search([
						('state','=','posted'),
						('partner_id','=',inv.partner_id.id),
						('move_type','=','out_refund'),
					])
					cn_amount = 0
					for cn in credit_notes:
						if cn.invoice_payments_widget:
							widget = cn.invoice_payments_widget
							content = widget['content'] if 'content' in widget else False
							for ct in content:
								if ct.get('amount') and ct.get('move_id') and ct['move_id'] == inv.id:
									cn_amount += ct['amount']
							else:
								pass
						else:
							pass

					sheet.write(y, x, cn_amount or '0', content3)
					x += 1

					#Current Payment
					payments = self.env['account.payment'].sudo().search([
						('state','=','posted'),
						('partner_id','=',inv.partner_id.id),
						('move_id','=',inv.id),
					])
					current_payment = 0
					for pay in payments:
						if inv.id in pay.reconciled_invoice_ids.ids:
							current_payment += pay.amount
					sheet.write(y, x, current_payment or '0', content3)
					x += 1

					#Outstanding Payment
					sheet.write(y, x, inv.amount_residual_signed or '0', content3)
					x += 1

					#Payment Terms
					sheet.write(y, x, inv.invoice_payment_term_id.name or '', content1)
					x += 1

					#Expiry Date
					sheet.write(y, x, expiry_days or '0', content1)
					x += 1
				else:
					company = self.env.company
					expiry_content = content_red
					expiry3_content = content3_red
					if expiry_days and company.xf_aging_range_due_date and company.xf_aging_range_due_date_2 and expiry_days >= company.xf_aging_range_due_date and expiry_days < company.xf_aging_range_due_date_2:
						expiry_content = content_orange
						expiry3_content = content3_orange

					#Date
					invoice_date = inv.invoice_date
					if invoice_date:
						invoice_date = invoice_date.strftime('%d/%m/%Y')
					sheet.write(y, x, invoice_date or '', expiry_content)
					x += 1

					#Bill No
					sheet.write(y, x, inv.name or '', expiry_content)
					x += 1

					#Jobsite Address
					sheet.write(y, x, inv.jobsite_address or '', expiry_content)
					x += 1

					#Due Date
					invoice_date_due = inv.invoice_date_due
					if invoice_date_due:
						invoice_date_due = invoice_date_due.strftime('%d/%m/%Y')
					sheet.write(y, x, invoice_date_due or '', expiry_content)
					x += 1

					#Agent
					sheet.write(y, x, inv.partner_id.name or '', expiry_content)
					x += 1

					#Net Fugure
					sheet.write(y, x, inv.amount_total_signed or '', expiry3_content)
					x += 1

					#C/N
					credit_notes = self.env['account.move'].sudo().search([
						('state','=','posted'),
						('partner_id','=',inv.partner_id.id),
						('move_type','=','out_refund'),
					])
					cn_payments = self.env['account.payment'].sudo().search([
						('state','=','posted'),
						('partner_id','=',inv.partner_id.id),
						('move_id','=',inv.id),
					])
					cn_amount = 0
					for cn in credit_notes:
						if cn.invoice_payments_widget:
							widget = cn.invoice_payments_widget
							content = widget['content'] if 'content' in widget else False
							for ct in content:
								if ct.get('amount') and ct.get('move_id') and ct['move_id'] == inv.id:
									cn_amount += ct['amount']
							else:
								pass
						else:
							pass

					sheet.write(y, x, cn_amount or '0', expiry3_content)
					x += 1

					#Current Payment
					payments = self.env['account.payment'].sudo().search([
						('state','=','posted'),
						('partner_id','=',inv.partner_id.id),
					])
					current_payment = 0
					for pay in payments:
						if inv.id in pay.reconciled_invoice_ids.ids:
							current_payment += pay.amount
					sheet.write(y, x, current_payment or '0', expiry3_content)
					x += 1

					#Outstanding Payment
					sheet.write(y, x, inv.amount_residual_signed or '0', expiry3_content)
					x += 1

					#Payment Terms
					sheet.write(y, x, inv.invoice_payment_term_id.name or '', expiry_content)
					x += 1

					#Expiry Date
					sheet.write(y, x, expiry_days or '0', expiry_content)
					x += 1
					
				
				
				x = 0
				y += 1