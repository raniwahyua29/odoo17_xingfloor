from odoo import api, fields, models, tools, _

class Company(models.Model):
    _inherit = "res.company"

    singapore_details = fields.Html('Singapore Address')
    invoice_payment_details = fields.Html('Invoice Details')
    date_subscription_cut_off = fields.Integer('Subscription Cut Off', default=15)
    default_discount_product = fields.Many2one('product.product', string='Discount Product')
    default_discount_account = fields.Many2one('account.account', string='Discount Account')