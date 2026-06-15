from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import UserError, ValidationError

class XfApiLog(models.Model):
    _name = 'xf.api.log'
    _description = 'Xingfloor API Log'
    _order = 'create_date desc'

    name = fields.Char('Name')
    message = fields.Text('Message')
    state = fields.Selection([
        ('success','Success'),
        ('failed','Failed'),
    ], 'Status')
    user_id = fields.Many2one('res.users', 'User')
    res_id = fields.Integer('Res ID')
    res_name = fields.Char('Res Name')