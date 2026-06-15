# -*- coding: utf-8 -*-
from odoo import api, fields, models, tools, _
from lxml import etree
import json

class ResConfigSettings(models.TransientModel):
	_inherit = 'res.config.settings'

	sgeede_product_id = fields.Many2one('product.product', 'Product')
	sgeede_account_id = fields.Many2one('account.account', 'Account')
	sgeede_partner_id = fields.Many2one('res.partner', 'Customer')

	def set_values(self):
		res = super(ResConfigSettings, self).set_values()

		self.env['ir.config_parameter'].sudo().set_param('operasabun_custom.sgeede_product_id', int(self.sgeede_product_id))
		self.env['ir.config_parameter'].sudo().set_param('operasabun_custom.sgeede_account_id', int(self.sgeede_account_id))
		self.env['ir.config_parameter'].sudo().set_param('operasabun_custom.sgeede_partner_id', int(self.sgeede_partner_id))
		
		return res

	@api.model
	def get_values(self):
		res = super(ResConfigSettings, self).get_values()

		sgeede_product_id =  self.env['ir.config_parameter'].sudo().get_param('operasabun_custom.sgeede_product_id')
		sgeede_account_id =  self.env['ir.config_parameter'].sudo().get_param('operasabun_custom.sgeede_account_id')
		sgeede_partner_id =  self.env['ir.config_parameter'].sudo().get_param('operasabun_custom.sgeede_partner_id')
		if int(sgeede_product_id):
			res.update(
            	sgeede_product_id=int(sgeede_product_id))
		if int(sgeede_account_id):
			res.update(
            	sgeede_account_id=int(sgeede_account_id))

		if int(sgeede_partner_id):
			res.update(
            	sgeede_partner_id=int(sgeede_partner_id))

		return res
