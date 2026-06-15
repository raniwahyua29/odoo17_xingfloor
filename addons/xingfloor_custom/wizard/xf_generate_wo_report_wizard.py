from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta
from num2words import num2words

class XfGenerateWOReportWizard(models.TransientModel):
	_name = "xf.generate.wo.report.wizard"
	_description = 'Xingfloor WO Report Wizard'

	start_date = fields.Date('Start Date')
	end_date = fields.Date('End Date')
	is_subcon_only = fields.Boolean('Subcon Only', default=False)
		
	def action_print_wo_xlsx(self):
		return self.env.ref('xingfloor_custom.xf_wo_report_xlsx_action').report_action(self)