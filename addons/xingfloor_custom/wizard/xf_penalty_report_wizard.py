from odoo import models, fields, api
from odoo.exceptions import ValidationError

import datetime
import calendar

class XfPenaltyReportWizard(models.TransientModel):
	_name = "xf.penalty.report.wizard"
	_description = 'Xingfloor Penalty Report Wizard'

	date_from = fields.Datetime('Date From')
	date_to = fields.Datetime('Date To')
	penalty_line_ids = fields.One2many('xf.penalty.report.line.wizard','xf_penalty_report_wiz_id', compute="_compute_report_lines", store=True)
	company_id = fields.Many2one('res.company', 'Company')
	currency_id = fields.Many2one('res.currency', related="company_id.currency_id")

	@api.model
	def default_get(self, fields):
		res = super(XfPenaltyReportWizard, self).default_get(fields)

		today = datetime.date.today()
		first_day = today.replace(day=1)
		last_day = today.replace(day=calendar.monthrange(today.year, today.month)[1])

		company = self.env.company

		res.update({'date_from': first_day, 'date_to': last_day, 'company_id': company.id})

		return res

	def get_order_reference(self, line):
		order_ref = ''
		for sale in line.sale_ids:
			order_ref += sale.name + ', '
		if order_ref.endswith(', '):
			order_ref = order_ref[:-2]
		return order_ref

	def get_touch_up_reference(self, line):
		touch_up_ref = ''
		for touch in line.touch_up_ids:
			touch_up_ref += touch.name + ', '
		if touch_up_ref.endswith(', '):
			touch_up_ref = touch_up_ref[:-2]
		return touch_up_ref
	
	@api.depends('date_from','date_to')
	def _compute_report_lines(self):
		if self.date_from and self.date_to:
			touch_up_order_ids = self.env['sale.order'].search([
				('state','!=','cancel'),
				('date_order', '>=', self.date_from),
				('date_order', '<=', self.date_to),
				('is_touch_up_order', '=', True)
			])

			penalty_ids = touch_up_order_ids.mapped('order_line.penalty_ids').filtered(lambda x: x.amount > 0)
			penalty_user_ids = penalty_ids.mapped('user_id')

			penalty_line_ids = []

			for penalty_user in penalty_user_ids:
				touch_up_order_ids = penalty_ids.filtered(lambda x: x.user_id == penalty_user).mapped('order_line_id.order_id')
				order_reference_ids = touch_up_order_ids.mapped('sale_id')
				total_penalty_amount = sum(penalty_ids.filtered(lambda x: x.user_id == penalty_user).mapped('amount'))

				penalty_line_dict = {
					'installer_id': penalty_user.id,
					'penalty_amount': total_penalty_amount,
					'touch_up_ids': touch_up_order_ids,
					'sale_ids': order_reference_ids,
				}

				penalty_line_ids.append((0, 0, penalty_line_dict))

			self.penalty_line_ids = False
			self.penalty_line_ids = penalty_line_ids

	def action_print_pdf(self):
		if not self.penalty_line_ids:
			raise UserError('There is no penalty lines, please set different range date')
		return self.env.ref('xingfloor_custom.xf_penalty_report_pdf_action').report_action(self.id)

	def action_print_xlsx(self):
		if not self.penalty_line_ids:
			raise UserError('There is no penalty lines, please set different range date')
		else:
			return self.env.ref('xingfloor_custom.xf_penalty_report_xlsx_action').report_action(self)
				

class XfPenaltyReportLineWizard(models.TransientModel):
	_name = 'xf.penalty.report.line.wizard'
	_description = 'Xingfloor Penalty Report Line Wizard'

	xf_penalty_report_wiz_id = fields.Many2one('xf.penalty.report.wizard')
	salesperson_id = fields.Many2one('res.users')
	reference = fields.Text('Sale Order Ref')
	penalty_amount = fields.Float('Penalty Amount')
	sale_id = fields.Many2one('sale.order', 'Sale Order')
	touch_up_order_id = fields.Many2one('sale.order', 'Touch Up Order')
	installer_ids = fields.Many2many('res.users', 'xf_penalty_users_rel','xf_penalty_id','users_id', string="Installers")
	touch_up_ids = fields.Many2many('sale.order','xf_penalty_wiz_sales_rel','xf_penalty_wiz_id','sales_id',string="Touch Up Orders")
	installer_id = fields.Many2one('res.users', 'Installer')
	sale_ids = fields.Many2many('sale.order', 'xf_penalty_report_wizard_sale_rel','xf_penalty_report_wizard_id','sale_id',string="Order Reference")