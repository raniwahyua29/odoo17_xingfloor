# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import ValidationError


class XfSaleOrderLinePenalty(models.Model):
	_name = "xf.sale.order.line.penalty"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Sale Order Line Penalty"

	name = fields.Char('Name', tracking=True, compute='_compute_name', store=True)
	currency_id = fields.Many2one('res.currency', 'Currency', default=lambda self: self.env.company.currency_id.id)
	amount = fields.Monetary('Penalty Amount', currency_field='currency_id', tracking=True)
	order_line_id = fields.Many2one('sale.order.line', 'Sale Order Line', tracking=True)
	installer_ids = fields.Many2many('res.users', compute='_compute_installer_ids')
	user_id = fields.Many2one('res.users', 'User', tracking=True)

	@api.depends('order_line_id')
	def _compute_installer_ids(self):
		for rec in self:
			rec.installer_ids = rec.order_line_id.order_id.installer_ids

	@api.depends('user_id', 'amount')
	def _compute_name(self):
		for rec in self:
			rec.name = f"{rec.order_line_id.name} - {rec.user_id.name} - {rec.amount}"

	def _validate_penalty(self):
		xf_sales_penalty_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sales_penalty_validation')
		
		if xf_sales_penalty_validation and not self.order_line_id._check_user_authority_penalty():
			raise ValidationError(_("You are not allowed to edit penalty!\n Please contact your Administrator or Sales Person"))
			
	@api.constrains('user_id')
	def _check_user_id(self):
		self._validate_penalty()

		for rec in self:
			user_ids = self.env['xf.sale.order.line.penalty'].search([('user_id', '=', rec.user_id.id), ('order_line_id', '=', rec.order_line_id.id)])
			if len(user_ids) > 1:
				raise ValidationError(_("Duplicate User is not allowed!"))
			
	@api.constrains('amount')
	def _check_amount(self):
		if not self._validate_penalty():
			return

		for rec in self:
			if rec.amount <= 0:
				raise ValidationError(_("Amount must be greater than 0!"))
			
	def create(self, vals):
		self._validate_penalty()
		res = super(XfSaleOrderLinePenalty, self).create(vals)
		return res
	
	def write(self, vals):
		self._validate_penalty()
		res = super(XfSaleOrderLinePenalty, self).write(vals)
		return res
	
	def unlink(self):
		self._validate_penalty()
		res = super(XfSaleOrderLinePenalty, self).unlink()
		return res
	