from odoo import api, fields, models
from odoo.fields import Command
from odoo.exceptions import UserError, ValidationError

class ProductTemplate(models.Model):
	_inherit = 'product.template'

	wo_qty = fields.Float('WO Qty', compute="_compute_tmpl_wo_qty", store=True, tracking=True)
	qo_qty = fields.Float('QO Qty', compute="_compute_tmpl_qo_qty", store=True, tracking=True)
	sales_line_ids = fields.One2many('sale.order.line','product_template_id', string="Sale Lines")
	xf_project_task_material_ids = fields.One2many('xingfloor.project.task.material','product_tmpl_id')
	pricelist_item_ids = fields.One2many('product.pricelist.item', 'product_tmpl_id', domain= lambda self: self.default_get_domain_pricelist_item(), copy=True)
	# installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
	installation_type_ids = fields.Many2many('xf.installation.type', 'installation_product_rel','installationtype_id','product_id', string="Installation Types", compute="_compute_installation_type_ids", store=True)
	default_installation_type_id = fields.Many2one('xf.installation.type', string="Default Installation Type")
	installation_type_pricelist_ids = fields.One2many('xf.installation.type.pricelist', 'product_tmpl_id', string="Installation Pricelist")
	xf_show_product_in_scheduler = fields.Boolean(string="Show product in scheduler calender", help="Indicate 'FE leveling' and 'Trim door' as yes")
	is_hide_from_report = fields.Boolean(string="Hide From Pre Report")
	is_unit_price_zero = fields.Boolean(string="Is Unit Price Zero", store=True)
	is_reach_minimum_qty = fields.Boolean(string="Is Reach Minimun Qty", compute="_compute_is_reach_minimun_qty")
	sales_reference_uom_id = fields.Many2one('uom.uom', 'Sales Reference UoM', compute="_compute_sales_reference_uom_id", store=True, readonly=False)
	sales_reference_uom_ids = fields.Many2many('uom.uom', string='Sales Reference UoMs', compute="_compute_sales_reference_uom_ids")
	xf_labour_fee_config_ids = fields.One2many('xf.labour.fee.configuration', 'product_tmpl_id',string="Product Labour Fee Configuration")
	supply_install_ids = fields.Many2many('xf.supply.and.installation.type', 'xf_supply_install_product_rel','xf_supply_install_id','product_tmpl_id', compute="_compute_installation_type_ids", store=True)
	installation_group_ids = fields.Many2many('xf.installation.group', string="Installation Groups", compute="_compute_installation_group_ids", store=True)
	output_qty = fields.Float('Output Qty', compute="_compute_output_qty", store=True)
	reserve_qty = fields.Float('Reserve Qty', compute="_compute_reserve_qty", store=True)
	balance_qty = fields.Float('Balance Qty', compute="_compute_balance_qty", store=True)

	@api.depends('qty_available','reserve_qty')
	def _compute_balance_qty(self):
		for product in self:
			balance_qty = product.qty_available - product.reserve_qty
			product.balance_qty = balance_qty

	xf_soft_reservation_qty = fields.Float(compute='_compute_xf_soft_reservation_qty', string='Soft Reservations')

	def _compute_xf_soft_reservation_qty(self):
		for product in self:
			reservations = self.env['xf.soft.reservation'].sudo().search([
				('product_id.product_tmpl_id', '=', product.id)
			])
			product.xf_soft_reservation_qty = sum(reservations.mapped('reserve_qty'))

	def action_view_soft_reservations(self):
		self.ensure_one()
		return {
			'name': 'Soft Reservations',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.soft.reservation',
			'view_mode': 'tree',
			'domain': [('product_id.product_tmpl_id', '=', self.id)],
			'context': {'default_product_id': self.product_variant_id.id if self.product_variant_id else False},
			'target': 'current'
		}

	def action_show_incoming_order(self):
		self.ensure_one()
		purchases = self.env['purchase.order.line'].sudo().search([
			('company_id','=',self.env.company.id),
			('product_id.product_tmpl_id','=',self.id),
			('state','=','purchase')
		])
		
		filtered_purchases = purchases.filtered(lambda x: x.qty_received < x.product_uom_qty)
		lines = []
		for line in filtered_purchases:
			remaining_incoming = line.product_uom_qty - line.qty_received
			values = {
				'purchase_id': line.order_id.id,
				'product_id': line.product_id.id,
				'quantity': remaining_incoming,
				'uom_id': line.product_uom.id,
				'date_planned': line.date_planned,
				'qty_received': line.qty_received
			}
			lines.append((0,0,values))

		wiz = self.env['xf.show.incoming.order.wizard'].create({'xf_incoming_order_line_wiz_ids': lines})
		return {
			'name': 'Purchase Orders',
			'type': 'ir.actions.act_window',
			'view_mode': 'form',
			'res_model': 'xf.show.incoming.order.wizard',
			'target': 'new',
			'res_id': wiz.id
		}


	@api.depends('sales_line_ids','sales_line_ids.product_uom_qty','sales_line_ids.state')
	def _compute_reserve_qty(self):
		for product in self:
			qty = 0
			if product.sales_line_ids:
				uom_ref = product.uom_id.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
				reserved_lines = product.sales_line_ids.filtered(lambda x: x.order_id.is_reserve_order and x.order_id.active)
				for sol in reserved_lines:
					product_uom_qty = sol.original_quantity or sol.product_uom_qty
					converted_qty = product_uom_qty
					if sol.product_uom.uom_type != 'reference' and uom_ref:
						converted_qty = sol.product_uom._compute_quantity(product_uom_qty, uom_ref)
					qty += converted_qty

			product.reserve_qty = qty

	@api.depends('qty_available', 'virtual_available')
	def _compute_output_qty(self):
		warehouse = self.env['stock.warehouse'].sudo().search([('active', '=', True)], limit=1)
		output_location = warehouse.wh_output_stock_loc_id if warehouse else False

		for product in self:
			if not output_location:
				product.output_qty = 0
				continue

			data = self.env['stock.quant'].sudo().read_group(
				domain=[('location_id', '=', output_location.id),
						('product_id.product_tmpl_id', '=', product.id)],
				fields=['inventory_quantity_auto_apply:sum'],
				groupby=[]
			)
			product.output_qty = data[0]['inventory_quantity_auto_apply'] if data else 0




	@api.depends('categ_id','categ_id.installation_group_ids')
	def _compute_installation_group_ids(self):
		for product in self:
			if product.categ_id and product.categ_id.installation_group_ids:
				product.installation_group_ids = product.categ_id.installation_group_ids
			else:
				product.installation_group_ids = False


	@api.depends('uom_id')
	def _compute_sales_reference_uom_id(self):
		for rec in self:
			uom_ids = self.uom_id.category_id.uom_ids.ids
			new_uom = self.env['uom.uom'].sudo().search([
				('is_sales_reference_uom_id', '=', True),
				('id', 'in', uom_ids )
				], limit=1)
			rec.sales_reference_uom_id = new_uom if new_uom else rec.uom_id

	def assign_pricelist_sequence(self):
		products = self.env['product.template'].sudo().search([])
		for product in products:
			sequence = 10
			for price in product.pricelist_item_ids:
				sequence += 1
				price.sequence = sequence
		return

	def action_get_cost_price(self):
		products = self.env['product.product'].search([('active','=',True),('seller_ids','!=',[]),('purchase_ok','=',True),('pricelist_item_ids','!=',[])])
		for product in products:
			prices = product.pricelist_item_ids.mapped('fixed_price')
			highest_price = max(prices) if prices else 0
			cost = highest_price * 80 / 100
			for seller in product.seller_ids:
				seller.write({'price': cost})
		return

	def default_get_context_pricelist(self):
		context = {'is_pricelist_item': True}
		return context
	
	def default_get_domain_pricelist_item(self):
		domain = []
		context = self.env.context
		user = self.env.user
		user_type = user.xf_user_type_ids.mapped('type')
		if context.get('default_detailed_type') == 'product' and user_type and 'salesperson' in user_type:
			if user.has_group("xingfloor_custom.xf_group_salesperson_1"):
				supply_type_ids = self.env['xf.supply.type'].search([('supply_type','in',['supply_install_a','supply_only_a'])])
				domain = [('supply_type_id','in',supply_type_ids.ids)]
			if user.has_group("xingfloor_custom.xf_group_salesperson_2"):
				supply_type_ids = self.env['xf.supply.type'].search([('supply_type','in',['supply_install_b','supply_only_b'])])
				domain = [('supply_type_id','in',supply_type_ids.ids)]
		return domain

	# @api.depends('reordering_min_qty', 'reordering_max_qty')
	def _compute_is_reach_minimun_qty(self):
		res = {k: {'reordering_min_qty': 0} for k in self.ids}
		product_data = self.env['stock.warehouse.orderpoint']._read_group([('product_id.product_tmpl_id', 'in', self.ids), ('trigger', '=', 'manual')], ['product_id'], ['__count', 'product_min_qty:sum', 'product_max_qty:sum'])
		
		for product, count, product_min_qty, product_max_qty in product_data:
			product_tmpl_id = product.product_tmpl_id.id
			res[product_tmpl_id]['reordering_min_qty'] = product_min_qty
			
		for template in self:
			template.is_reach_minimum_qty = res[template.id]['reordering_min_qty'] > template.qty_available
	 
	@api.depends('pricelist_item_ids','pricelist_item_ids.installation_type_id', 'pricelist_item_ids.supply_type_id')
	def _compute_installation_type_ids(self):
		for product in self:
			if product.pricelist_item_ids:
				installation_type_ids = product.pricelist_item_ids.mapped('installation_type_id')
				product.installation_type_ids = installation_type_ids

				supply_install_types = self.env['xf.supply.and.installation.type']
				for pricelist in product.pricelist_item_ids:
					supply_install_types += self.env['xf.supply.and.installation.type'].search([('supply_type_id','=',pricelist.supply_type_id.id),('installation_type_id','=',pricelist.installation_type_id.id)])
				product.supply_install_ids = supply_install_types
			else:
				product.installation_type_ids = False
				product.supply_install_ids = False

	@api.depends('sales_line_ids','sales_line_ids.order_id.state')
	def _compute_tmpl_qo_qty(self):
		for product in self:
			if product.sales_line_ids:
				sales_line_ids = product.sales_line_ids.filtered(lambda x: x.order_id.state in ['draft','sent'] and x.product_template_id.id == product.id)
				sale_qty = 0
				for line in sales_line_ids:
					converted_qty = 0
					actual_qty = line.original_quantity or line.product_uom_qty
					if line.product_uom.category_id.id != product.uom_id.category_id.id:
						pass
					else:
						if line.product_uom.id == product.uom_id.id:
							converted_qty = actual_qty
						else:
							converted_qty = line.product_uom._compute_quantity(actual_qty, product.uom_id)
					sale_qty += converted_qty
				product.qo_qty = sale_qty
			else:
				product.qo_qty = 0

	@api.depends('xf_project_task_material_ids','xf_project_task_material_ids.project_task_id.state','xf_project_task_material_ids.quantity')
	def _compute_tmpl_wo_qty(self):
		for product in self:
			if product.xf_project_task_material_ids:
				xf_project_task_material_ids = product.xf_project_task_material_ids.filtered(lambda x: x.project_task_id.state in ['01_in_progress','05_posted'] and x.product_tmpl_id.id == product.id)
				wo_qty = 0
				for line in xf_project_task_material_ids:
					wo_qty += line.quantity
				product.wo_qty = wo_qty
			else:
				product.wo_qty = 0
	
	# @api.depends('type')
	# def _compute_invoice_policy(self):
	# 	self.invoice_policy = 'delivery'
		
	def copy(self, default=None):
		if default is None:
			default = {}
			
		price_list = [
			line.copy_data()[0]
			for line in self.pricelist_item_ids
		]
		
		new_pricelist = self.env['product.pricelist.item'].sudo().create(price_list)
		
		new_product = super().copy(default=default)
		new_pricelist.write({ 'product_tmpl_id': new_product.id })
	   
		return new_product

	@api.depends('uom_id', 'sales_reference_uom_id')
	def _compute_sales_reference_uom_ids(self):
		for uom in self:
			uom.sales_reference_uom_ids = uom.uom_id.category_id.uom_ids.ids
