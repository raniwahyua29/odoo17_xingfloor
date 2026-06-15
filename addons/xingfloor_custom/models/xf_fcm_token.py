# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _

class XfFcmToken(models.Model):
    _name = 'xf.fcm.token'
    _description = 'FCM Token'

    user_id = fields.Many2one('res.users', string='User', required=True, ondelete='cascade')
    device_id = fields.Char(string='Device ID', required=True)
    fcm_token = fields.Char(string='FCM Token', required=True)
    user_agent = fields.Char(string='User Agent', required=True)