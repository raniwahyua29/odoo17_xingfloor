from odoo import api, fields, models, tools, _

class Partner(models.Model):
    _inherit = "res.partner"

    is_apply_discount = fields.Boolean(string='Apply Discount')
    discount_type = fields.Selection([('fixed', 'Fixed'), ('percentage', 'Percentage')], string='Discount Type', default='percentage')
    discount_amount = fields.Monetary(string="Amount")
    discount_percentage = fields.Float(string="Percentage")