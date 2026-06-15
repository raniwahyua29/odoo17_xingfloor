from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import logging

_logger = logging.getLogger(__name__)

class XfSplitDeliveryWizardTransfer(models.TransientModel):
	_name = "xf.split.delivery.wizard.transfer"
	_description = 'Xingfloor Split Delivery Wizard'

	split_count = fields.Integer('Split Into')

	picking_id = fields.Many2one('stock.picking', 'Picking', domain="[('state', 'not in', ['done', 'cancel']), ('sale_id', '=', sale_order_id)]")
	sale_order_id = fields.Many2one('sale.order', string="SO", readonly=True)
	split_delivery_list_ids = fields.One2many('xf.split.delivery.list.wizard','split_delivery_transfer_id')

	@api.model
	def default_get(self, fields):
		res = super().default_get(fields)
		active_ids = self.env.context.get('active_ids', [])
		active_model = self.env.context.get('active_model')

		if active_model == 'sale.order':
			sale = self.env['sale.order'].browse(active_ids[:1])
			pickings = sale.picking_ids.filtered(lambda p: p.state not in ['done', 'cancel'])
			if pickings:
				picking = pickings[0]
				res.update({
					'sale_order_id': sale.id,
					'picking_id': picking.id,
				})

		elif active_model == 'stock.picking':
			pickings = self.env['stock.picking'].browse(active_ids)
			pickings = pickings.filtered(lambda p: p.state not in ['done', 'cancel'])
			if pickings:
				picking = pickings[0]
				res.update({
					'sale_order_id': picking.sale_id.id if picking.sale_id else False,
					'picking_id': picking.id,
				})

 
		if res.get('picking_id'):
			picking = self.env['stock.picking'].browse(res['picking_id'])
			
   
			product_totals = {}
			for move in picking.move_ids_without_package:
				if move.product_id.id in product_totals:
					product_totals[move.product_id.id]['qty'] += move.product_uom_qty
					product_totals[move.product_id.id]['moves'].append(move)
				else:
					product_totals[move.product_id.id] = {
						'product_id': move.product_id.id,
						'qty': move.product_uom_qty,
						'moves': [move]
					}

			deliveries = []
			for i in range(2):  
				delivery_lines = []
				
				for product_id, product_data in product_totals.items():
				  
					total_qty = product_data['qty']
					
					delivery_lines.append((0, 0, {
						'product_id': product_id,
						'quantity': total_qty,
						'product_uom_qty': total_qty,
					}))

				deliveries.append((0, 0, {
					'picking_name': f"{picking.name}-{i + 1}",
					'delivery_date': picking.scheduled_date,
					'split_delivery_list_line_ids': delivery_lines,
				}))

			res['split_delivery_list_ids'] = deliveries

		return res


	def adjust_scheduled_date_for_weekend(self, scheduled_date):
		"""
		Adjust the scheduled date to avoid Sunday by moving it to Saturday if necessary.
		"""
		if scheduled_date.weekday() == 6:  
			adjusted_date = scheduled_date - timedelta(days=1) 
			return adjusted_date
		return scheduled_date

	def _ensure_unique_picking_name(self, base_name, number, company_id):
		"""
		Ensure picking name is unique by adding suffix if necessary
		"""
		proposed_name = f"{base_name}-{number}"
		

		existing = self.env['stock.picking'].search([
			('name', '=', proposed_name),
			('company_id', '=', company_id)
		], limit=1)
		
		if not existing:
			return proposed_name
  
		suffix_ord = ord('A')
		while suffix_ord <= ord('Z'):
			suffix = chr(suffix_ord)
			unique_name = f"{proposed_name}{suffix}"
			
			existing = self.env['stock.picking'].search([
				('name', '=', unique_name),
				('company_id', '=', company_id)
			], limit=1)
			
			if not existing:
				return unique_name
			
			suffix_ord += 1
		

		import time
		timestamp = str(int(time.time()))[-4:]  
		return f"{proposed_name}T{timestamp}"

	def _get_split_sequence_numbers(self, base_name, sale_order_id, current_picking_name, count):
		"""
		Get sequential numbers for split pickings - replace current picking number + add consecutive numbers
		"""
		existing_pickings = self.env['stock.picking'].search([
			('sale_id', '=', sale_order_id),
			('name', 'like', f"{base_name}-%")
		])
		
 
		used_numbers = []
		current_number = None
		
		for picking in existing_pickings:
			name_parts = picking.name.split('-')
			if len(name_parts) >= 4:  
				try:
					last_part = name_parts[-1]
					if last_part.isdigit():
						number = int(last_part)
						if picking.name == current_picking_name:
							current_number = number  
						else:
							used_numbers.append(number)  
				except (ValueError, IndexError):
					continue
		

		if current_number is None:
			current_number = 1
		

		result_numbers = []
		next_number = current_number
		
		for i in range(count):

			while next_number in used_numbers:
				next_number += 1
				
			result_numbers.append(next_number)
			used_numbers.append(next_number) 
			next_number += 1
		
		return result_numbers

	def action_split(self):
		if self.split_count == 1:
			raise ValidationError("Please input the split count!")


		original_product_totals = {}
		for move in self.picking_id.move_ids_without_package:
			product_id = move.product_id.id
			original_product_totals[product_id] = original_product_totals.get(product_id, 0) + move.product_uom_qty


		wizard_product_totals = {}
		inconsistent_lines = []
		for pick in self.split_delivery_list_ids:
			for line in pick.split_delivery_list_line_ids:
				product_id = line.product_id.id

				if abs(line.quantity - line.product_uom_qty) > 0.01:
					inconsistent_lines.append(line)
					_logger.warning(
						f"Inconsistency detected for product {line.product_id.name}: "
						f"quantity={line.quantity}, product_uom_qty={line.product_uom_qty}. "
						f"Auto-fixing by using quantity field."
					)
					line.product_uom_qty = line.quantity

				wizard_product_totals[product_id] = wizard_product_totals.get(product_id, 0) + line.quantity

		for product_id in original_product_totals:
			original_total = original_product_totals[product_id]
			wizard_total = wizard_product_totals.get(product_id, 0)
			if abs(original_total - wizard_total) > 0.01:
				product = self.env['product.product'].browse(product_id)
				raise ValidationError(
					_("Total quantity for product '%s' must be exactly %.2f. Current total is %.2f.")
					% (product.display_name, original_total, wizard_total)
				)

		if inconsistent_lines:
			_logger.info(f"Auto-fixed {len(inconsistent_lines)} inconsistent quantity lines.")


		new_transfers = self.env['stock.picking']
		picking_name_list = []
		prepare_name_list = []

		current_name = self.picking_id.name
		


		is_touch_up = '-T-' in current_name or (
			'-T' in current_name and 
			any(part.startswith('T') and part[1:].replace('-', '').isdigit() for part in current_name.split('-'))
		)
		is_repair = '-R-' in current_name or (
			'-R' in current_name and 
			any(part.startswith('R') and part[1:].replace('-', '').isdigit() for part in current_name.split('-'))
		)
		is_other = any(part.startswith('OR') and part[2:].isdigit() for part in current_name.split('-'))
		is_top_up = any((part == 'TP') or (part.startswith('TP') and part[2:].isdigit() and len(part) <= 4) for part in current_name.split('-'))

		if is_touch_up or is_repair or is_other or is_top_up:

			name_parts = current_name.split('-')
			

			if name_parts[-1].isdigit():

				base_name = '-'.join(name_parts[:-1])
			else:
				base_name = current_name
			
			_logger.info(f"Detected touch up order. Base name: {base_name}")
		else:

			name_parts = current_name.split('-')
			base_name = '-'.join(name_parts[:-1]) if len(name_parts) >= 4 and name_parts[-1].isdigit() else current_name

		split_count = len(self.split_delivery_list_ids)
		

		if is_touch_up or is_repair or is_other or is_top_up:

			existing_pickings = self.env['stock.picking'].search([
				('sale_id', '=', self.picking_id.sale_id.id),
				('name', 'like', f"{base_name}-%")
			])
			
			used_numbers = []
			for picking in existing_pickings:
				if picking.id == self.picking_id.id:
					continue  
				name_parts = picking.name.split('-')
				try:
					if name_parts[-1].isdigit():
						used_numbers.append(int(name_parts[-1]))
				except (ValueError, IndexError):
					continue
			

			sequential_numbers = []
			next_number = 1
			for i in range(split_count):
				while next_number in used_numbers:
					next_number += 1
				sequential_numbers.append(next_number)
				used_numbers.append(next_number)
				next_number += 1
		else:
			sequential_numbers = self._get_split_sequence_numbers(
				base_name, 
				self.picking_id.sale_id.id, 
				self.picking_id.name, 
				split_count
			)

		sorted_picks = self.split_delivery_list_ids.sorted(lambda p: p.delivery_date or datetime.max)


		move_orig_ids = self.picking_id.move_ids_without_package.mapped('move_orig_ids')
		prepare_ids = move_orig_ids.mapped('picking_id')
		linked_pick = self.env['stock.picking'].search([
			('id', 'in', prepare_ids.ids)
		], order='id desc', limit=1)

		_logger.info(f"Splitting DO: {self.picking_id.name}")
		if linked_pick:
			_logger.info(f"Found linked PICK: {linked_pick.name} with state: {linked_pick.state}")

			if is_touch_up or is_repair or is_other or is_top_up:
				pick_parts = linked_pick.name.split('-')
				if pick_parts[-1].isdigit():
					prepare_base_name = '-'.join(pick_parts[:-1])
				else:
					prepare_base_name = linked_pick.name
			else:
				prepare_base_name = '-'.join((linked_pick.name or '').split('-')[:3])
		else:
			_logger.info("No linked PICK found")
			prepare_base_name = None

		main_do_date = False

		for i, pick in enumerate(sorted_picks):
			current_seq = sequential_numbers[i]
			final_pick_name = f"{base_name}-{current_seq}"

			if current_seq == 1:
				main_do_date = pick.delivery_date

			prepares = self.env['stock.picking']
			if linked_pick and linked_pick.state != 'done':
				prepares = linked_pick

			import uuid
			temp_name = f"TEMP-SPLIT-{uuid.uuid4().hex[:8]}"
			new_pick = self.picking_id.with_context(is_split=True).copy({
				'name': temp_name,
				'scheduled_date': pick.delivery_date,
			})

			if pick.delivery_date:

				new_pick.scheduled_date = self.adjust_scheduled_date_for_weekend(pick.delivery_date)
			else:
				new_pick.scheduled_date = False

			new_prepare = self.env['stock.picking']
			if prepares:
				temp_prepare_name = f"TEMP-PREP-{uuid.uuid4().hex[:8]}"
				

				if pick.delivery_date:
					prepare_date = pick.delivery_date - timedelta(days=1)

					prepare_date = self.adjust_scheduled_date_for_weekend(prepare_date)
				else:
					prepare_date = False

				new_prepare = prepares.with_context(is_split=True).copy({
					'name': temp_prepare_name,
					'scheduled_date': prepare_date,
				})

				new_prepare.scheduled_date = prepare_date
			else:
				new_prepare = self.env['stock.picking']


			new_transfers += new_pick + new_prepare


			zero_quantity = pick.split_delivery_list_line_ids.filtered(lambda x: x.quantity == 0)
			if len(zero_quantity) == len(pick.split_delivery_list_line_ids):
				raise ValidationError("You cannot assign 0 quantity for all lines!")


			wizard_product_lines = {}
			for line in pick.split_delivery_list_line_ids:
				wizard_product_lines.setdefault(line.product_id.id, []).append(line)


			for product_id, wizard_lines in wizard_product_lines.items():
				move_lines = new_pick.move_ids_without_package.filtered(lambda x: x.product_id.id == product_id)
				prepare_lines = new_prepare.move_ids_without_package.filtered(lambda x: x.product_id.id == product_id)
				total_wizard_qty = sum(line.quantity for line in wizard_lines)

				if move_lines:
					if len(move_lines) == 1:
						move_line = move_lines[0]
						prepare_line = prepare_lines[0] if prepare_lines else False
						move_line.write({
							'product_uom_qty': total_wizard_qty,
							'move_orig_ids': [(6,0,[prepare_line.id])] if prepare_line else False,
						})
						if prepare_line:
							prepare_line.write({
								'product_uom_qty': total_wizard_qty,
								'move_dest_ids': [(6,0,[move_line.id])]
							})
					else:
						for j, move_line in enumerate(move_lines):
							assigned_qty = total_wizard_qty if j == 0 else 0
							prepare_line = prepare_lines[j] if j < len(prepare_lines) else False
							move_line.write({
								'product_uom_qty': assigned_qty,
								'move_orig_ids': [(6,0,[prepare_line.id])] if prepare_line else False,
							})
							if prepare_line:
								prepare_line.write({
									'product_uom_qty': assigned_qty,
									'move_dest_ids': [(6,0,[move_line.id])]
								})


			new_pick.action_confirm()
			new_pick.action_assign()
			if new_prepare:
				new_prepare.action_confirm()
				new_prepare.action_assign()


			has_internal = any(p.picking_type_code == 'internal' for p in self.picking_id.sale_id.picking_ids) if self.picking_id.sale_id else False
			is_prepared_logic = False
			if has_internal:
				if linked_pick and linked_pick.state == 'done':
					is_prepared_logic = True
			else:
				if self.picking_id.is_prepared or self.picking_id.state == 'done':
					is_prepared_logic = True

			for move in new_pick.move_ids_without_package:
				if move.state != 'done': 
					if is_prepared_logic:
						_logger.info(f"Setting DO quantities to {move.product_uom_qty} for product {move.product_id.name}")
						move.write({
							'prepared_qty': move.product_uom_qty,
							'quantity': move.product_uom_qty,
						})
						for move_line in move.move_line_ids:
							if move_line.state != 'done':
								move_line.write({'quantity': move.product_uom_qty})
					else:
						_logger.info(f"Setting DO quantities to 0 for product {move.product_id.name}")
						move.write({
							'prepared_qty': 0,
							'quantity': 0,
						})
						for move_line in move.move_line_ids:
							if move_line.state != 'done':
								move_line.write({'quantity': 0})


			if new_prepare:
				for move in new_prepare.move_ids_without_package:
					if move.state != 'done':
						move.write({
							'prepared_qty': move.product_uom_qty,
							'quantity': move.product_uom_qty,
						})
						for move_line in move.move_line_ids:
							if move_line.state != 'done':
								move_line.write({'quantity': move.product_uom_qty})


			if is_prepared_logic:
				new_pick.sudo().write({'products_availability': 'available'})
			else:
				new_pick.sudo().write({'products_availability': 'waiting'})


			picking_name_list.append((new_pick.id, final_pick_name))
			if new_prepare and prepare_base_name:
				final_prepare_name = f"{prepare_base_name}-{current_seq}"
				prepare_name_list.append((new_prepare.id, final_prepare_name))
				

		for new in new_transfers:
			body = f"This picking has been split from {self.picking_id.name}"
			new.message_post(body=body)

			if new.picking_type_code == 'outgoing' and new.scheduled_date:
				have_schedule = self.env['planning.slot'].sudo().search([('picking_id','=',self.picking_id.id)], limit=1)
				if have_schedule:
					have_schedule.sudo().unlink()
				
				start_datetime = new.scheduled_date
				end_datetime = new.scheduled_date + relativedelta(hours=2)
				new.with_context(planning_from_split=True).sudo().create_delivery_planning(new, start_datetime, end_datetime)
						

		sale_id = self.picking_id.sale_id.id if self.picking_id.sale_id else False

		if self.split_delivery_list_ids:
			self.split_delivery_list_ids.unlink()
		if self.picking_id:
			self.picking_id.with_context(split_delivery=True).sudo().unlink()
		if prepares:
			prepares.with_context(split_delivery=True).sudo().unlink()


		for pick_id, final_name in picking_name_list:
			self.env.cr.execute("""
				UPDATE stock_picking 
				SET name = %s 
				WHERE id = %s
			""", (final_name, pick_id))

		for prep_id, final_name in prepare_name_list:
			self.env.cr.execute("""
				UPDATE stock_picking 
				SET name = %s 
				WHERE id = %s
			""", (final_name, prep_id))

		if sale_id and main_do_date:
			sale_order = self.env['sale.order'].sudo().browse(sale_id)
			if sale_order:
				adjusted_main_date = self.adjust_scheduled_date_for_weekend(main_do_date)
				sale_order.write({
					'delivery_date': adjusted_main_date,
				})
				_logger.info(f"Updated Sale Order {sale_order.name} with delivery_date from DO-1: {adjusted_main_date}")

		return {
			'type': 'ir.actions.client',
			'tag': 'xingfloor_custom.split_combine_refresh',
			'params': {'sale_id': sale_id},
		}



	@api.onchange('split_count')
	def onchange_split_count(self):
		if not self.picking_id:
			raise ValidationError("Please select a undone picking!")

		if self.split_count > 0:
			if self.split_count == 1:
				raise ValidationError("Please split more than 1")


			product_totals = {}
			for move in self.picking_id.move_ids_without_package:
				product_id = move.product_id.id
				if product_id in product_totals:
					product_totals[product_id]['qty'] += move.product_uom_qty
					product_totals[product_id]['product'] = move.product_id
				else:
					product_totals[product_id] = {
						'product': move.product_id,
						'qty': move.product_uom_qty
					}

			deliveries = []
			for i in range(self.split_count):
				number = i + 1
				name = self.picking_id.name
				check_name = name.split('-')
				if len(check_name) > 3:
					name = '-'.join(check_name[:3])


				delivery_lines = []
				for product_id, product_data in product_totals.items():
					delivery_lines.append((0, 0, {
						'product_id': product_id,
						'quantity': product_data['qty'],  
						'product_uom_qty': product_data['qty'],
					}))

				deliveries.append((0, 0, {
					'picking_name': f"{name}-{number}",
					'delivery_date': self.picking_id.scheduled_date if i == 0 else False,
					'split_delivery_list_line_ids': delivery_lines,
				}))

			self.split_delivery_list_ids = deliveries

		else:
			self.split_delivery_list_ids = False