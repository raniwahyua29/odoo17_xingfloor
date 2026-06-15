from odoo import models, fields

class XfCommissionSummary(models.TransientModel):
    _name = 'xf.commission.summary'
    _description = 'Commission Summary'

    user_id = fields.Many2one('res.users', string="User")
    commission_amount = fields.Float("Commission Amount")
