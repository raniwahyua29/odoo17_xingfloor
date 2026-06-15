from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta

import re

class XfTouchUpOrderWizard(models.TransientModel):
	_name = "xf.touch.up.order.wizard"
	_description = "Xingfloor Touch Up Order Wizard"

	touchup_reason = fields.Text('Reason')
	sale_id = fields.Many2one('sale.order', 'Sale Order')
	xf_touchup_order_line_ids = fields.One2many('xf.touch.up.order.line.wizard','xf_touchup_product_id')
	team_id = fields.Many2one('crm.team', 'Team', related="sale_id.team_id")
	touchup_product_id = fields.Many2one('product.product', 'Touch Up Product')
	touchup_amount = fields.Float('Touch Up Charge')
	is_need_picking = fields.Boolean('Need Picking')

	def action_create_touchup_order(self):
		if not self.touchup_reason:
			raise ValidationError("Please fill in the reason!")
			
		xf_activate_stock_forecast_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_stock_forecast_validation')
		if not self.xf_touchup_order_line_ids:
			raise ValidationError("Please add a line first!")

		xf_touchup_product_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_product_id'))
		xf_touchup_minimum_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_minimum_amount'))

		if not xf_touchup_product_id:
			raise ValidationError("Please define default touch up product first!, Please contact your administrator.")
		# if not xf_touchup_minimum_amount:
		# 	raise ValidationError("Please define minimum touch up amount, Please contact your administrator.")

		# name = self.sale_id.name + '-T-1'
		# current_sale = self.env['sale.order'].search([('is_touch_up_order','=',True), ('sale_id','=',self.sale_id.id)], order='name desc', limit=1)
		# if current_sale:
		# 	last_name = current_sale.name.split('-')
		# 	last_number = last_name[-1]
		# 	new_number = int(last_number) + 1
		# 	name = self.sale_id.name + '-T-' + str(new_number)

		product = self.env['product.product'].browse(xf_touchup_product_id)
		# journal_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_journal_id'))
		journal_id = self.env.company.xf_touchup_journal_id.id
		touch_up_order = self.env['sale.order'].create({
			# 'name': name,
			'is_touch_up_order': True,
			'partner_id': self.sale_id.partner_id.id,
			'partner_invoice_id': self.sale_id.partner_invoice_id.id,
			'partner_shipping_id': self.sale_id.partner_shipping_id.id,
			'jobsite_address': self.sale_id.jobsite_address,
			'xf_contractor_id': self.sale_id.xf_contractor_id.id,
			'survey_id': self.sale_id.survey_id.id,
			'delivery_address': self.sale_id.jobsite_address,
			'is_address_same': True,
			# 'date_order': self.sale_id.date_order,
			'is_floor_uneven': self.sale_id.is_floor_uneven,
			'sale_id': self.sale_id.id,
			'touch_up_reason': self.touchup_reason,
			'journal_id': journal_id or False,
			'user_id' : self.sale_id.user_id.id,
			'padlock_no': self.sale_id.padlock_no if self.sale_id.padlock_no else False,
			'is_need_picking': self.is_need_picking
		})
		if self.sale_id.padlock_no:
			message = f"Padlock No: {self.sale_id.padlock_no} added from main sales order {self.sale_id.name}"
			self.sale_id.message_post(body=message)
		touch_up_order._onchange_partner_id()
		for line in self.xf_touchup_order_line_ids:
			touch_up_route = self.env['stock.route'].sudo().search([('company_id','=',self.env.company.id),('touch_up_route','=',True)], limit=1)
			values = {
				'order_id': touch_up_order.id,
				'supply_type_id': line.supply_install_id.supply_type_id.id,
				'area': line.area,
				'line_reason': line.line_reason,
				'installation_group_id': line.installation_group_id.id,
				'supply_install_id': line.supply_install_id.id,
				'installation_type_id': line.supply_install_id.installation_type_id.id,
				'name': line.product_id.name,
				'product_id': line.product_id.id,
				'product_uom_qty': line.quantity,
				'price_unit': line.price_unit,
				'product_uom': line.product_uom.id,
				'product_uom_qty': line.quantity,
				'route_id': touch_up_route.id if touch_up_route else False
			}

			sale_line = self.env['sale.order.line'].create(values)

		self.env['sale.order.line'].create({
			'order_id': touch_up_order.id,
			'product_id': xf_touchup_product_id,
			'product_template_id': product.product_tmpl_id.id,
			'price_unit': self.touchup_amount,
			'product_uom_qty': 1,
		})
		
		if self.sale_id.user_id:
			summary = "New Touch Up Order Created"
			note = f"A new touch up order has been created for {self.sale_id.name}."

			self.env['bus.bus']._sendone(
				self.sale_id.user_id.partner_id,
				'simple_notification',
				{
					'type': 'success',
					'title': summary,
					'message': note,
					'sticky': False,
					'play_sound': True,
				}
			)

		# if is_touchup_less_amount:
		# 		touch_up_order.action_lock()
		# 		group = self.env.ref('xingfloor_custom.xf_touchup_repair_minimum_approver_group')
		# 		currency_id = touch_up_order.currency_id.symbol if touch_up_order.currency_id else touch_up_order.company_id.currency_id.symbol

		# 		if group and group.users:
		# 			summary = "Touch up Amount Lower Than Minimum"
		# 			note = ''
		# 			if self.touchup_amount:
		# 				note = (
		# 					f"This Touch up Order has lower amount ({currency_id}{self.touchup_amount}) than the minimum Touch up amount ({currency_id}{xf_touchup_minimum_amount}). "
		# 				) 
		# 			else:
		# 				note = (
		# 					"This Touch up Order has lower amount than the minimum Touch up amount. "
		# 				)
		# 			user = group.sudo().users[0]
		# 			touch_up_order.sudo().activity_schedule(
		# 				summary=summary,
		# 				note=note,
		# 				user_id=user.id,
		# 				sale_id=touch_up_order.id,
		# 				is_touchup_less_amount=is_touchup_less_amount,
		# 			)
		# 			user.firebase_fcm_send(title=summary, body=note)

		return


class XfTouchUpOrderLineWizard(models.TransientModel):
	_name = "xf.touch.up.order.line.wizard"
	_description = "Xingfloor Touch Up Order Line Wizard"

	xf_touchup_product_id = fields.Many2one('xf.touch.up.order.wizard',ondelete='cascade')
	product_id = fields.Many2one('product.product', 'Product')
	quantity = fields.Float('Quantity')
	price_unit = fields.Float('Price Unit')
	product_uom = fields.Many2one('uom.uom', 'Unit of Measure')
	virtual_available = fields.Float('Forecast Stock', related="product_id.virtual_available")
	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	area = fields.Char('Area')
	line_reason = fields.Text('Reason')
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
	team_id = fields.Many2one('crm.team', related="xf_touchup_product_id.team_id")
	supply_type_ids = fields.Many2many('xf.supply.type', related="team_id.supply_type_ids", string='Supply Types')
	product_ids = fields.Many2many('product.product', 'touchup_product_rel','touchup_id','product_id', compute="_compute_touchup_products", store=True, string="Products")
	product_tmpl_id = fields.Many2one('product.template')
	installation_type_ids = fields.Many2many('xf.installation.type','touchup_installationtype_rel','touchup_id','installation_type_id', compute="_compute_product_template", store=False, string="Installation Types")
	supply_type = fields.Selection(string='Supply Type Selection', related="supply_type_id.supply_type")
	uom_ids = fields.Many2many('uom.uom', 'touchup_uom_rel','touchup_id','uom_id', compute="_compute_uom_ids")
	installation_group_id = fields.Many2one('xf.installation.group', 'Category')
	installation_groups = fields.Many2many('xf.installation.group', compute="_compute_product_template")
	supply_install_id = fields.Many2one('xf.supply.and.installation.type', 'Service')
	supply_install_ids = fields.Many2many('xf.supply.and.installation.type', 'xf_supply_install_touchup_rel','xf_supply_install_touchup_id','touchup_wiz_id', compute="_compute_product_template")


	@api.depends('product_id')
	def _compute_uom_ids(self):
		for line in self:
			if line.product_id:
				uom_ids = line.product_id.uom_id.category_id.uom_ids
				line.uom_ids = uom_ids
			else:
				line.uom_ids = False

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


	@api.depends('supply_install_id', 'installation_group_id')
	def _compute_touchup_products(self):
		for line in self:
			product_domain = [
				('type', '=', 'product'),
			]
			
			service_domain = [
				('type', '=', 'service'),
			]

			if line.installation_group_id:
				product_domain.append(('installation_group_ids', 'in', [line.installation_group_id.id]))
				service_domain.append(('installation_group_ids', 'in', [line.installation_group_id.id]))
			elif line.supply_install_id:
				line.installation_type_id = line.supply_install_id.installation_type_id
				line.supply_type_id = line.supply_install_id.supply_type_id

				product_domain.append(('supply_install_ids', 'in', [line.supply_install_id.id]))
				service_domain.append(('supply_install_ids', 'in', [line.supply_install_id.id]))

			product_templates = self.env['product.template'].search(product_domain)
			service_templates = self.env['product.template'].search(service_domain)

			all_templates = product_templates | service_templates
			products = self.env['product.product'].search([
				('product_tmpl_id', 'in', all_templates.ids)
			])

			line.product_ids = products