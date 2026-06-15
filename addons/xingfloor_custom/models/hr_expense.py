from odoo import api, fields, Command, models, _
from odoo.exceptions import UserError, ValidationError

class HrExpense(models.Model):
    _inherit = "hr.expense"

    partner_id = fields.Many2one('res.partner', string='Customer')