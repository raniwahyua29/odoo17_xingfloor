from odoo import fields, models

class AccountAccount(models.Model):
    _inherit = "account.account"

    rounding_adjustment = fields.Boolean(
        string="Rounding Adjustment",
        default=False,
    )