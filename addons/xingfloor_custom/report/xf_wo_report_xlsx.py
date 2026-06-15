from odoo import models, fields, _
from datetime import datetime

class XFWoReportXlsx(models.AbstractModel):
	_name = 'report.xingfloor_custom.xf_wo_report_xlsx'
	_inherit = 'report.report_xlsx.abstract'
	_description = 'Xingfloor Work Order Report XLSX'

	def generate_xlsx_report(self, workbook, data, wizards):
		wizard = wizards[0]
		start_date = wizard.start_date
		end_date = wizard.end_date

		domain = []
		domain.append(('company_id','=',self.env.company.id))
		if start_date:
			domain.append(('installation_date', '>=', start_date))
		if end_date:
			domain.append(('installation_date', '<=', end_date))
		if wizard.is_subcon_only:
			domain.append(('xf_contractor_id.code', '<=', 'EXTERNAL'))


		work_orders = self.env['project.task'].sudo().search(domain, order='installation_date asc')
		sheet = workbook.add_worksheet("Work Orders")

		title_format = workbook.add_format({
			'bold': True,
			'font_size': 14,
			'align': 'center',
			'valign': 'vcenter'
		})
		period_format = workbook.add_format({
			'italic': True,
			'font_size': 9,
			'align': 'center',
			'valign': 'vcenter'
		})
		base_font_size = 8
		header_format = workbook.add_format({
			'bold': True,
			'bg_color': '#FFFFFF',
			'align': 'center',
			'valign': 'vcenter',
			'border': 1,
			'font_size': base_font_size
		})
		text_format = workbook.add_format({
			'text_wrap': True,
			'valign': 'top',
			'border': 1,
			'font_size': base_font_size
		})
		date_format = workbook.add_format({
			'num_format': 'yyyy-mm-dd',
			'align': 'left',
			'valign': 'top',
			'border': 1,
			'font_size': base_font_size
		})
		center_format = workbook.add_format({
			'align': 'center',
			'valign': 'vcenter',
			'border': 1,
			'font_size': base_font_size
		})

		sheet.set_column('A:A', 25)
		sheet.set_column('B:B', 18)
		sheet.set_column('C:C', 18)
		sheet.set_column('D:D', 40)
		sheet.set_column('E:E', 25)
		sheet.set_column('F:G', 15)
		sheet.set_column('H:H', 20)
		sheet.set_column('I:I', 20)
		sheet.set_column('J:J', 35)
		sheet.set_column('K:K', 10)
		sheet.set_column('L:L', 12)
		sheet.set_column('M:M', 12)

		sheet.merge_range('A1:M1', 'Installer Used Qty', title_format)
		if start_date or end_date:
			start_str = start_date.strftime('%Y-%m-%d') if start_date else '...'
			end_str = end_date.strftime('%Y-%m-%d') if end_date else '...'
			period_text = f"Period: {start_str} to {end_str}"
		else:
			period_text = "Period: All"
		sheet.merge_range('A2:M2', period_text, period_format)
		row = 3

		headers = [
			'Name', 'Contractor', 'Salesperson', 'Jobsite Address',
			'Installer(s)', 'Installation Date From', 'Installation Date To',
			'Installer', 'Used Qty Date', 'Product', 'Used Qty', 'UoM', 'Sqft'
		]
		for col, header in enumerate(headers):
			sheet.write(row, col, header, header_format)
		sheet.set_row(row, 25)
		row += 1

		for wo in work_orders:
			materials = wo.xingfloor_project_task_materials_ids.filtered(
				lambda m: sum(m.xf_material_usage_ids.mapped('used_qty')) > 0
			)

			if not materials:
				continue

			material_count = sum(len(m.xf_material_usage_ids.filtered(lambda u: u.used_qty > 0)) for m in materials)
			start_row = row
			end_row = row + material_count - 1
			merge = material_count > 1

			def write_merged(col, value, fmt):
				if merge:
					sheet.merge_range(start_row, col, end_row, col, value or '', fmt)
				else:
					sheet.write(row, col, value or '', fmt)

			write_merged(0, wo.name, text_format)
			write_merged(1, wo.xf_contractor_id.name if wo.xf_contractor_id else '', text_format)
			write_merged(2, wo.salesperson_id.name if wo.salesperson_id else '', text_format)
			write_merged(3, wo.jobsite_address or '', text_format)
			write_merged(4, ', '.join(wo.installer_ids.mapped('name')) if wo.installer_ids else '', text_format)
			write_merged(5, wo.installation_date.strftime('%Y-%m-%d') if wo.installation_date else '', date_format)
			write_merged(6, wo.installation_date_to.strftime('%Y-%m-%d') if wo.installation_date_to else '', date_format)

			for mat in materials:
				product_name = mat.product_id.display_name if mat.product_id else ''
				uom_name = mat.product_uom_qty.name if mat.product_uom_qty else ''
				sqft = mat.sqft or 0.0
				sqft_uom = mat.product_uom_qty.category_id.uom_ids.filtered(lambda x: x.is_sqft)[:1]
				usages = mat.xf_material_usage_ids.filtered(lambda u: u.used_qty > 0)

				for usage in usages:
					if sqft_uom:
						sqft = usage.used_qty * sqft_uom.ratio
						
					sheet.write(row, 7, usage.user_id.name or '', text_format)
					sheet.write(
						row, 8,
						usage.create_date.strftime('%Y-%m-%d %H:%M:%S') if usage.create_date else '',
						text_format
					)
					sheet.write(row, 9, product_name, text_format)
					sheet.write_number(row, 10, usage.used_qty or 0.0, center_format)
					sheet.write(row, 11, uom_name, center_format)
					sheet.write_number(row, 12, sqft, center_format)
					sheet.set_row(row, 28)
					row += 1