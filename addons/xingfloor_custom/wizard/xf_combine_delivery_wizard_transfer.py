
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from dateutil.relativedelta import relativedelta

class XfCombineDeliveryWizardTransfer(models.TransientModel):
	_name = "xf.combine.delivery.wizard.transfer"
	_description = 'Xingfloor Combine Delivery Wizard'


	picking_ids = fields.Many2many('stock.picking', string='Pickings', required=True,
        		domain="[('state', 'not in', ['done', 'cancel']), ('sale_id', '=', sale_order_id)]")
 
	picking_id = fields.Many2one('stock.picking', 'DO Number')
	sale_order_id = fields.Many2one('sale.order', string="SO", readonly=True)


  
	@api.model
	def default_get(self, fields):
		res = super().default_get(fields)
		active_model = self.env.context.get('active_model')
		active_ids = self.env.context.get('active_ids', [])

		if active_model == 'sale.order' and active_ids:
			sale = self.env['sale.order'].browse(active_ids[0])
			first_valid_picking = sale.picking_ids.filtered(lambda p: p.state not in ['done', 'cancel'])[:1]
			if first_valid_picking:
				res.update({
					'sale_order_id': sale.id,
					'picking_ids': [(6, 0, [first_valid_picking.id])],
				})

		elif active_model == 'stock.picking' and active_ids:
			pickings = self.env['stock.picking'].browse(active_ids).filtered(lambda p: p.state not in ['done', 'cancel'])
			first_valid_picking = pickings[:1]
			if first_valid_picking:
				res.update({
					'sale_order_id': first_valid_picking.sale_id.id if first_valid_picking.sale_id else False,
					'picking_ids': [(6, 0, [first_valid_picking.id])],
				})

		return res



	def action_combine(self):
		if len(self.picking_ids) < 2:
			raise UserError("At least two Delivery Orders are required to combine.")

		self.ensure_one()
		
		
		def get_picking_number(picking):
			"""Extract number from picking name for sorting"""
			name_parts = picking.name.split('-')
			if len(name_parts) >= 4 and name_parts[-1].isdigit():
				return int(name_parts[-1])
			return 999999  
		

		sorted_pickings = self.picking_ids.sorted(key=get_picking_number)
		main_do = sorted_pickings[0] 
		other_dos = sorted_pickings[1:]  
		
		sale = main_do.sale_id
		sale_id = sale.id

		done_prepares = sale.picking_ids.filtered(lambda x: x.picking_type_code == 'internal' and x.picking_type_id.sequence_code == 'PICK' and x.state == 'done')
		main_pick = main_do.move_ids_without_package.mapped('move_orig_ids').mapped('picking_id')
		main_pick = main_pick[:1] if main_pick else False
		

		involved_picking_ids = self.picking_ids.ids
		involved_prepare_ids = []

		for do in other_dos:
			if do.state not in ['done', 'cancel']:
				other_picks = do.move_ids_without_package.mapped('move_orig_ids').mapped('picking_id')
				involved_prepare_ids.extend(other_picks.ids) 
				
				for move in do.move_ids_without_package:
					move_ids_main = main_do.move_ids_without_package.filtered(lambda x: x.product_id.id == move.product_id.id)
					if move_ids_main:
						qty = move_ids_main[0].product_uom_qty + move.product_uom_qty
						new_prep_qty = move_ids_main[0].prepared_qty + move.prepared_qty
						new_self_collect_qty = move_ids_main[0].self_collect_qty + move.self_collect_qty
						if move.move_line_ids:
							move.move_line_ids.write({
								'move_id': move_ids_main[0].id,
								'picking_id': main_do.id,
							})
						move_ids_main[0].write({
							'product_uom_qty': qty,
							'prepared_qty': new_prep_qty,
							'self_collect_qty': new_self_collect_qty,
						})
						move.write({'move_orig_ids': False})
						move.unlink()
					else:
						move.write({'picking_id': main_do.id})

				for pick in other_picks:
					if pick != main_pick and pick.state not in ['cancel', 'done'] and main_pick:
						for move in pick.move_ids_without_package:
							move_main = main_pick.move_ids_without_package.filtered(lambda x: x.product_id.id == move.product_id.id)
							if move_main:
								qty = move_main[0].product_uom_qty + move.product_uom_qty
								new_prep_qty = move_main[0].prepared_qty + move.prepared_qty
								new_self_collect_qty = move_main[0].self_collect_qty + move.self_collect_qty
								if move.move_line_ids:
									move.move_line_ids.write({
										'move_id': move_main[0].id,
										'picking_id': main_pick.id,
									})
								move_main[0].write({
									'product_uom_qty': qty,
									'prepared_qty': new_prep_qty,
									'self_collect_qty': new_self_collect_qty,
								})
								move.write({'move_dest_ids': False})
								move.unlink()
							else:
								move.write({'picking_id': main_pick.id})
						if not pick.move_ids_without_package:
							pick.unlink()

			if not do.move_ids_without_package:
				do.unlink()

	
		all_pickings = sale.picking_ids.filtered(lambda x: x.picking_type_code == 'outgoing')
		all_prepares = sale.picking_ids.filtered(lambda x: x.picking_type_code == 'internal' and x.picking_type_id.sequence_code == 'PICK')
		
		pick_count, prep_count, return_count = 1, 1, 0

		is_fully_done = len(done_prepares) == len(all_prepares)

		returns = self.env['stock.picking']
		new_prepare_list = []
		for done_prep in done_prepares:
			prep_count += 1
			return_wizard = self.env['stock.return.picking'].create({'picking_id': done_prep.id})
			result = return_wizard.with_context(is_combine=True).create_returns()
			new_return = self.env['stock.picking'].browse(result.get('res_id'))
			new_return.action_confirm()
			new_return.action_assign()
			if new_return.state == 'assigned':
				new_return.button_validate()

			returns += new_return

			new_prep_base = '-'.join((done_prep.name or '').split('-')[:3])
			new_name = f"{new_prep_base}-{prep_count}"
			new_prepare = done_prep.with_context(is_split=True).copy({'name': new_name})

			new_move_ids = new_prepare.mapped('move_ids_without_package')
			product_ids = new_move_ids.mapped('product_id')
			move_ids = main_do.move_ids_without_package.filtered(lambda x: x.product_id.id in product_ids.ids)

			if move_ids and not is_fully_done and main_pick:
				for new_mv in new_prepare.move_ids_without_package:
					move_dest = main_do.move_ids_without_package.filtered(lambda x: x.product_id.id == new_mv.product_id.id)
					if move_dest:
						new_mv.write({'picking_id': main_pick.id, 'move_dest_ids': move_dest})
				new_prepare.unlink()
				prep_count -= 1
				if main_pick and main_pick.state == 'draft':
					main_pick.action_confirm()
			else:
				new_prepare_list.append(new_prepare.id)

		new_prepares = self.env['stock.picking'].browse(new_prepare_list)
		for new in new_prepares:
			new.action_confirm()

		for ret in returns:
			return_count += 1
			base_name = '-'.join((ret.name or '').split('-')[:3])
			new_name = f"{base_name}-{return_count}"
			ret.write({'name': new_name})


		final_pickings = sale.picking_ids.filtered(lambda x: x.picking_type_code == 'outgoing').sorted('name')
		
		if final_pickings:
			base_name = '-'.join((final_pickings[0].name or '').split('-')[:3])
			
			previous_schedule = self.env['planning.slot'].sudo().search([('picking_id','in',self.picking_ids.ids)])
			for prev in previous_schedule:
				prev.sudo().unlink()

			current_numbers = []
			for pick in final_pickings:
				name_parts = pick.name.split('-')
				if len(name_parts) >= 4 and name_parts[-1].isdigit():
					current_numbers.append((int(name_parts[-1]), pick.id))

				if pick in self.picking_ids and pick.scheduled_date:
					start_datetime = pick.scheduled_date
					end_datetime = pick.scheduled_date + relativedelta(hours=2)
					pick.with_context(planning_from_combine=True).sudo().create_delivery_planning(pick, start_datetime, end_datetime)

			current_numbers.sort()
			

			for i, (old_number, pick_id) in enumerate(current_numbers):
				new_number = i + 1
				if old_number != new_number:
					new_name = f"{base_name}-{new_number}"
					

					import uuid
					temp_name = f"TEMP-COMBINE-{uuid.uuid4().hex[:8]}"
					

					self.env.cr.execute("""
						UPDATE stock_picking 
						SET name = %s 
						WHERE id = %s
					""", (temp_name, pick_id))
					

			for i, (old_number, pick_id) in enumerate(current_numbers):
				new_number = i + 1
				new_name = f"{base_name}-{new_number}"
				
				self.env.cr.execute("""
					UPDATE stock_picking 
					SET name = %s 
					WHERE id = %s
				""", (new_name, pick_id))

		return {
			'type': 'ir.actions.client',
			'tag': 'xingfloor_custom.split_combine_refresh',
			'params': {'sale_id': sale_id},
		}




	