# -*- coding: utf-8 -*-
from odoo import api, fields, models
from datetime import datetime

class EmmerxionAiConversation(models.Model):
    _name = 'emmerxion.ai.conversation'
    _description = 'AI Conversations'
    _rec = 'user_id'

    def _compute_latest_message_date(self):
        for conversation in self:
            message = self.env['emmerxion.ai.conversation.message'].search([('conversation_id', '=', conversation_id)], order='date desc', limit=1)
            conversation.latest_message_date = message.date if message else False

    user_id = fields.Many2one('res.users', 'User')
    message_ids = fields.One2many('emmerxion.ai.conversation.message', 'conversation_id', 'Messages')
    latest_message_date = fields.Datetime('Latest Message', compute='_compute_latest_message_date')
    active = fields.Boolean('Active', default=True)

class EmmerxionAiConversationMessage(models.Model):
    _name = 'emmerxion.ai.conversation.message'
    _description = 'AI Conversation Messages'
    _rec_name = 'id'
    _order = 'timestamp desc'

    sender = fields.Selection([('user', 'User'), ('assistant', 'AI')], 'Sender')
    message = fields.Text('Message')
    date = fields.Datetime('Date')
    conversation_id = fields.Many2one('emmerxion.ai.conversation', 'Conversation')