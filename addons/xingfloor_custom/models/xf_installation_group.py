from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError


class XfInstallationGroup(models.Model):
    _name = 'xf.installation.group'
    _description = 'Xingfloor Installation Group'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char('Name')