from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta

class XfGenerateSponsorReportWizard(models.TransientModel):
	_name = "xf.generate.sponsor.report.wizard"
	_description = 'Xingfloor Generate Sponsor Report Wizard'

	start_date = fields.Date('Start Date')
	end_date = fields.Date('End Date')
	invoice_ids = fields.Many2many('account.move', 'xf_sponsor_report_invoice_rel','xf_sponsor_report_wiz_id','invoice_id')

	@api.model
	def default_get(self, fields_list):
		res = super(XfGenerateSponsorReportWizard, self).default_get(fields_list)
		today = datetime.now()
		first_day = today.replace(day=1)
		last_day = first_day + relativedelta(months=1, days=-1)
		
		res.update({
			'start_date': first_day.date(),
			'end_date': last_day.date(),
		})
		return res


	def action_generate_sponsor_report(self):
		invoices = self.env['account.move'].sudo().search([
			('state','=','posted'),
			('invoice_date','>=',self.start_date),
			('invoice_date','<=',self.end_date),
			('move_type','=','out_invoice'),
			('sale_id.is_sponsor','=',True),
		])
		
		return {
	        'type': 'ir.actions.act_window',
	        'name': 'Sponsor Report',
	        'res_model': 'account.move',
	        'view_mode': 'pivot',
	        'view_id': self.env.ref('xingfloor_custom.xf_sponsor_report_view_pivot').id,
	        'target': 'current',
	        'domain': [('id','in',invoices.ids)]
	    }