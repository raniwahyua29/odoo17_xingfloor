from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta

class XfGenerateSalesReportWizard(models.TransientModel):
	_name = "xf.generate.sales.report.wizard"
	_description = 'Xingfloor Generate Sales Report Wizard'

	start_date = fields.Date('Start Date')
	end_date = fields.Date('End Date')
	report_type = fields.Selection([
		('invoice', 'Invoice'),
		('sales', 'Sales Order')
	], string='Report Type', default='')
	include_sponsor = fields.Boolean('Include Sponsor', default=False)
	invoice_ids = fields.Many2many('account.move', 'xf_sales_report_invoice_rel','xf_sales_report_wiz_id','invoice_id')

	@api.model
	def default_get(self, fields_list):
		res = super(XfGenerateSalesReportWizard, self).default_get(fields_list)
		today = datetime.now()
		first_day = today.replace(day=1)
		last_day = first_day + relativedelta(months=1, days=-1)
		
		res.update({
			'start_date': first_day.date(),
			'end_date': last_day.date(),
		})
		return res

	def action_generate_sales_report(self):
		if not self.start_date or not self.end_date:
			raise ValidationError('Start Date and End Date are required.')

		if self.report_type == 'invoice':
			domain = [
				('state', 'in', ['posted', 'draft']),
				('invoice_date', '>=', self.start_date),
				('invoice_date', '<=', self.end_date),
				('move_type', '=', 'out_invoice'),
				('debit_origin_id', '=', False),
				('company_id', '=', self.env.company.id)
			]

			if not self.include_sponsor:
				domain.append('|')
				domain.append(('sale_id', '=', False))
				domain.append(('sale_id.is_sponsor', '=', False))

			invoices_in_range = self.env['account.move'].sudo().search(domain)

			# CN dalam range
			all_cn_in_range = self.env['account.move'].search([
				('move_type', '=', 'out_refund'),
				('state', 'in', ['posted', 'draft']),
				('invoice_date', '>=', self.start_date),
				('invoice_date', '<=', self.end_date),
				('company_id', '=', self.env.company.id),
			])

			# DN dalam range
			all_dn_in_range = self.env['account.move'].search([
				('move_type', '=', 'out_invoice'),
				('debit_origin_id', '!=', False),
				('state', 'in', ['posted', 'draft']),
				('invoice_date', '>=', self.start_date),
				('invoice_date', '<=', self.end_date),
				('company_id', '=', self.env.company.id),
			])

			rounding_account = self.env['account.account'].search([
				('rounding_adjustment', '=', True),
				('company_id', '=', self.env.company.id),
			])

			# CN yang tanggalnya sama dengan invoice → gabung ke invoice
			# CN yang tanggalnya beda → tampil terpisah
			cn_same_date = self.env['account.move']
			cn_diff_date = self.env['account.move']
			for cn in all_cn_in_range:
				origin_inv = cn.reversed_entry_id
				if origin_inv and origin_inv.invoice_date == cn.invoice_date:
					cn_same_date |= cn
				else:
					cn_diff_date |= cn

			# DN yang tanggalnya sama dengan invoice → gabung ke invoice
			# DN yang tanggalnya beda → tampil terpisah
			dn_same_date = self.env['account.move']
			dn_diff_date = self.env['account.move']
			for dn in all_dn_in_range:
				origin_inv = dn.debit_origin_id
				if origin_inv and origin_inv.invoice_date == dn.invoice_date:
					dn_same_date |= dn
				else:
					dn_diff_date |= dn

			# Group CN/DN same date by invoice
			cn_by_invoice = {}
			for cn in cn_same_date:
				inv_id = cn.reversed_entry_id.id
				cn_by_invoice.setdefault(inv_id, []).append(cn)

			dn_by_invoice = {}
			for dn in dn_same_date:
				inv_id = dn.debit_origin_id.id
				dn_by_invoice.setdefault(inv_id, []).append(dn)

			# Hitung dan write untuk invoice dalam range
			for origin in invoices_in_range:
				sales_amount = origin.amount_untaxed or 0.0

				cns = cn_by_invoice.get(origin.id, [])
				total_cn = sum(abs(m.amount_untaxed or 0.0) for m in cns)
				tax_cn = sum(abs(m.amount_tax or 0.0) for m in cns)

				dns = dn_by_invoice.get(origin.id, [])
				total_dn = sum(abs(m.amount_untaxed or 0.0) for m in dns)
				tax_dn = sum(abs(m.amount_tax or 0.0) for m in dns)

				net_sales = sales_amount - total_cn + total_dn
				net_gst = (origin.amount_tax or 0.0) - tax_cn + tax_dn

				rounding_adjustment = 0.0
				if rounding_account:
					reconciled_lines = origin.line_ids.filtered(
						lambda l: l.account_id.account_type == 'asset_receivable'
					)
					for line in reconciled_lines:
						for partial in line.matched_credit_ids:
							counterpart_move = partial.credit_move_id.move_id
							if counterpart_move.move_type == 'out_refund' or counterpart_move.debit_origin_id:
								continue
							rounding_lines = counterpart_move.line_ids.filtered(
								lambda l: l.account_id.id in rounding_account.ids
							)
							if rounding_lines:
								rounding_adjustment += sum(rounding_lines.mapped('credit')) - sum(rounding_lines.mapped('debit'))

				net_sales = net_sales + rounding_adjustment
				total_balance_gst = net_sales + net_gst

				origin.sudo().with_context(skip_balance_recalc=True).write({
					'total_balance': sales_amount,
					'total_cn': total_cn,
					'total_dn': total_dn,
					'net_sales': net_sales,
					'net_gst': net_gst,
					'total_balance_gst': total_balance_gst,
					'rounding_adjustment_amount': rounding_adjustment,
				})

			# Hitung dan write untuk CN beda tanggal (tampil terpisah)
			for cn in cn_diff_date:
				total_cn = abs(cn.amount_untaxed or 0.0)
				tax_cn = abs(cn.amount_tax or 0.0)
				net_sales = -total_cn
				net_gst = -tax_cn
				total_balance_gst = net_sales + net_gst

				cn.sudo().with_context(skip_balance_recalc=True).write({
					'total_balance': 0.0,
					'total_cn': total_cn,
					'total_dn': 0.0,
					'net_sales': net_sales,
					'net_gst': net_gst,
					'total_balance_gst': total_balance_gst,
					'rounding_adjustment_amount': 0.0,
				})

			# Hitung dan write untuk DN beda tanggal (tampil terpisah)
			for dn in dn_diff_date:
				total_dn = abs(dn.amount_untaxed or 0.0)
				tax_dn = abs(dn.amount_tax or 0.0)
				net_sales = total_dn
				net_gst = tax_dn
				total_balance_gst = net_sales + net_gst

				dn.sudo().with_context(skip_balance_recalc=True).write({
					'total_balance': 0.0,
					'total_cn': 0.0,
					'total_dn': total_dn,
					'net_sales': net_sales,
					'net_gst': net_gst,
					'total_balance_gst': total_balance_gst,
					'rounding_adjustment_amount': 0.0,
				})

			# Records untuk pivot = invoice + CN beda tanggal + DN beda tanggal
			records = invoices_in_range | cn_diff_date | dn_diff_date

			view_id = self.env.ref('xingfloor_custom.xf_invoice_report_view_pivot').id
			model = 'account.move'
			name = 'Sales Report - Invoice'

		elif self.report_type == 'sales':
			domain = [
				('state', 'in', ['sale', 'done']),
				('date_order', '>=', self.start_date),
				('date_order', '<=', self.end_date),
				('company_id', '=', self.env.company.id)
			]

			if not self.include_sponsor:
				domain.append(('is_sponsor', '=', False))

			records = self.env['sale.order'].sudo().search(domain)

			all_invoices = records.mapped('invoice_ids').filtered(
				lambda m: m.move_type == 'out_invoice' and m.state in ('posted', 'draft')
			)

			rounding_account = self.env['account.account'].search([
				('rounding_adjustment', '=', True),
				('company_id', '=', self.env.company.id),
			])

			rebate_cns_all = self.env['account.move'].search([
				('move_type', '=', 'out_refund'),
				('reversed_entry_id', 'in', all_invoices.ids),
				('state', 'in', ['posted', 'draft']),
				('cn_rebate_type', '=', 'rebate'),
			])
			linked_cn_all = self.env['account.move'].search([
				('move_type', '=', 'out_refund'),
				('reversed_entry_id', 'in', all_invoices.ids),
				('state', 'in', ['posted', 'draft']),
				('cn_rebate_type', 'in', ('return', 'discount')),
			])
			dn_all = self.env['account.move'].search([
				('move_type', '=', 'out_invoice'),
				('debit_origin_id', 'in', all_invoices.ids),
				('state', 'in', ['posted', 'draft']),
			])

			rebate_cns_by_inv = {}
			for cn in rebate_cns_all:
				inv_id = cn.reversed_entry_id.id
				rebate_cns_by_inv.setdefault(inv_id, []).append(cn)  # hapus cek tanggal

			linked_cn_by_inv = {}
			for cn in linked_cn_all:
				inv_id = cn.reversed_entry_id.id
				linked_cn_by_inv.setdefault(inv_id, []).append(cn)  # hapus cek tanggal

			dn_by_inv = {}
			for dn in dn_all:
				inv_id = dn.debit_origin_id.id
				dn_by_inv.setdefault(inv_id, []).append(dn)  # hapus cek tanggal

			for order in records:
				sales_amount = order.amount_untaxed or 0.0
				invoice_ids = order.invoice_ids.filtered(
					lambda m: m.move_type == 'out_invoice' and m.state in ('posted', 'draft')
				)

				rebate_cns = [cn for inv in invoice_ids for cn in rebate_cns_by_inv.get(inv.id, [])]
				if rebate_cns:
					rebate = sum(abs(cn.amount_untaxed or 0.0) for cn in rebate_cns)
					tax_rebate = sum(abs(cn.amount_tax or 0.0) for cn in rebate_cns)
				else:
					rebate = order.rebate_amount or 0.0
					tax_rebate = 0.0

				linked_cns = [cn for inv in invoice_ids for cn in linked_cn_by_inv.get(inv.id, [])]
				total_cn = sum(abs(cn.amount_untaxed or 0.0) for cn in linked_cns)
				tax_cn = sum(abs(cn.amount_tax or 0.0) for cn in linked_cns)

				dns = [dn for inv in invoice_ids for dn in dn_by_inv.get(inv.id, [])]
				total_dn = sum(abs(dn.amount_untaxed or 0.0) for dn in dns)
				tax_dn = sum(abs(dn.amount_tax or 0.0) for dn in dns)

				total_cn_rebate = total_cn + rebate
				total_tax_cn_rebate = tax_cn + tax_rebate

				net_sales = sales_amount - total_cn_rebate + total_dn
				net_gst = order.amount_tax - total_tax_cn_rebate + tax_dn

				rounding_adjustment = 0.0
				if rounding_account:
					for inv in invoice_ids:
						reconciled_lines = inv.line_ids.filtered(
							lambda l: l.account_id.account_type == 'asset_receivable'
						)
						for line in reconciled_lines:
							for partial in line.matched_credit_ids:
								counterpart_move = partial.credit_move_id.move_id
								if counterpart_move.move_type == 'out_refund' or counterpart_move.debit_origin_id:
									continue
								rounding_lines = counterpart_move.line_ids.filtered(
									lambda l: l.account_id.id in rounding_account.ids
								)
								if rounding_lines:
									rounding_adjustment += sum(rounding_lines.mapped('credit')) - sum(rounding_lines.mapped('debit'))

				net_sales = net_sales + rounding_adjustment
				total_balance_gst = net_sales + net_gst

				order.sudo().with_context(from_update_balance=True, skip_tax_validation=True, skip_balance_recalc=True).write({
					'total_balance': sales_amount,
					'total_cn': total_cn_rebate,
					'total_dn': total_dn,
					'net_sales': net_sales,
					'net_gst': net_gst,
					'total_balance_gst': total_balance_gst,
					'rounding_adjustment_amount': rounding_adjustment,
				})

			view_id = self.env.ref('xingfloor_custom.xf_sales_order_report_view_pivot').id
			model = 'sale.order'
			name = 'Sales Report - Sales Order'

		else:
			raise ValidationError('Please select Report Type.')

		return {
			'type': 'ir.actions.act_window',
			'name': name,
			'res_model': model,
			'view_mode': 'pivot',
			'view_id': view_id,
			'target': 'current',
			'domain': [('id', 'in', records.ids)]
		}


	# def action_generate_sales_report(self):
	# 	invoices = self.env['account.move'].sudo().search([
	# 		('state','=','posted'),
	# 		('invoice_date','>=',self.start_date),
	# 		('invoice_date','<=',self.end_date),
	# 		('move_type','=','out_invoice')
	# 	])
		
	# 	return {
	#         'type': 'ir.actions.act_window',
	#         'name': 'Sales Report',
	#         'res_model': 'account.move',
	#         'view_mode': 'pivot',
	#         'view_id': self.env.ref('xingfloor_custom.xf_sales_report_view_pivot').id,
	#         'target': 'current',
	#         'domain': [('id','in',invoices.ids)]
	#     }

	# def action_print_sales_report_xlsx(self):
	# 	invoices = self.env['account.move'].sudo().search([
	# 		('state','=','posted'),
	# 		('invoice_date','>=',self.start_date),
	# 		('invoice_date','<=',self.end_date),
	# 		('move_type','=','out_invoice')
	# 	])
	# 	self.invoice_ids = invoices
	# 	return self.env.ref('xingfloor_custom.xf_sales_report_xlsx_action').report_action(self)
