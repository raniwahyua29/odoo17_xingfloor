from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta

class XfGenerateAgingReportWizard(models.TransientModel):
	_name = "xf.generate.aging.report.wizard"
	_description = 'Xingfloor Generate Aging Report Wizard'

	start_date = fields.Date('Start Date')
	end_date = fields.Date('End Date')
	invoice_ids = fields.Many2many('account.move', 'xf_aging_report_invoice_rel','xf_aging_report_wiz_id','invoice_id')

	@api.model
	def default_get(self, fields_list):
		res = super(XfGenerateAgingReportWizard, self).default_get(fields_list)
		today = datetime.now()
		first_day = today.replace(day=1)
		last_day = first_day + relativedelta(months=1, days=-1)
		
		res.update({
			'start_date': first_day.date(),
			'end_date': last_day.date(),
		})
		return res

	def _get_invoices(self):
		invoices = self.env['account.move'].sudo().search([
			('state','=','posted'),
			('invoice_date','>=',self.start_date),
			('invoice_date','<=',self.end_date),
			('move_type','=','out_invoice'),
			('payment_state','not in',['in_payment','paid'])
		])
		return invoices

	def action_print_aging_xlsx(self):
		invoices = self._get_invoices()
		self.invoice_ids = invoices
		return self.env.ref('xingfloor_custom.xf_aging_report_xlsx_action').report_action(self)

	def action_print_aging_pdf(self):
		return

	def action_view_invoices(self):
		invoices = self._get_invoices()
		action = {
			'type': 'ir.actions.act_window',
			'name': 'Invoices of Aging Report',
			'res_model': 'account.move',
			'view_mode': 'tree,form',
			'target': 'current',
			'domain': [('id', 'in', invoices.ids)],
			'context': {}
		}

		if len(invoices) == 1:
			action.update({'view_mode': 'form', 'res_id': invoices.id})
		return action