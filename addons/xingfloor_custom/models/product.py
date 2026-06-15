from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

class ProductProduct(models.Model):
	_inherit = 'product.product'

	wo_qty = fields.Float('WO Qty', tracking=True, compute="_compute_wo_qty", store=True)
	qo_qty = fields.Float('QO Qty', tracking=True, compute="_compute_qo_qty", store=True)
	sales_line_ids = fields.One2many('sale.order.line','product_id', string="Sale Lines")
	xf_project_task_material_ids = fields.One2many('xingfloor.project.task.material','product_tmpl_id')
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
	is_reach_minimum_qty = fields.Boolean(string="Is Reach Minimun Qty", compute="_compute_is_reach_minimun_qty")
	default_installation_type_id = fields.Many2one('xf.installation.type', string="Default Installation Type")
	supply_install_type_id = fields.Many2one('xf.supply.and.installation.type', 'Supply & Install Type')
	output_qty = fields.Float('Output Qty', compute="_compute_output_qty", store=True)
	reserve_qty = fields.Float('Reserve Qty', compute="_compute_reserve_qty", store=True)
	balance_qty = fields.Float('Balance Qty', compute="_compute_balance_qty", store=True)

	@api.depends('qty_available','reserve_qty')
	def _compute_balance_qty(self):
		for product in self:
			balance_qty = product.qty_available - product.reserve_qty
			product.balance_qty = balance_qty

	def action_show_incoming_order(self):
		self.ensure_one()
		purchases = self.env['purchase.order.line'].sudo().search([
			('company_id','=',self.env.company.id),
			('product_id','=',self.id),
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
						('product_id', '=', product.id)],
				fields=['inventory_quantity_auto_apply:sum'],
				groupby=[]
			)
			product.output_qty = data[0]['inventory_quantity_auto_apply'] if data else 0

	@api.depends('sales_line_ids', 'sales_line_ids.order_id.state')
	def _compute_qo_qty(self):
		for product in self:
			if product.sales_line_ids:
				sales_line_ids = product.sales_line_ids.filtered(lambda x: x.order_id.state in ['draft','sent'] and x.product_id.id == product.id)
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
	def _compute_wo_qty(self):
		for product in self:
			if product.xf_project_task_material_ids:
				xf_project_task_material_ids = product.xf_project_task_material_ids.filtered(lambda x: x.project_task_id.state in ['01_in_progress','05_posted'] and x.product_id.id == product.id)
				wo_qty = 0
				for line in xf_project_task_material_ids:
					wo_qty += line.quantity
				product.wo_qty = wo_qty
			else:
				product.wo_qty = 0
	
	# @api.depends('virtual_available', 'reordering_min_qty')
	def _compute_is_reach_minimun_qty(self):
		read_group_res = self.env['stock.warehouse.orderpoint']._read_group(
			[('product_id', 'in', self.ids), ('trigger', '=', 'manual')],
			['product_id'],
			['__count', 'product_min_qty:sum', 'product_max_qty:sum'])
		mapped_res = {product: aggregates for product, *aggregates in read_group_res}
		
		for product in self:
			count, product_min_qty_sum, product_max_qty_sum = mapped_res.get(product._origin, (0, 0, 0))
			product.is_reach_minimum_qty = product_min_qty_sum > product.qty_available
			
	def action_xf_product_forecast_report(self):
		self.ensure_one()
		action = self.env["ir.actions.actions"]._for_xml_id("xingfloor_custom.stock_forecasted_product_product_action")
		return action