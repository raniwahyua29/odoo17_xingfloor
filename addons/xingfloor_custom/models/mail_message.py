from odoo import fields, models, api, _
from odoo.exceptions import ValidationError
import re

class Message(models.Model):
	_inherit = 'mail.message'

	res_model_id = fields.Many2one('ir.model', compute="_compute_res_model", store=True)

	@api.depends('model')
	def _compute_res_model(self):
		for msg in self:
			if msg.model:
				model = self.env['ir.model'].sudo().search([('model','=',msg.model)], limit=1)
				msg.res_model_id = model
			else:
				msg.res_model_id = False

	def assign_res_model(self):
		messages = self.env['mail.message'].sudo().search([('model','!=',False)])
		for msg in self:
			if msg.model:
				model = self.env['ir.model'].sudo().search([('model','=',msg.model)], limit=1)
				msg.res_model_id = model
			else:
				msg.res_model_id = False

	def action_open_messages(self):
		
		return {
			"name": "Messages",
			"type": "ir.actions.act_window",
			"view_mode": "tree",
			"domain": [
	            ("partner_ids", "in", [self.env.user.partner_id.id]),  # Corrected here
	            ("res_id", "!=", False),
	            ("record_name", "!=", False)
	        ],
			"res_model": "mail.message",
			"context": {
				"group_by": "res_model_id",
				"tree_view_ref": "xingfloor_custom.xf_messages_tree",
			},
			"target": "current",
		}