from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from datetime import datetime
from collections import defaultdict
from dateutil.relativedelta import relativedelta

class XfSelfCollectWizard(models.TransientModel):
	_name = "xf.self.collect.wizard"
	_description = "Xingfloor Self Collect Wizard"

	sale_id = fields.Many2one('sale.order', 'Sale Order')
	xf_self_collect_line_wiz_ids = fields.One2many('xf.self.collect.line.wizard','xf_self_collect_wiz_id')
	move_ids = fields.Many2many('stock.move', 'xf_selfcollect_move_rel','xf_selfcollect_id','move_id', string="Stock Move")


	def action_collect_all(self):
		for line in self.xf_self_collect_line_wiz_ids:
			line.is_self_collect = True
			line.onchange_self_collect()

		return {
			'type': 'ir.actions.act_window',
			'name': 'Self Collect',
			'res_model': 'xf.self.collect.wizard',
			'res_id': self.id,
			'view_mode': 'form',
			'target': 'new',
		}

	def action_undo_self_collect(self):
		if not self.sale_id.is_self_collect:
			raise ValidationError("Sorry, the sales order is not under self collect.")
		if self.sale_id:
			if self.sale_id.state == 'sale':
				sale = self.env['sale.order'].browse(self.sale_id.id)
				self.sale_id.with_context(skip_tax_validation=True).write({'is_self_collect': False})
				for pick in sale.picking_ids:
					pick.with_context(skip_tax_validation=True).action_cancel()
				# sale.with_context(skip_tax_validation=True).action_cancel()
				sale.with_context(skip_tax_validation=True).action_draft()
				sale.with_context(skip_tax_validation=True).write({'state': 'draft'})
				sale.with_context(skip_tax_validation=True, skip_planning=True).action_confirm()
				for sol in sale.order_line:
					sol.with_context(skip_tax_validation=True).write({'route_id': False})

				# Auto create delivery planning again
				if sale.delivery_date and (sale.so_state != 'draft' or sale.state == 'sale' or sale.is_reserve_order):
					start_datetime = sale.delivery_date
					end_datetime = sale.delivery_date_to or (start_datetime + relativedelta(hours=2))
					delivery_pickings = sale.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ['done','cancel'])
					for pick in delivery_pickings:
						if not pick.planning_id:
							pick.create_delivery_planning(pick, start_datetime, end_datetime)
					if not delivery_pickings:
						contact = ''
						if sale.attention and sale.phone_attention:
							contact = f"{sale.attention} ({sale.phone_attention})"
						elif sale.attention:
							contact = f"{sale.attention}"
						elif sale.phone_attention:
							contact = f"{sale.phone_attention}"
						else:
							contact = '-'

						sqft_area = ''
						code = ''
						for line in sale.order_line:
							if line.product_id:
								sqft = line.sqft or '-'
								area = line.area or '-'
								sqft_area += f", {sqft}/{area}"
								code += f"{line.product_id.display_name}, "
						if code.endswith(', '):
							code = code[:-2]
						if sqft_area.startswith(', '):
							sqft_area = sqft_area[2:]

						self.env['planning.slot'].sudo().create({
							'start_datetime': start_datetime,
							'end_datetime': end_datetime,
							'user_id': 'delivery',
							'sale_id': sale.id,
							'name': sale.name,
							'is_delivery': True,
							'is_installation': False,
							'role_id': self.env.company.book_role_id.id,
							'state': 'published',
							'date_type': 'delivery',
							'task_id': False,
							'picking_id': False,
							'is_manual': True,
							'contact': contact,
							'site_address': sale.delivery_address,
							'salesperson_id': sale.user_id.id,
							'customer_id': sale.partner_id.id,
							'padlock_no': sale.padlock_no,
							'directions': sale.laying_direction,
							'trim_door': sale.trim_door,
							'protection_sheet': sale.protection_sheet,
							'house_type': sale.house_type,
							'code': code,
							'sqft_area': sqft_area,
						})

			else:
				self.sale_id.with_context(skip_tax_validation=True).write({'is_self_collect': False})
				for sol in self.sale_id.order_line:
					sol.with_context(skip_tax_validation=True).write({'is_self_collect': False, 'self_collect_qty': 0})
				
				sale = self.env['sale.order'].browse(self.sale_id.id)
				if sale.delivery_date and (sale.so_state != 'draft' or sale.state == 'sale' or sale.is_reserve_order):
					start_datetime = sale.delivery_date
					end_datetime = sale.delivery_date_to or (start_datetime + relativedelta(hours=2))
					delivery_pickings = sale.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ['done','cancel'])
					for pick in delivery_pickings:
						if not pick.planning_id:
							pick.create_delivery_planning(pick, start_datetime, end_datetime)
					if not delivery_pickings:
						contact = ''
						if sale.attention and sale.phone_attention:
							contact = f"{sale.attention} ({sale.phone_attention})"
						elif sale.attention:
							contact = f"{sale.attention}"
						elif sale.phone_attention:
							contact = f"{sale.phone_attention}"
						else:
							contact = '-'

						sqft_area = ''
						code = ''
						for line in sale.order_line:
							if line.product_id:
								sqft = line.sqft or '-'
								area = line.area or '-'
								sqft_area += f", {sqft}/{area}"
								code += f"{line.product_id.display_name}, "
						if code.endswith(', '):
							code = code[:-2]
						if sqft_area.startswith(', '):
							sqft_area = sqft_area[2:]

						self.env['planning.slot'].sudo().create({
							'start_datetime': start_datetime,
							'end_datetime': end_datetime,
							'user_id': False,
							'sale_id': sale.id,
							'name': sale.name,
							'is_delivery': True,
							'is_installation': False,
							'role_id': self.env.company.book_role_id.id,
							'state': 'published',
							'date_type': 'delivery',
							'task_id': False,
							'picking_id': False,
							'is_manual': True,
							'contact': contact,
							'site_address': sale.delivery_address,
							'salesperson_id': sale.user_id.id,
							'customer_id': sale.partner_id.id,
							'padlock_no': sale.padlock_no,
							'directions': sale.laying_direction,
							'trim_door': sale.trim_door,
							'protection_sheet': sale.protection_sheet,
							'house_type': sale.house_type,
							'code': code,
							'sqft_area': sqft_area,
						})
		return

	def action_confirm_self_collect(self):
		if self.sale_id.is_self_collect:
			raise ValidationError("This sales order has been set as self collect")

		self.sale_id.with_context(skip_tax_validation=True).write({'is_self_collect': True})
		if self.sale_id.state == 'sale':
			# for line in self.xf_self_collect_line_wiz_ids:
			# 	line.sale_line_id.write({'self_collect_qty': line.self_collect_qty})
			# 	line.sale_line_id.onchange_is_self_collect()

			# grouped_data = defaultdict(float)
			# for sol in self.sale_id.order_line:
			# 	sol_self_collect = sol.self_collect_qty
			# 	product_id = sol.product_id.id

			# 	remaining_qty = sol.self_collect_qty - sol.qty_delivered
			# 	if remaining_qty > 0:
			# 		base_qty = sol.product_uom._compute_quantity(remaining_qty, sol.product_id.uom_id)
			# 		grouped_data[product_id] += base_qty

			# for pick in self.sale_id.picking_ids.filtered(lambda x: x.picking_type_code == 'internal' and x.state not in ['done', 'cancel']):
			# 	for move in pick.move_ids_without_package:
			# 		product_id = move.product_id.id
			# 		if product_id in grouped_data:
			# 			if grouped_data[product_id] > 0:
			# 				converted_qty = move.product_id.uom_id._compute_quantity(grouped_data[product_id], move.product_uom)
			# 				move.write({'self_collect_qty': converted_qty, 'prepared_qty': converted_qty, 'quantity': converted_qty})
			# 			else:
			# 				move.write({'self_collect_qty': 0, 'prepared_qty': 0, 'quantity': 0})
			# 		else:
			# 			move.write({'self_collect_qty': 0, 'prepared_qty': 0, 'quantity': 0})

			self_collect_route = self.env['stock.route'].sudo().search([('company_id','=',self.env.company.id),('is_self_collect','=',True)], limit=1)
			if not self_collect_route:
				raise ValidationError("Sorry, self collect route not found. Please check your route configuration")

			done_pickings = self.sale_id.picking_ids.filtered(lambda x: x.state == 'done')
			if done_pickings:
				raise ValidationError("You cannot enable self collect because some items have already been delivered or processed.")

			sale = self.env['sale.order'].browse(self.sale_id.id)
			for pick in sale.picking_ids:
				if pick.state != 'cancel':
					pick.with_context(skip_tax_validation=True).action_cancel()
			# sale.with_context(skip_tax_validation=True).action_cancel()
			sale.with_context(skip_tax_validation=True).action_draft()
			sale.with_context(skip_tax_validation=True).write({'state': 'draft'})
			for sol in sale.order_line:
				sol.with_context(skip_tax_validation=True).write({'route_id': self_collect_route.id})
			sale.with_context(skip_tax_validation=True, skip_planning=True).action_confirm()
		else:
			for line in self.xf_self_collect_line_wiz_ids:
				line.sale_line_id.write({'self_collect_qty': line.self_collect_qty})


		planning_exists = self.env['planning.slot'].sudo().search([('sale_id','=',self.sale_id.id),('is_delivery','=',True)])
		for pln in planning_exists:
			pln.sudo().unlink()
		return
	# def action_confirm_self_collect(self):
		# picking_list = []
		# zero_qty = self.xf_self_collect_line_wiz_ids.filtered(lambda x: x.is_self_collect == True and x.quantity == 0)
		# if zero_qty:
		# 	raise ValidationError("Please input the self collect quantity.")

		# for collect_line in self.xf_self_collect_line_wiz_ids:
		# 	if collect_line.quantity > collect_line.product_uom_qty:
		# 		raise ValidationError("You cannot set the quantity more than the demand quantity")

		# 	collect_line.move_id.write({
		# 		'quantity': collect_line.quantity,
		# 		'is_self_collect': collect_line.is_self_collect,
		# 	})

		# 	picking_list.append(collect_line.picking_id.id)

		# pickings = self.env['stock.picking'].search([('id','in',picking_list)])
		# for picking in pickings:
		# 	if picking.state not in ['cancel','done']:
		# 		len_line = []
		# 		for move in self.xf_self_collect_line_wiz_ids:
		# 			if move.is_self_collect and move.product_uom_qty == move.quantity:
		# 				len_line.append(move.id)
		# 			else:
		# 				pass

		# 		len_move_ids = len(picking.move_ids_without_package)
		# 		len_self_collect = len(len_line)

		# 		if picking.products_availability != 'Available':
		# 			raise ValidationError("This picking have product availability on "+ str(picking.products_availability))

		# 		if len_move_ids == len_self_collect:
		# 			if picking.state != 'assigned':
		# 				picking.write({'state': 'assigned'})
		# 			picking.with_company(self.env.company.id).action_confirm()
		# 			picking.with_company(self.env.company.id).action_assign()
		# 			picking.with_company(self.env.company.id).button_validate()

		# 			if self.sale_id.tasks_ids:
		# 				for task in self.sale_id.tasks_ids:
		# 					for material in task.xingfloor_project_task_materials_ids:
		# 						material.write({'is_self_collect': True})

		# 					stage_id = self.env['project.task.type'].search([('name','=','Done')], limit=1)
		# 					if stage_id:
		# 						task.write({'state': '1_done', 'stage_id': stage_id.id})
		# 					else:
		# 						task.write({'state': '1_done'})

		# 			if self.sale_id:
		# 				delivery_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_fee_product_id'))
		# 				if not delivery_product:
		# 					raise ValidationError("Delivery fee product is not defined!")

		# 				delivery_fee_lines = self.sale_id.order_line.filtered(lambda x: x.product_id.id == delivery_product)
		# 				for order_line in delivery_fee_lines:
		# 					order_line.write({'price_unit': 0})

		# 			for line in self.xf_self_collect_line_wiz_ids:
		# 				if line.is_self_collect and line.product_id.id == line.sale_line_id.product_id.id:
		# 					if line.sale_line_id.is_self_collect and line.sale_line_id.self_collect_qty > 0:
		# 						self_collect_qty = line.sale_line_id.self_collect_qty + line.quantity
		# 						line.sale_line_id.write({'is_self_collect': True, 'self_collect_qty': self_collect_qty})
		# 					else:
		# 						line.sale_line_id.write({'is_self_collect': True, 'self_collect_qty': line.quantity})

		# 		else:
		# 			new_backorder = picking.copy({'backorder_id': picking.id})
		# 			new_backorder.write({'move_ids_without_package': False})
		# 			for line in self.xf_self_collect_line_wiz_ids:
		# 				if line.is_self_collect and line.product_id.id == line.sale_line_id.product_id.id:
		# 					if line.sale_line_id.is_self_collect and line.sale_line_id.self_collect_qty > 0:
		# 						self_collect_qty = line.sale_line_id.self_collect_qty + line.quantity
		# 						line.sale_line_id.write({'is_self_collect': True, 'self_collect_qty': self_collect_qty})
		# 					else:
		# 						line.sale_line_id.write({'is_self_collect': True, 'self_collect_qty': line.quantity})

		# 				if line.product_uom_qty == line.quantity and not line.is_self_collect:
		# 					line.move_id.write({'picking_id': new_backorder.id})
		# 				elif line.product_uom_qty > line.quantity:
		# 					demand = line.product_uom_qty - line.quantity
		# 					if not line.is_self_collect:
		# 						line.move_id.write({'picking_id': new_backorder.id, 'product_uom_qty': demand})
		# 					else:
		# 						line.move_id.write({'product_uom_qty': line.quantity})
		# 						line.move_id.copy({'picking_id': new_backorder.id, 'product_uom_qty': demand, 'is_self_collect': False})
		# 				else:
		# 					pass

		# 				if self.sale_id.tasks_ids:
		# 					for task in self.sale_id.tasks_ids:
		# 						if line.is_self_collect and line.product_uom_qty == line.quantity:
		# 							task_materials = task.xingfloor_project_task_materials_ids.filtered(lambda x: x.product_id.id == line.product_id.id and x.is_self_collect == False)
		# 							for material in task_materials:
		# 								material.write({'is_self_collect': True})
		# 						elif line.is_self_collect and line.product_uom_qty > line.quantity:
		# 							task_partial_materials = task.xingfloor_project_task_materials_ids.filtered(lambda x: x.product_id.id == line.product_id.id and x.is_self_collect == False)
		# 							for partial in task_partial_materials:
		# 								demand = line.product_uom_qty - line.quantity
		# 								partial.copy({'project_task_id': partial.project_task_id.id, 'quantity': demand, 'is_self_collect': False})
		# 								partial.write({'is_self_collect': True, 'quantity': line.quantity})
		# 						else:
		# 							pass


		# 			if new_backorder.move_ids_without_package:
		# 				new_backorder.action_assign()
		# 			if picking.move_ids_without_package:
		# 				picking.with_company(self.env.company.id).button_validate()
		# 	else:
		# 		pass
		# return


class XfSelfCollectLineWizard(models.TransientModel):
	_name = "xf.self.collect.line.wizard"
	_description = 'Xingfloor Self Collect Line Wizard'

	picking_id = fields.Many2one('stock.picking', 'Picking')
	product_id = fields.Many2one('product.product', 'Product')
	product_uom_qty = fields.Float('Demand')
	quantity = fields.Float('Quantity', compute="_compute_quantity", store=True)
	product_uom = fields.Many2one('uom.uom', 'Unit')
	description_picking = fields.Text('Description')
	is_self_collect = fields.Boolean('Is Self Collect')
	xf_self_collect_wiz_id = fields.Many2one('xf.self.collect.wizard')
	move_id = fields.Many2one('stock.move', 'Move')
	display_assign_serial = fields.Boolean()
	sale_line_id = fields.Many2one('sale.order.line', 'Sale Line')
	quant_id = fields.Many2one('stock.quant', 'Pick From')
	location_id = fields.Many2one('stock.location', 'Location')
	move_line_ids = fields.Many2many('stock.move.line', 'xf_selfcollectline_move_rel', 'xf_selfcollectline_id', 'move_id')
	display_assign_serial = fields.Boolean(compute='_compute_display_assign_serial')
	self_collect_qty = fields.Float('Self Collect Qty')

	@api.depends('move_id.has_tracking', 'move_id.picking_type_id.use_create_lots', 'move_id.picking_type_id.use_existing_lots', 'product_id')
	def _compute_display_assign_serial(self):
		for move in self.move_id:
			move.display_import_lot = (
				move.has_tracking != 'none' and
				move.product_id and
				move.picking_type_id.use_create_lots and
				not move.origin_returned_move_id.id and
				move.state not in ('done', 'cancel')
			)
			move.display_assign_serial = move.has_tracking == 'serial' and move.display_import_lot

	@api.onchange('is_self_collect','product_id')
	def onchange_self_collect(self):
		if self.is_self_collect and self.move_line_ids:
			qty = 0
			for moveline in self.move_line_ids:
				qty += moveline.quantity
			self.quantity = qty
		else:
			self.quantity = 0

	@api.depends('is_self_collect','move_line_ids')
	def _compute_quantity(self):
		for wiz in self:
			if wiz.is_self_collect and wiz.move_line_ids:
				qty = 0
				for moveline in wiz.move_line_ids:
					qty += moveline.quantity
				wiz.quantity = qty
			else:
				wiz.quantity = 0