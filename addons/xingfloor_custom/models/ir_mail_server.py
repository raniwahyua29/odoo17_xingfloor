from odoo import fields, _, models

class IrMailServer(models.Model):
    _inherit = 'ir.mail_server'

    default_mail = fields.Boolean('Default email')