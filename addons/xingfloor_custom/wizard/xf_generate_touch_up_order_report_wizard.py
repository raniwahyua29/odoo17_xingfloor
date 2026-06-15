from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta
from num2words import num2words

class XfGenerateTouchUpOrderReportWizard(models.TransientModel):
    _name = "xf.generate.touch.up.order.report.wizard"
    _description = 'Xingfloor Touch Up Order Report Wizard'

    start_date = fields.Date('Date From', required=True)
    end_date = fields.Date('Date To', required=True)
    is_subcon_only = fields.Boolean('Subcon Only', default=False)
    salesperson_ids = fields.Many2many(
        'res.users', 
        'xf_report_wizard_salesperson_rel', 
        'wizard_id',                        
        'user_id',                          
        string='Salesperson', 
        domain="[('xf_user_type_ids.type', '=', 'salesperson')]"
    )
    installer_ids = fields.Many2many(
        'res.users', 
        'xf_report_wizard_installer_rel',   
        'wizard_id',                        
        'user_id',                          
        string="Installer",
    )
        
    def action_print_touch_up_order_xlsx(self):
        if self.start_date > self.end_date:
            raise ValidationError("Date From cannot be greater than Date To.")
            
        return self.env.ref('xingfloor_custom.xf_touch_up_order_report_xlsx_action').report_action(self)