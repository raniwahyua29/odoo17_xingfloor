import calendar

from odoo import fields, models, api
from datetime import timedelta, datetime, date
from dateutil.relativedelta import relativedelta
from xlsxwriter.utility import xl_range
from xlsxwriter.utility import xl_rowcol_to_cell
import calendar
from odoo.tools.misc import DEFAULT_SERVER_DATE_FORMAT
from odoo.exceptions import RedirectWarning, UserError, ValidationError

class XfPenaltyReportXlsx(models.AbstractModel):
	_name = 'report.xingfloor_custom.xf_penalty_report_xlsx'
	_description = 'Xingfloor Penalty Report Xlsx'
	_inherit = 'report.report_xlsx.abstract'


	def generate_xlsx_report(self, workbook, data, wizard):
		for obj in wizard:
			numbering = 0
			sheet = workbook.add_worksheet('Penalty Report')
			sheet.set_landscape()
			link = 0

			sheet.set_row(4, 20)
			sheet.set_column('A:A', 1)
			sheet.set_column('B:B', 5)
			sheet.set_column('C:C', 15)
			sheet.set_column('D:D', 25)
			sheet.set_column('E:E', 25)
			sheet.set_column('F:F', 15)

			title1 = workbook.add_format()
			title1.set_bold()
			title1.set_border(1)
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
			content1.set_border(1)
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

			period_from = wizard.date_from.strftime('%d %B %Y')
			period_to = wizard.date_to.strftime('%d %B %Y')

			month_txt = f'Period: {period_from} - {period_to}'

			x = 0
			y = 0

			x = 0
			y += 2
			sheet.merge_range('B2:F2', 'Penalty Report', title2)
			sheet.merge_range('B3:F3', month_txt, title2)

			x = 1
			y += 2
			
			# write to cell
			sheet.write(y, x, 'No', title1)
			x += 1
			sheet.write(y, x, 'Installer', title1)
			x += 1
			sheet.write(y, x, 'Order Reference', title1)
			x += 1
			sheet.write(y, x, 'Touch Up Orders', title1)
			x += 1
			sheet.write(y, x, 'Penalty Amount', title1)
			x += 1

			x = 1
			y = 5

			for line in obj.penalty_line_ids:
				numbering += 1
				
				#Number
				sheet.write(y, x, numbering, content1)
				x += 1
				
				#Installer Name
				sheet.write(y, x, line.installer_id.name, content1)
				x += 1

				#Sale Order Reference
				sale_name = ''
				for sale in line.sale_ids:
					sale_name += sale.name + ', '
				if sale_name.endswith(', '):
					sale_name = sale_name[:-2]             
				sheet.write(y, x, sale_name, content1)
				x += 1

				#Touch Up Orders
				touchup_name = ''
				for touch in line.touch_up_ids:
					touchup_name += touch.name + ', '
				if touchup_name.endswith(', '):
					touchup_name = touchup_name[:-2]
				sheet.write(y, x, touchup_name, content1)
				x += 1

				#Penalty Amount
				sheet.write(y, x, line.penalty_amount, content1)
				x += 1

				len_row = 15
				if len(line.sale_ids) > 1:
					len_row = 12 * len(line.sale_ids)
				sheet.set_row(y, len_row)
				x = 1
				y += 1