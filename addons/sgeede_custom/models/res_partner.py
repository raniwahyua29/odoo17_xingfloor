from odoo import api, fields, models, tools, _

class Partner(models.Model):
    _inherit = "res.partner"

    is_partner_sync = fields.Boolean('Partner Server Sync', default=False)
    partner_url_data = fields.Char('Base URL')
    partner_database_name = fields.Char('DB Name')
    partner_username_key = fields.Char('Username')
    partner_password_key = fields.Char('Password')
    partner_server_version = fields.Integer('Server Version')