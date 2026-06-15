from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from datetime import datetime

import re

class XfTopUpProductWizard(models.TransientModel):
	_name = "xf.top.up.product.wizard"
	_description = "Xingfloor Top Up Product Wizard"

	reason_type = fields.Selection([
		('broken', 'Broken'),
		('addons', 'Addons'),
	], string='Reason Type')
	
	sale_id = fields.Many2one('sale.order', 'Sale Order')
	xf_topup_product_line_ids = fields.One2many('xf.top.up.product.line.wizard','xf_topup_product_id')
	team_id = fields.Many2one('crm.team', 'Team', related="sale_id.team_id")
	topup_reason = fields.Text('Add On Reason')


	@api.model
	def default_get(self, fields):
		res = super(XfTopUpProductWizard, self).default_get(fields)
		context = dict(self._context or {})
		active_id = context.get('active_id')

		sale = self.env['sale.order'].browse(active_id)
		if sale:
			res.update({'sale_id': sale.id})

		return res

	def action_create_topup_product(self):
		if not self.xf_topup_product_line_ids:
			raise ValidationError('Please add the line first!')

		name = self.sale_id.name + '-A-1'
		current_sale = self.env['sale.order'].search([('is_topup_order','=',True),('topup_sale_id','=',self.sale_id.id)],order='name desc', limit=1)
		# if current_sale:
		# 	last_name = current_sale.name.split('-')
		# 	last_number = last_name[-1]
		# 	new_number = int(last_number) + 1
		# 	name = self.sale_id.name + '-A-' + str(new_number)

		# journal_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_topup_journal_id'))
		journal_id = self.env.company.xf_topup_journal_id.id
		warehouse_id = self.env['stock.warehouse'].sudo().search([('company_id','=',self.env.company.id),('code','=','XTC')], limit=1)
		if self.reason_type == 'addons':
			default_picking_type_id = self.sale_id.warehouse_id.out_type_id
			journal = self.env['account.journal'].search([('type','=','sale')], limit=1)
			if not journal:
				raise ValidationError("Journal for invoice is not found!. Please check the configuration in journal menu.")

			order_line = []
			for sl in self.xf_topup_product_line_ids:
				supply_install_id = self.env['xf.supply.and.installation.type'].sudo().search([('supply_type_id','=',sl.supply_type_id.id),('installation_type_id','=',sl.installation_type_id.id)], limit=1)
				values = {
					'supply_install_id': supply_install_id.id if supply_install_id else False,
					'supply_type_id': sl.supply_type_id.id,
					'installation_type_id': sl.installation_type_id.id,
					'product_id': sl.product_id.id,
					'area': sl.area,
					'line_reason': sl.line_reason,
					'product_uom_qty': sl.quantity,
					'name': self._get_sale_order_line_multiline_description_sale(sl.product_id),
					'product_uom': sl.product_uom.id,
				}
				order_line.append((0,0,values))

			new_sale = self.env['sale.order'].create({
				# 'name': name,
				'partner_id': self.sale_id.partner_id.id,
				'is_topup_order': True,
				'partner_invoice_id': self.sale_id.partner_invoice_id.id,
				'partner_shipping_id': self.sale_id.partner_shipping_id.id,
				'jobsite_address': self.sale_id.jobsite_address,
				'exchange_order_id': self.sale_id.id,
				'delivery_address': self.sale_id.jobsite_address,
				'is_address_same': True,
				# 'installation_date': datetime.now(),
				# 'delivery_date': datetime.now(),
				'date_order': datetime.now(),
				'company_id' : self.env.company.id,
				'validity_date': datetime.now(),
				'topup_sale_id': self.sale_id.id,
				'survey_id': self.sale_id.survey_id.id,
				'warehouse_id': warehouse_id.id or self.sale_id.warehouse_id.id,
				# 'survey_date': self.sale_id.survey_date,
				# 'surveyor_id': self.sale_id.surveyor_id.id,
				# 'driver_id': self.sale_id.driver_id.id,
				# 'installer_ids': self.sale_id.installer_ids,
				'padlock_no': self.sale_id.padlock_no if self.sale_id.padlock_no else False,
				'topup_type': self.reason_type,
				'topup_reason': self.topup_reason,
				'journal_id': journal_id or False,
				'order_line': order_line,
			})
			
			if self.sale_id.padlock_no:
				message = f"Padlock No: {self.sale_id.padlock_no} added from top-up {new_sale.name}"
				new_sale.message_post(body=message)

			for sol in new_sale.order_line:
				sol._compute_price_unit()

			out_of_forecast_lines = new_sale.order_line.filtered(lambda x: x.product_id.product_tmpl_id.virtual_available < x.product_uom_qty)
			if not out_of_forecast_lines:
				new_sale.write({ 
					'delivery_date': datetime.now(),
					'installation_date': datetime.now(),
					# 'survey_date': self.sale_id.survey_date,
					'surveyor_id': self.sale_id.surveyor_id.id,
					'driver_id': self.sale_id.driver_id.id,
					'installer_ids': self.sale_id.installer_ids,
				})
	
				# new_sale.action_confirm()
				if self.sale_id.invoice_ids:
					new_sale._create_invoices()
			new_sale._onchange_partner_id()
		else:
			sale = self.env['sale.order'].create({
				'name': name,
				'partner_id': self.sale_id.partner_id.id,
				'partner_invoice_id': self.sale_id.partner_invoice_id.id,
				'partner_shipping_id': self.sale_id.partner_shipping_id.id,
				'jobsite_address': self.sale_id.jobsite_address,
				'exchange_order_id': self.sale_id.id,
				'delivery_address': self.sale_id.jobsite_address,
				'is_address_same': True,
				# 'installation_date': datetime.now(),
				# 'delivery_date': datetime.now(),
				# 'date_order': datetime.now(),
				'warehouse_id': warehouse_id.id or self.sale_id.warehouse_id.id,
				'survey_id': self.sale_id.survey_id.id,
				'company_id' : self.env.company.id,
				'validity_date': datetime.now(),
				'is_topup_order': True,
				'topup_sale_id': self.sale_id.id,
				'topup_type': self.reason_type,
				'topup_reason': self.topup_reason,
				'journal_id': journal_id or False,
				'order_line': [(0, 0, {
					'product_id': sl.product_id.id,
					'area': sl.area,
					'line_reason': sl.line_reason,
					'product_uom_qty': sl.quantity,
					'name': self._get_sale_order_line_multiline_description_sale(sl.product_id),
					'product_uom': sl.product_uom.id,
					'price_unit': 0,
				}) for sl in self.xf_topup_product_line_ids]
			})
			sale._onchange_partner_id()

		for line in self.xf_topup_product_line_ids:
			moves = self.env['stock.move'].sudo().search([
				('picking_id.picking_type_code','=','internal'),
				('picking_id.state','=','assigned'),
				('product_id','=',line.product_id.id),
				('company_id','=',self.env.company.id),
			]).mapped('picking_id.sale_id')

			sales = self.env['sale.order'].sudo().search([('id','in',moves.ids)])
			
			if sales:
				sales = []
				for sale in sales:
					for line in sale.order_line:
						if line.product_id.product_tmpl_id.virtual_available < line.product_uom_qty and line.product_id.type == 'product':
							sales.append(line.order_id.id)

				sale_to_notify = self.env['sale.order'].search([('id','in',sales)])
				for order in sale_to_notify:
					product_name = ''
					for sol in order.order_line:
						if sol.product_id.product_tmpl_id.virtual_available < sol.product_uom_qty and sol.product_id.type == 'product':
							product_name += sol.product_id.name + ', '
					if product_name.endswith(', '):
						product_name = product_name[:-2]
					summary = "Add On Product"
					note = f"Sales Order {order.name} has added a top-up product: {product_name} with not enough forecast stock.\nPlease unreserve your prepare if the stock is insufficient."

					order.sudo().activity_schedule(
						summary=summary,
						note=note,
						user_id=order.user_id.id,
						sale_id=order.id,
					)

		if self.sale_id.user_id:
			summary = "Add On Product Created"
			note = f"A add on product order has been created for {self.sale_id.name}."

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

		return

	def _get_sale_order_line_multiline_description_sale(self, product):
		if not product:
			raise ValidationError("Please fill in the product first!")

		description = ""
		if product.description_sale:
			description = product.description_sale.strip()
		elif product.description:
			description = product.description.strip()
		else:
			description = product.name.strip()

		description = re.sub('<[^<]+?>', '', description).strip()

		variant_parts = []
		if product.product_template_attribute_value_ids:
			for ptav in product.product_template_attribute_value_ids:
				variant_parts.append(ptav.name)
		
		if variant_parts:
			variant_str = ", ".join(variant_parts)
			return f"{description} ({variant_str})"
		else:
			return description
		
class XfTopUpProductLineWizard(models.TransientModel):
	_name = "xf.top.up.product.line.wizard"
	_description = "Xingfloor Top Up Product Line Wizard"

	xf_topup_product_id = fields.Many2one('xf.top.up.product.wizard',ondelete='cascade')
	product_id = fields.Many2one('product.product', 'Product')
	quantity = fields.Float('Quantity')
	price_unit = fields.Float('Price Unit')
	product_uom = fields.Many2one('uom.uom', 'Unit of Measure')
	virtual_available = fields.Float('Forecast Stock', related="product_id.virtual_available")
	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
	team_id = fields.Many2one('crm.team', related="xf_topup_product_id.team_id")
	supply_type_ids = fields.Many2many('xf.supply.type', related="team_id.supply_type_ids", string="Supply Types")
	product_ids = fields.Many2many('product.product', 'topup_product_rel','topup_id','product_id', compute="_compute_topup_products", store=True, string="Products")
	product_tmpl_id = fields.Many2one('product.template')
	installation_type_ids = fields.Many2many('xf.installation.type', 'topup_installationtype_rel','topup_id','installation_type_id', compute="_compute_product_template", store=True, string="Installation  Types")
	supply_type = fields.Selection(string='Supply Type Selection', related="supply_type_id.supply_type")
	qty_available = fields.Float('On Hand', compute="_compute_onhand", store=True)
	location_id = fields.Many2one('stock.location', 'Location', compute="_compute_onhand", store=True)
	area = fields.Char('Area')
	line_reason = fields.Text('Reason')
	uom_ids = fields.Many2many('uom.uom', 'touchup_uom_rel','touchup_id','uom_id', compute="_compute_uom_ids")

	@api.depends('product_id')
	def _compute_uom_ids(self):
		for line in self:
			if line.product_id:
				uom_ids = line.product_id.uom_id.category_id.uom_ids
				line.uom_ids = uom_ids
			else:
				line.uom_ids = False

	@api.depends('product_id', 'xf_topup_product_id.sale_id','xf_topup_product_id.sale_id.warehouse_id')
	def _compute_onhand(self):
		for record in self:
			if record.product_id and record.xf_topup_product_id.sale_id and record.xf_topup_product_id.sale_id.warehouse_id:
				record.location_id = record.xf_topup_product_id.sale_id.warehouse_id.lot_stock_id

				quants = self.env['stock.quant'].sudo().search([('product_id','=',record.product_id.id),('location_id','=',record.xf_topup_product_id.sale_id.warehouse_id.lot_stock_id.id),('company_id','=',self.env.company.id)])
				if quants:
					qty_available = 0
					for quant in quants:
						qty_available += quant.inventory_quantity_auto_apply
					record.qty_available = qty_available
				else:
					record.qty_available = 0
			else:
				record.qty_available = 0
				record.location_id = False

	@api.depends('installation_type_id')
	def _compute_topup_products(self):
		for line in self:
			if line.installation_type_id:
				producttmpls = self.env['product.template'].search([('type', '=', 'product'),('virtual_available','>',0),('installation_type_ids','in',[line.installation_type_id.id])])
				products = self.env['product.product'].search([('product_tmpl_id','in',producttmpls.ids)])
				line.product_ids = products
			else:
				producttmpls = self.env['product.template'].search([('type', '=', 'product')])
				products = self.env['product.product'].search([('product_tmpl_id','in',producttmpls.ids)])
				line.product_ids = products

	@api.depends('product_id','product_id.product_tmpl_id')
	def _compute_product_template(self):
		if self.product_id and self.product_id.product_tmpl_id:
			self.installation_type_ids = self.product_id.product_tmpl_id.installation_type_ids
		else:
			installation_types = self.env['xf.installation.type'].search([])
			self.installation_type_ids = installation_types

	@api.onchange('product_id')
	def onchange_product_id(self):
		if self.product_id:
			self.product_uom = self.product_id.uom_id
		else:
			self.product_uom = False


	@api.onchange('installation_type_id')
	def onchange_installation_type(self):
		if self.installation_type_id:
			product_tmpl = self.product_id
			return {'domain': {'product_id': [('type', '=', 'product'),('virtual_available','>',0),('installation_type_ids','in',[self.installation_type_id.id])]}}
		else:
			return {'domain': {'product_id': [('type', '=', 'product'),('virtual_available','>',0)]}}


	@api.onchange('team_id')
	def onchange_team_id(self):
		if self.team_id:
			return {'domain': {'supply_type_id': [('id', 'in', self.team_id.supply_type_ids.ids)]}}