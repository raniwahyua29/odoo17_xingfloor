from odoo import models, fields, api
from odoo.exceptions import ValidationError

class XfIncreasePrepareQuantityWizard(models.TransientModel):
	_name = "xf.increase.prepare.quantity.wizard"
	_description = 'Xingfloor Increase Prepare Quantity Wizard'

	increase_reason = fields.Text('Reason')
	picking_id = fields.Many2one('stock.picking', 'Picking')
	move_ids = fields.Many2many('stock.move', string="Moves")
	xf_increase_prep_qty_line_wiz_ids = fields.One2many('xf.increase.prepare.quantity.line.wizard','xf_increase_prep_qty_wiz_id')
	products = fields.Many2many('product.product', compute="_compute_products", store=True)

	@api.depends('xf_increase_prep_qty_line_wiz_ids','xf_increase_prep_qty_line_wiz_ids.product_id')   
	def _compute_products(self):
		if self.xf_increase_prep_qty_line_wiz_ids:
			products = self.xf_increase_prep_qty_line_wiz_ids.mapped('product_id')
			self.products = products
		else:
			self.products = False


	def confirm_increase_quantity(self):
		if not self.increase_reason:
			raise ValidationError("Please input the reason first!")

		self.picking_id.sudo().write({'increase_reason': self.increase_reason})

		delivery = self.env['stock.picking']
		prepare = self.env['stock.picking']
		destination_picking = self.env['stock.picking']
		if self.xf_increase_prep_qty_line_wiz_ids:
			destination_move = self.xf_increase_prep_qty_line_wiz_ids[0].move_id.move_dest_ids
			if destination_move:
				destination_picking = destination_move[0].picking_id

		for line in self.xf_increase_prep_qty_line_wiz_ids:
			if line.quantity < line.product_uom_qty:
				raise ValidationError("You cannot input quantity less than the demand quantity")

			if line.move_id:
				if line.xf_increase_prep_qty_multipleline_wiz_ids:
					delivery = line.xf_increase_prep_qty_multipleline_wiz_ids[0].move_id.picking_id
					for multiple in line.xf_increase_prep_qty_multipleline_wiz_ids:
						if multiple.quantity > multiple.product_uom_qty:
							print(multiple.move_id.picking_id.name, '/destination_picking..................')
							multiple.move_id.with_context(is_increase=True).sudo().write({'product_uom_qty': multiple.quantity})


				if line.quantity > line.product_uom_qty:
					line.move_id.with_context(is_increase=True).sudo().write({'product_uom_qty': line.quantity, 'quantity': line.quantity})
					if not line.xf_increase_prep_qty_multipleline_wiz_ids and len(line.move_id.move_dest_ids) == 1:
						line.move_id.move_dest_ids[0].with_context(is_increase=True).sudo().write({'product_uom_qty': line.quantity})


				prepare = self.xf_increase_prep_qty_line_wiz_ids[0].move_id.picking_id
			else:
				# destination_move = move
				if destination_picking:
					new_prepare = self.env['stock.move'].sudo().create({
						'product_id': line.product_id.id,
						'product_uom_qty': line.product_uom_qty,
						'quantity': line.quantity,
						'picking_id': self.picking_id.id,
						'location_id': self.picking_id.location_id.id,
						'location_dest_id': self.picking_id.location_dest_id.id,
						'name': line.product_id.name,
					})

					new_picking = self.env['stock.move'].sudo().create({
						'product_id': line.product_id.id,
						'product_uom_qty': line.product_uom_qty,
						'picking_id': destination_picking.id,
						'location_id': destination_picking.location_id.id,
						'location_dest_id': destination_picking.location_dest_id.id,
						'name': line.product_id.name,
					})

					new_prepare.write({'move_dest_ids': new_picking})
					new_picking.write({'move_orig_ids': new_prepare})


		body = f"The delivery quantity has been increased."
		if delivery:
			delivery.message_post(body=body)
		if prepare:
			prepare.message_post(body=body)

			# sale_line = line.move_id.picking_id.sale_id.order_line.filtered(lambda x: x.product_id.id == line.product_id.id and x.product_uom_qty == line.product_uom_qty)[:1]
			# if sale_line:
			#     # sale_line.with_context(is_increase=True).sudo().write({'product_uom_qty': line.quantity})
			#     if line.move_id.move_orig_ids:
			#         move_lines = line.move_id.picking_id.move_ids_without_package.filtered(lambda x: x.product_id.id == line.move_id.product_id.id)
			#         pick_qty = 0
			#         for mv in move_lines:
			#             pick_qty += mv.product_uom_qty

			#         move_origin = line.move_id.move_orig_ids[0]
			#         if move_origin.picking_id.state not in ['cancel','done']:
			#             move_origin.write({'product_uom_qty': pick_qty, 'quantity': pick_qty})

		return


class XfIncreasePrepareQuantityLineWizard(models.TransientModel):
	_name = "xf.increase.prepare.quantity.line.wizard"
	_description = 'Xingfloor Increase Prepare Quantity Line Wizard'

	product_id = fields.Many2one('product.product', 'Product')
	product_uom_qty = fields.Float('Demand')
	quantity = fields.Float('Quantity', compute="_compute_quantity", store=True)
	xf_increase_prep_qty_wiz_id = fields.Many2one('xf.increase.prepare.quantity.wizard')
	move_id = fields.Many2one('stock.move', 'Move')
	sale_line_id = fields.Many2one('sale.order.line', 'Sale Line')
	xf_increase_prep_qty_multipleline_wiz_ids = fields.One2many('xf.increase.prepare.quantity.multiple.line.wizard', 'xf_increase_prep_qty_line_wiz_id')
	dest_move_ids = fields.Many2many('stock.move', string="Destination Moves")
	sale_linked = fields.Boolean('Linked', compute="_compute_sale_linked")


	@api.depends('xf_increase_prep_qty_multipleline_wiz_ids','xf_increase_prep_qty_multipleline_wiz_ids.quantity')
	def _compute_quantity(self):
		for line in self:
			if line.xf_increase_prep_qty_multipleline_wiz_ids:
				quantity = 0
				zero_lines = line.xf_increase_prep_qty_multipleline_wiz_ids.filtered(lambda x: x.quantity == 0)
				for dest in line.xf_increase_prep_qty_multipleline_wiz_ids:
					if len(zero_lines) == len(line.xf_increase_prep_qty_multipleline_wiz_ids):
						quantity += dest.product_uom_qty
					else:
						quantity += dest.quantity
				line.quantity = quantity
			else:
				line.quantity = line.product_uom_qty

	@api.onchange('product_uom_qty')
	def onchange_demand(self):
		if self.product_uom_qty:
			self.quantity = self.product_uom_qty

	@api.depends('move_id','move_id.move_dest_ids','move_id.move_dest_ids.sale_line_id')
	def _compute_sale_linked(self):
		for data in self:
			sale_linked = False
			if data.move_id and data.dest_move_ids:
				sale_linked = data.dest_move_ids.filtered(lambda x: x.sale_line_id)

			data.sale_linked = sale_linked



class XfIncreasePrepareQuantityMultipleLineWizard(models.TransientModel):
	_name = "xf.increase.prepare.quantity.multiple.line.wizard"
	_description = 'Xingfloor Increase Prepare Quantity Multiple Line Wizard'

	xf_increase_prep_qty_line_wiz_id = fields.Many2one('xf.increase.prepare.quantity.line.wizard', 'Parent')
	product_id = fields.Many2one('product.product', 'Product')
	product_uom_qty = fields.Float('Demand')
	quantity = fields.Float('Quantity')
	xf_increase_prep_qty_wiz_id = fields.Many2one('xf.increase.prepare.quantity.wizard')
	move_id = fields.Many2one('stock.move', 'Move')
	sale_line_id = fields.Many2one('sale.order.line', 'Sale Line')