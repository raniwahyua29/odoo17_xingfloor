from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from datetime import datetime

import re

class XfRepairOrderWizard(models.TransientModel):
	_name = "xf.repair.order.wizard"
	_description = "Xingfloor Repair Order Wizard"

	repair_reason = fields.Text('Reason')
	sale_id = fields.Many2one('sale.order', 'Sale Order')
	xf_repair_order_line_ids = fields.One2many('xf.repair.order.line.wizard','xf_repair_product_id')
	team_id = fields.Many2one('crm.team', 'Team', related="sale_id.team_id")
	repair_product_id = fields.Many2one('product.product', 'Repair Product')
	repair_amount = fields.Float('Repair Charge')

	def action_create_repair_order(self):
		xf_activate_stock_forecast_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_stock_forecast_validation')
		if not self.xf_repair_order_line_ids:
			raise ValidationError("Please add a line first!")

		xf_repair_product_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_product_id'))
		xf_repair_minimum_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_minimum_amount'))

		if not xf_repair_product_id:
			raise ValidationError("Please define default repair product first!, Please contact your administrator.")
		
		if not xf_repair_minimum_amount:
			raise ValidationError("Please define minimum repair amount, Please contact your administrator.")

		# not_available_lines = self.xf_repair_order_line_ids.filtered(lambda x: x.virtual_available < x.quantity and x.product_id.type == 'product')
		# # is_repair_less_amount = True if xf_repair_minimum_amount > self.repair_amount else False
		# if not_available_lines and xf_activate_stock_forecast_validation:
		# 	product_name = not_available_lines[0].product_id.name
		# 	raise ValidationError("Sorry, you cannot add on product "+ product_name +". The forecast stock is not enough!")

		# name = self.sale_id.name + '-R-1'
		# current_sale = self.env['sale.order'].search([('is_repair_order','=',True), ('sale_id','=',self.sale_id.id)], order='name desc', limit=1)
		# if current_sale:
		# 	last_name = current_sale.name.split('-')
		# 	last_number = last_name[-1]
		# 	new_number = int(last_number) + 1
		# 	name = self.sale_id.name + '-R-' + str(new_number)

		product = self.env['product.product'].browse(xf_repair_product_id)

		repair_order = self.env['sale.order'].create({
			# 'name': name,
			'is_repair_order': True,
			'partner_id': self.sale_id.partner_id.id,
			'partner_invoice_id': self.sale_id.partner_invoice_id.id,
			'partner_shipping_id': self.sale_id.partner_shipping_id.id,
			'jobsite_address': self.sale_id.jobsite_address,
			'xf_contractor_id': self.sale_id.xf_contractor_id.id,
			'survey_id': self.sale_id.survey_id.id,
			'delivery_address': self.sale_id.jobsite_address,
			'is_address_same': True,
			'date_order': self.sale_id.date_order,
			'is_floor_uneven': self.sale_id.is_floor_uneven,
			'sale_id': self.sale_id.id,
			'repair_reason': self.repair_reason,
		})
		repair_order._onchange_partner_id()
		for line in self.xf_repair_order_line_ids:
			values = {
				'order_id': repair_order.id,
				'area': line.area,
				'line_reason': line.line_reason,
				'installation_group_id': line.installation_group_id.id,
				'supply_install_id': line.supply_install_id.id,
				'supply_type_id': line.supply_install_id.supply_type_id.id,
				'installation_type_id': line.supply_install_id.installation_type_id.id,
				'name': line.product_id.name,
				'product_id': line.product_id.id,
				'product_uom_qty': line.quantity,
				'name': line.product_id.name,
				'price_unit': 0,
			}
			sale_line = self.env['sale.order.line'].create(values)

		self.env['sale.order.line'].create({
			'order_id': repair_order.id,
			'product_id': xf_repair_product_id,
			'product_template_id': product.product_tmpl_id.id,
			'price_unit': self.repair_amount,
			'product_uom_qty': 1,
		})


		# if is_repair_less_amount:
		# 		repair_order.action_lock()
		# 		group = self.env.ref('xingfloor_custom.xf_touchup_repair_minimum_approver_group')
		# 		currency_id = repair_order.currency_id.symbol if repair_order.currency_id else repair_order.company_id.currency_id.symbol

		# 		if group and group.users:
		# 			summary = "Repair Amount Lower Than Minimum"
		# 			note = ''
		# 			if self.repair_amount:
		# 				note = (
		# 					f"This Repair Order has lower amount ({currency_id}{self.repair_amount}) than the minimum Repair amount ({currency_id}{xf_repair_minimum_amount}). "
		# 				) 
		# 			else:
		# 				note = (
		# 					"This Repair Order has lower amount than the minimum Repair amount. "
		# 				)
		# 			user = group.sudo().users[0]
		# 			repair_order.sudo().activity_schedule(
		# 				summary=summary,
		# 				note=note,
		# 				user_id=user.id,
		# 				sale_id=repair_order.id,
		# 				is_repair_less_amount=is_repair_less_amount,
		# 			)
		# 			user.firebase_fcm_send(title=summary, body=note)

		return


class XfRepairOrderLineWizard(models.TransientModel):
	_name = "xf.repair.order.line.wizard"
	_description = "Xingfloor Repair Order Line Wizard"

	xf_repair_product_id = fields.Many2one('xf.repair.order.wizard',ondelete='cascade')
	product_id = fields.Many2one('product.product', 'Product')
	quantity = fields.Float('Quantity')
	price_unit = fields.Float('Price Unit')
	product_uom = fields.Many2one('uom.uom', 'Unit of Measure')
	virtual_available = fields.Float('Forecast Stock', related="product_id.virtual_available")
	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	area = fields.Char('Area')
	line_reason = fields.Text('Reason')
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
	team_id = fields.Many2one('crm.team', related="xf_repair_product_id.team_id")
	supply_type_ids = fields.Many2many('xf.supply.type', related="team_id.supply_type_ids", string="Supply Types")
	product_ids = fields.Many2many('product.product', 'repair_product_rel','repair_id','product_id', compute="_compute_repair_products", store=True, string="Products")
	product_tmpl_id = fields.Many2one('product.template')
	installation_type_ids = fields.Many2many('xf.installation.type','repair_installationtype_rel','repair_id','installation_type_id', compute="_compute_product_template", store=True, string="Installation Types")
	supply_type = fields.Selection(string='Supply Type Selection', related="supply_type_id.supply_type")
	installation_group_id = fields.Many2one('xf.installation.group', 'Category')
	installation_groups = fields.Many2many('xf.installation.group', compute="_compute_product_template", store=True)
	supply_install_id = fields.Many2one('xf.supply.and.installation.type', 'Service')
	supply_install_ids = fields.Many2many('xf.supply.and.installation.type', 'xf_supply_install_repair_rel','xf_supply_install_repair_id','repair_wiz_id', compute="_compute_product_template", store=True)

	@api.depends('product_id','product_id.product_tmpl_id')
	def _compute_product_template(self):
		if self.product_id and self.product_id.product_tmpl_id:
			self.installation_type_ids = self.product_id.product_tmpl_id.installation_type_ids
			self.installation_groups = self.product_id.product_tmpl_id.installation_group_ids
			self.supply_install_ids = self.product_id.product_tmpl_id.supply_install_ids
		else:
			installation_types = self.env['xf.installation.type'].search([])
			self.installation_type_ids = installation_types
			installation_groups = self.env['xf.installation.group'].search([])
			self.installation_groups = installation_groups
			supply_install_ids = self.env['xf.supply.and.installation.type'].search([])
			self.supply_install_ids = supply_install_ids

	@api.depends('installation_group_id')
	def _compute_repair_products(self):
		for line in self:
			if line.installation_group_id:
				producttmpls = self.env['product.template'].search([('type', '=', 'product'),('virtual_available','>',0),('installation_group_ids','in',[line.installation_group_id.id])])
				products = self.env['product.product'].search([('product_tmpl_id','in',producttmpls.ids)])
				line.product_ids = products
			else:
				producttmpls = self.env['product.template'].search([('type', '=', 'product'),('virtual_available','>',0)])
				products = self.env['product.product'].search([('product_tmpl_id','in',producttmpls.ids)])
				line.product_ids = products