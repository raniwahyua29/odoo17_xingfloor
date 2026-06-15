from odoo import models, fields, _
from datetime import datetime
from odoo.exceptions import AccessError, UserError, ValidationError

class XFWoReportXlsx(models.AbstractModel):
	_name = 'report.xingfloor_custom.xf_touch_up_order_report_xlsx'
	_inherit = 'report.report_xlsx.abstract'
	_description = 'Xingfloor Touch Up Order Report XLSX'

	def generate_xlsx_report(self, workbook, data, wizards):
		wizard = wizards[0]

		date_domain = [('is_touch_up_order', '=', True), ('state', '=', 'sale'), ('so_state', '=', 'done'), ('sale_id.touch_up_count', '>', 0)]
		if wizard.start_date:
			date_domain.append(('date_order', '>=', wizard.start_date))
		if wizard.end_date:
			date_domain.append(('date_order', '<=', wizard.end_date))

		main_so_ids = self.env['sale.order'].sudo().search(date_domain).mapped('sale_id').ids
		all_candidate_tus = self.env['sale.order'].sudo().search([
			('is_touch_up_order', '=', True),
			('sale_id', 'in', main_so_ids),
			('state', '=', 'sale'),
			('so_state', '=', 'done'),
			('sale_id.touch_up_count', '>', 0)
		])
		filtered_tus = all_candidate_tus

		if wizard.salesperson_ids:
			filtered_tus = filtered_tus.filtered(lambda x: x.user_id.id in wizard.salesperson_ids.ids)

		if wizard.is_subcon_only:
			subcon_tasks = self.env['project.task'].sudo().search([
				('xf_project_subtask_ids.user_ids.subcon.name', '=', 'External Subcon')
			])
			related_so_ids = subcon_tasks.mapped('sale_order_id')

			qualified_main_so_ids = []
			for so in related_so_ids:
				if so.is_touch_up_order and so.sale_id:
					qualified_main_so_ids.append(so.sale_id.id)
				elif not so.is_touch_up_order:
					qualified_main_so_ids.append(so.id)

			qualified_main_so_ids = set(qualified_main_so_ids)
			filtered_tus = filtered_tus.filtered(lambda x: x.sale_id.id in qualified_main_so_ids)

		if wizard.installer_ids:
			valid_tasks = self.env['project.task'].sudo().search([
				('xf_project_subtask_ids.user_ids', 'in', wizard.installer_ids.ids)
			])
			filtered_tus = valid_tasks.mapped('sale_order_id')

		if not filtered_tus:
			raise UserError(_("No records found for the given criteria."))

		main_so_records = filtered_tus.mapped('sale_id').filtered(lambda x: x.touch_up_count > 0)

		import re
		def natural_sort_key(s):
			return [int(text) if text.isdigit() else text.lower()
					for text in re.split(r'(\d+)', s.name or '')]

		main_sos = filtered_tus.mapped('sale_id').sorted(key=natural_sort_key).filtered(lambda x: x.touch_up_count > 0)

		sheet = workbook.add_worksheet("Touch Up Orders")
		header_green = workbook.add_format({'bold': True, 'bg_color': '#cdf8d5', 'align': 'center', 'valign': 'vcenter', 'border': 1, 'font_size': 9, 'text_wrap': True})
		header_yellow = workbook.add_format({'bold': True, 'bg_color': '#ffe994', 'align': 'center', 'valign': 'vcenter', 'border': 1, 'font_size': 9, 'text_wrap': True})
		text_format = workbook.add_format({'text_wrap': True, 'valign': 'top', 'border': 1, 'font_size': 8})
		center_format = workbook.add_format({'align': 'center', 'valign': 'top', 'border': 1, 'font_size': 8, 'text_wrap': True})

		column_widths = [5, 12, 18, 12, 15, 18, 15, 12, 30, 15, 20, 20, 15, 15, 35, 10, 18, 25, 20, 20, 15, 15, 35]
		for i, width in enumerate(column_widths):
			sheet.set_column(i, i, width)

		headers = ['No', 'SO Date', 'Main SO', 'Prepared Date', 'Prepared By', 'DO Number', 'Delivered By', 'Delivery Date', 'Jobsite Address', 'Salesperson', 'Installer Subtask (Main)', 'Title Subtask (Main)', 'Inst. Type (Main)', 'Subtask Date (Main)', 'Remark (Main)', 'Touch Count', 'TU Number', 'TU Reason', 'Installer Subtask (TU)', 'Title Subtask (TU)', 'Inst. Type (TU)', 'Subtask Date (TU)', 'Remark (TU)']
		for col, header in enumerate(headers):
			sheet.write(0, col, header, header_green if col <= 14 else header_yellow)
		sheet.set_row(0, 30)

		row = 1
		no = 1

		for main_so in main_sos:
			all_tu_for_main_raw = self.env['sale.order'].sudo().search([
				('sale_id', '=', main_so.id),
				('is_touch_up_order', '=', True),
				('state', '=', 'sale'),
				('so_state', '=', 'done'),
			])

			import re
			def natural_sort_key(s):
				return [int(text) if text.isdigit() else text.lower()
						for text in re.split(r'(\d+)', s.name or '')]

			all_tu_for_main = all_tu_for_main_raw.sorted(key=natural_sort_key)

			tu_block_data = []
			total_tu_rows = 0
			for tu in all_tu_for_main:
				tu_tasks = self.env['project.task'].sudo().search([('sale_order_id', '=', tu.id)])
				tu_st = tu_tasks.mapped('xf_project_subtask_ids')
				
				tu_rems = [
					f"[{fields.Datetime.context_timestamp(r, r.create_date).strftime('%d-%m-%Y %H:%M')}] {r.user_id.name or 'Unknown'}: {r.remark_text or ''}" 
					for r in tu_tasks.xf_project_task_remarks_ids.sorted('create_date')
				]
				
				num_rows = len(tu_st) if tu_st else 1
				tu_block_data.append({
					'tu': tu,
					'subtasks': tu_st,
					'rows': num_rows,
					'remarks': '\n\n'.join(tu_rems)
				})
				total_tu_rows += num_rows

			main_tasks = self.env['project.task'].sudo().search([('sale_order_id', '=', main_so.id)])
			main_st = main_tasks.mapped('xf_project_subtask_ids')
			block_rows = max(1, total_tu_rows, len(main_st))

			internal_pickings = main_so.picking_ids.filtered(lambda p: p.picking_type_id.code == 'internal' and p.state == 'done')
			prep_date = internal_pickings[0].scheduled_date.strftime('%d-%m-%Y') if internal_pickings and internal_pickings[0].scheduled_date else ''
			target_picking = internal_pickings[0] if internal_pickings else False
			prep_by = self._get_preparer_name(target_picking) if target_picking else ''
			
			outgoing_pickings = main_so.picking_ids.filtered(lambda p: p.picking_type_id.code == 'outgoing' and p.state != 'cancel')
			do_number = outgoing_pickings[0].name if outgoing_pickings else ''
			delivered_by = outgoing_pickings[0].driver_id.name if outgoing_pickings and outgoing_pickings[0].driver_id else ''
			deliv_date = outgoing_pickings[0].scheduled_date.strftime('%d-%m-%Y') if outgoing_pickings and outgoing_pickings[0].scheduled_date else ''

			main_rems = [
				f"[{fields.Datetime.context_timestamp(r, r.create_date).strftime('%d-%m-%Y %H:%M')}] {r.user_id.name or 'Unknown'}: {r.remark_text or ''}" 
				for r in main_tasks.xf_project_task_remarks_ids.sorted('create_date')
			]
			main_remarks_joined = '\n\n'.join(main_rems)
			
			def get_pixel_height(text, col_width):
				if not text: return 18
				text_str = str(text).strip()
				
				chars_per_line = max(int(col_width * 0.8), 10) 
				
				lines = 0
				for p in text_str.split('\n'):
					p = p.strip()
					if not p:
						lines += 1
					else:
						lines += (len(p) + chars_per_line - 1) // chars_per_line
				
				if len(text_str) > 30 or '\n' in text_str:
					lines += 1
					
				return (max(1, lines) * 15) + 5

			row_heights_px = [18] * block_rows

			for i, st in enumerate(main_st):
				if i < block_rows:
					st_name_h = get_pixel_height(st.name, 20)
					st_user_h = get_pixel_height(', '.join(st.user_ids.mapped('name')), 20)
					row_heights_px[i] = max(row_heights_px[i], st_name_h, st_user_h)

			tu_cursor = 0
			for group in tu_block_data:
				tu_rows = group['rows']
				
				for j, st_tu in enumerate(group['subtasks'] or [None]):
					r_idx = tu_cursor + j
					if r_idx < block_rows and st_tu:
						tu_st_name_h = get_pixel_height(st_tu.name, 20)
						tu_st_user_h = get_pixel_height(', '.join(st_tu.user_ids.mapped('name')), 20)
						row_heights_px[r_idx] = max(row_heights_px[r_idx], tu_st_name_h, tu_st_user_h)
				
				reason_h = get_pixel_height(group['tu'].touch_up_reason, 25)
				remark_h = get_pixel_height(group['remarks'], 35)
				required_tu_merged_h = max(reason_h, remark_h)
				
				current_tu_h = sum(row_heights_px[tu_cursor : tu_cursor + tu_rows])
				
				if required_tu_merged_h > current_tu_h:
					diff = required_tu_merged_h - current_tu_h
					add_per_row = diff / tu_rows
					for k in range(tu_rows):
						row_heights_px[tu_cursor + k] += add_per_row
						
				tu_cursor += tu_rows

			address_h = get_pixel_height(main_so.jobsite_address, 30)
			main_rem_h = get_pixel_height(main_remarks_joined, 35)
			required_main_merged_h = max(address_h, main_rem_h)
			
			current_main_h = sum(row_heights_px)
			if required_main_merged_h > current_main_h:
					diff = required_main_merged_h - current_main_h
					add_per_row = diff / block_rows
					for k in range(block_rows):
						row_heights_px[k] += add_per_row

			for i in range(block_rows):
				sheet.set_row(row + i, row_heights_px[i])
				
			main_so_cols = [
				(0, no, center_format),
				(1, main_so.date_order.strftime('%d-%m-%Y') if main_so.date_order else '', center_format),
				(2, main_so.name or '', text_format),
				(3, prep_date, center_format), (4, prep_by, text_format),
				(5, do_number, text_format), (6, delivered_by, text_format), (7, deliv_date, center_format),
				(8, main_so.jobsite_address or '', text_format), (9, main_so.user_id.name or '', text_format),
				(14, main_remarks_joined, text_format),
				(15, main_so.touch_up_count or 0, center_format)
			]

			for col_idx, val, fmt in main_so_cols:
				if block_rows > 1:
					sheet.merge_range(row, col_idx, row + block_rows - 1, col_idx, val, fmt)
				else:
					sheet.write(row, col_idx, val, fmt)

			for i in range(block_rows):
				if i < len(main_st):
					st = main_st[i]
					type_label = dict(st._fields['date_type']._description_selection(self.env)).get(st.date_type, '')
					sheet.write(row + i, 10, ', '.join(st.user_ids.mapped('name')), text_format)
					sheet.write(row + i, 11, st.name or '', text_format)
					sheet.write(row + i, 12, type_label, center_format)
					sheet.write(row + i, 13, st.date_deadline.strftime('%d-%m-%Y') if st.date_deadline else '-', center_format)
				else:
					for c in range(10, 14):
						sheet.write(row + i, c, '', text_format)

			tu_row_cursor = row
			for group in tu_block_data:
				tu = group['tu']
				tu_rows = group['rows']
				
				tu_cols = [
					(16, tu.name or '', text_format),
					(17, tu.touch_up_reason or '', text_format),
					(22, group['remarks'], text_format)
				]
				for c_idx, val, fmt in tu_cols:
					if tu_rows > 1:
						sheet.merge_range(tu_row_cursor, c_idx, tu_row_cursor + tu_rows - 1, c_idx, val, fmt)
					else:
						sheet.write(tu_row_cursor, c_idx, val, fmt)
				
				for st_idx, st_tu in enumerate(group['subtasks'] or [None]):
					curr_r = tu_row_cursor + st_idx
					if st_tu:
						tu_type_label = dict(st_tu._fields['date_type']._description_selection(self.env)).get(st_tu.date_type, '')
						sheet.write(curr_r, 18, ', '.join(st_tu.user_ids.mapped('name')), text_format)
						sheet.write(curr_r, 19, st_tu.name or '', text_format)
						sheet.write(curr_r, 20, tu_type_label, center_format)
						sheet.write(curr_r, 21, st_tu.date_deadline.strftime('%d-%m-%Y') if st_tu.date_deadline else '', center_format)
					else:
						for c in range(18, 22):
							sheet.write(curr_r, c, '', text_format)
				
				tu_row_cursor += tu_rows

			if block_rows > total_tu_rows:
				for r_left in range(tu_row_cursor, row + block_rows):
					for c_left in [16, 17, 18, 19, 20, 21, 22]:
						sheet.write(r_left, c_left, '', text_format)

			row += block_rows
			no += 1

		row += 1 
		
		footer_format = workbook.add_format({'bold': True, 'font_size': 9, 'valign': 'vcenter'})
		
		if wizard.start_date and wizard.end_date:
			date_filter_text = f"Filtered Date: {wizard.start_date.strftime('%d-%m-%Y')} to {wizard.end_date.strftime('%d-%m-%Y')}"
		elif wizard.start_date:
			date_filter_text = f"Filtered Date: From {wizard.start_date.strftime('%d-%m-%Y')}"
		elif wizard.end_date:
			date_filter_text = f"Filtered Date: Until {wizard.end_date.strftime('%d-%m-%Y')}"
		else:
			date_filter_text = "Filtered Date: All Dates"

		sheet.merge_range(row, 0, row, 3, date_filter_text, footer_format)
		sheet.set_row(row, 20)

	def _get_preparer_name(self, picking):
		if not picking:
			return ''
		
		tracking_done = self.env['mail.tracking.value'].sudo().search([
			('field_id.name', '=', 'state'),
			('new_value_char', 'in', ['done', 'Done', 'Selesai']),
			('mail_message_id.model', '=', 'stock.picking'),
			('mail_message_id.res_id', '=', picking.id)
		], limit=1, order='id asc')

		if tracking_done:
			return tracking_done.mail_message_id.author_id.name or tracking_done.mail_message_id.create_uid.name

		tracking_prep = self.env['mail.tracking.value'].sudo().search([
			('field_id.name', '=', 'is_prepared'),
			('new_value_integer', '=', 1),
			('mail_message_id.model', '=', 'stock.picking'),
			('mail_message_id.res_id', '=', picking.id)
		], limit=1, order='id asc')

		if tracking_prep:
			return tracking_prep.mail_message_id.author_id.name

		return picking.user_id.name or picking.create_uid.name