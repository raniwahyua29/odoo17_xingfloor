from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta

class XfGenerateSubconReportWizard(models.TransientModel):
    _name = "xf.generate.subcon.report.wizard"
    _description = "Xingfloor Subcon Report"

    start_date = fields.Date('Start Date')
    end_date = fields.Date('End Date')

    @api.model
    def default_get(self, fields_list):
        res = super(XfGenerateSubconReportWizard, self).default_get(fields_list)
        today = datetime.now()
        first_day = today.replace(day=1)
        last_day = first_day + relativedelta(months=1, days=-1)
        
        res.update({
            'start_date': first_day.date(),
            'end_date': last_day.date(),
        })
        return res
    
    def action_print_subcon_xlsx(self):
        return self.env.ref('xingfloor_custom.xf_subcon_report_xlsx_action').report_action(self)