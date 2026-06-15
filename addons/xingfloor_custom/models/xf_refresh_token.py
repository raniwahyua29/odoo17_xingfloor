# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _

class XfRefreshToken(models.Model):
    _name = 'xf.refresh.token'
    _description = 'Refresh Token'

    user_id = fields.Many2one('res.users', string='User', required=True)
    refresh_token = fields.Char(string='Refresh Token', required=True)
    user_agent = fields.Char(string='User Agent', required=True)
    ip_address = fields.Char(string='IP Address', required=True)
    device_id = fields.Char(string='Device ID', required=True)
    expired_at = fields.Datetime(string='Expired At', required=True)