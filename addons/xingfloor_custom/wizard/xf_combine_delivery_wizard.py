
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class XfCombineDeliveryWizard(models.TransientModel):
	_name = "xf.combine.delivery.wizard"
	_description = 'Xingfloor Combine Delivery Wizard'


	picking_ids = fields.Many2many('stock.picking', 'picking_combine_delivery_rel','pick_cmb_id','combine_id', string="Pickings")
	picking_id = fields.Many2one('stock.picking', 'DO Number')
	pickings = fields.Many2many('stock.picking')

	@api.model
	def default_get(self, fields):
		res = super(XfCombineDeliveryWizard, self).default_get(fields)
		context = dict(self._context or {})
		active_id = context.get('active_id')
		picking_id = self.env['stock.picking'].browse(active_id)

		if picking_id:
			pickings = self.env['stock.picking'].search([
				('state','not in',['done','cancel']),
				('sale_id','=',picking_id.sale_id.id),
				('picking_type_code','=','outgoing'),
				('picking_type_id.sequence_code','=','OUT'),
			])
			if len(pickings) == 1 and pickings.id == picking_id.id:
				raise ValidationError("This delivery don't have another DO to combine.")

			res.update({
				'picking_id': picking_id.id,
				'picking_ids': picking_id,
				'pickings': pickings
			})
		return res

	def action_combine(self):
		if len(self.picking_ids) < 2:
			raise UserError("At least two Delivery Orders are required to combine.")

		self.ensure_one()
		main_do = self.picking_ids[0]
		other_dos = self.picking_ids[1:]
		sale = main_do.sale_id
		done_prepares = sale.picking_ids.filtered(lambda x: x.picking_type_code == 'internal' and x.picking_type_id.sequence_code == 'PICK' and x.state == 'done')
		main_pick = main_do.move_ids_without_package.mapped('move_orig_ids').mapped('picking_id')
		main_pick = main_pick[:1] if main_pick else False

		for do in other_dos:
			if do.state not in ['done','cancel']:
				other_picks = do.move_ids_without_package.mapped('move_orig_ids').mapped('picking_id')
				for move in do.move_ids_without_package:
					move_ids_without_package = main_do.move_ids_without_package.filtered(lambda x: x.product_id.id == move.product_id.id)
					if move_ids_without_package:
						qty = move_ids_without_package[0].product_uom_qty + move.product_uom_qty
						new_prep_qty = move_ids_without_package[0].prepared_qty + move.prepared_qty
						new_self_collect_qty = move_ids_without_package[0].self_collect_qty + move.self_collect_qty
						if move.move_line_ids:
							move.move_line_ids.write({
								'move_id': move_ids_without_package[0].id,
								'picking_id': main_do.id,
							})
						move_ids_without_package[0].write({
							'product_uom_qty': qty,
							'prepared_qty': new_prep_qty,
							'self_collect_qty': new_self_collect_qty,
						})
						move.write({'move_orig_ids': False})
						move.unlink()
					else:
						move.write({'picking_id': main_do.id})

			for pick in other_picks:
				if pick != main_pick and pick.state not in ['cancel','done'] and main_pick:
					for move in pick.move_ids_without_package:
						pick_move_ids_without_package = main_pick.move_ids_without_package.filtered(lambda x: x.product_id.id == move.product_id.id)
						if pick_move_ids_without_package:
							pick_qty = pick_move_ids_without_package[0].product_uom_qty + move.product_uom_qty
							new_pick_prep_qty = pick_move_ids_without_package[0].prepared_qty + move.prepared_qty
							new_pick_self_collect_qty = pick_move_ids_without_package[0].self_collect_qty + move.self_collect_qty
							if move.move_line_ids:
								move.move_line_ids.write({
									'move_id': pick_move_ids_without_package[0].id,
									'picking_id': main_pick.id,
								})
							pick_move_ids_without_package[0].write({
								'product_uom_qty': pick_qty,
								'prepared_qty': new_pick_prep_qty,
								'self_collect_qty': new_pick_self_collect_qty,
							})
							move.write({'move_dest_ids': False})
							move.unlink()
						else:
							move.write({'picking_id': main_pick.id})

					if not pick.move_ids_without_package:
						pick.unlink()

			if not do.move_ids_without_package:
				do.unlink()

		sale = main_do.sale_id
		all_pickings = sale.picking_ids.filtered(lambda x: x.picking_type_code == 'outgoing')
		all_prepares = sale.picking_ids.filtered(lambda x: x.picking_type_code == 'internal' and x.picking_type_id.sequence_code == 'PICK')

		#Renaming prepare
		count = 0
		for prep in all_prepares:
			count += 1
			prep_name = f"{prep.name}-{count}"
			while self.env['stock.picking'].search_count([('name', '=', prep_name), ('company_id', '=', prep.company_id.id)]):
				count += 1
				prep_name = f"{prep.name}-{count}"
			prep.write({'name': prep_name})

		count_2 = 0
		for old_pick in all_pickings:
			count_2 += 1
			old_pick_name = f"{old_pick.name}-{count_2}"
			while self.env['stock.picking'].search_count([('name', '=', old_pick_name), ('company_id', '=', old_pick.company_id.id)]):
				count_2 += 1
				old_pick_name = f"{old_pick.name}-{count_2}"
			old_pick.write({'name': old_pick_name})

		pick_count = 1
		prep_count = 1
		return_count = 0

		allprep_name = all_prepares.mapped('name')

		pick_name = main_do.name
		pick_parts = pick_name.split('-')[:3]
		pick_name = '-'.join(pick_parts)
		main_do.write({'name': f"{pick_name}-{pick_count}"})

		if main_pick:
			prep_name = main_pick.name
			prep_parts = prep_name.split('-')[:3]
			prep_name = '-'.join(prep_parts)
			main_pick.write({'name': f"{prep_name}-{prep_count}"})

		
		is_fully_done = False
		if len(done_prepares) == len(all_prepares):
			is_fully_done = True

		returns = self.env['stock.picking']
		new_prepare_list = []
		for done_prep in done_prepares:
			prep_count += 1
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.stock.sales.return'),('company_id','=',self.env.company.id)], limit=1)
			return_wizard = self.env['stock.return.picking'].create({'picking_id': done_prep.id})
			result = return_wizard.with_context(is_combine=True).create_returns()
			new_return = self.env['stock.picking'].browse(result.get('res_id'))
			new_return.action_confirm()
			new_return.action_assign()
			if new_return.state == 'assigned':
				new_return.button_validate()

			returns += new_return
			new_prep_name = done_prep.name
			new_prep_parts = new_prep_name.split('-')[:3]
			new_prep_name = '-'.join(new_prep_parts)
			name = f"{new_prep_name}-{prep_count}"
			new_prepare = done_prep.with_context(is_split=True).copy({'name': f"{new_prep_name}-{prep_count}"})
			new_move_ids = new_prepare.mapped('move_ids_without_package')
			product_ids = new_move_ids.mapped('product_id')
			move_ids = main_do.move_ids_without_package.filtered(lambda x: x.product_id.id in product_ids.ids)
			if move_ids and not is_fully_done and main_pick:
				for new_mv in new_prepare.move_ids_without_package:
					move_dest_ids = main_do.move_ids_without_package.filtered(lambda x: x.product_id.id == new_mv.product_id.id)
					if move_dest_ids:
						move_dest_ids = move_dest_ids[0]
						new_mv.write({'picking_id': main_pick.id, 'move_dest_ids': move_dest_ids})
				new_prepare.unlink()
				prep_count -= 1
				if main_pick.state == 'draft':
					main_pick.action_confirm()

			else:
				new_prepare_list.append(new_prepare.id)

		new_prepares = self.env['stock.picking'].browse(new_prepare_list)
		for new in new_prepares:
			new.action_confirm()

		for ret in returns:
			return_count += 1
			ret_name = ret.name
			ret_parts = ret_name.split('-')[:3]
			ret_name = '-'.join(ret_parts)
			ret.write({'name': f"{ret_name}-{return_count}"})

		for new_pick in all_pickings:
			if new_pick.id != main_do.id:
				pick_count += 1
				pick_name = new_pick.name
				pick_parts = pick_name.split('-')[:3]
				pick_name = '-'.join(pick_parts)
				new_pick_name = f"{pick_name}-{pick_count}"
				while self.env['stock.picking'].search_count([('name', '=', new_pick_name), ('company_id', '=', new_pick.company_id.id)]):
					pick_count += 1
					new_pick_name = f"{pick_name}-{pick_count}"
				new_pick.write({'name': new_pick_name})

		for new_prep in all_prepares:
			if new_prep.id != main_pick.id and new_prep.id not in new_prepares.ids:
				prep_count += 1
				prep_name = new_prep.name
				prep_parts = prep_name.split('-')[:3]
				prep_name = '-'.join(prep_parts)
				new_prep_name = f"{prep_name}-{prep_count}"
				while self.env['stock.picking'].search_count([('name', '=', new_prep_name), ('company_id', '=', new_prep.company_id.id)]):
					prep_count += 1
					new_prep_name = f"{prep_name}-{prep_count}"
				new_prep.write({'name': new_prep_name})

		return {
			'type': 'ir.actions.client',
			'tag': 'reload',
		}

	# def action_combine(self):
	# 	prepare_pick = self.env['stock.picking']
	# 	origin_pick = self.env['stock.picking']
	# 	picking_name = ''
	# 	combined_pick_ids = []

	# 	#renaming other picking to avoid constraint name
	# 	other_pickings = self.env['stock.picking'].search([('picking_type_code','=','outgoing'),('sale_id','=',self.picking_id.sale_id.id),('id','not in',self.picking_ids.ids)])
	# 	print('other_pickings: ', other_pickings, '////////////')
	# 	if other_pickings:
	# 		count_1 = 0
	# 		for other in other_pickings:
	# 			other_name = f"{other.name}-{count_1}"
	# 			other.write({'name': other_name})

	# 	for line in self.picking_ids:
	# 		picking_name += line.name
	# 		if line.id != self.picking_id.id:
	# 			origin_pickings = self.picking_id.mapped('move_ids_without_package')
	# 			origin_move_orig_ids = origin_pickings.mapped('move_orig_ids')
	# 			origin_pick = move_orig_ids.mapped('picking_id')

	# 			otherpickings = line.mapped('move_ids_without_package')
	# 			move_orig_ids = otherpickings.mapped('move_orig_ids')
	# 			prepare_pick = move_orig_ids.mapped('picking_id')
	# 			print('prepare_pick: ', prepare_pick, '==============')
	# 			for move in line.move_ids_without_package:
	# 				print(move.move_orig_ids, 'AAAAAAAAAAAAAAAAAA')
	# 				print(move.product_id.name, 'AAAAAAAproductAAAAAAAAAAA')
	# 				move.write({'picking_id': self.picking_id.id, 'move_orig_ids': move.move_orig_ids})

	# 			combined_pick_ids.append(line.id)
	# 			line.with_context(is_combine=True).unlink()

	# 	count = 1
	# 	pick_name = self.picking_id.name
	# 	pick_parts = pick_name.split('-')[:3]
	# 	pick_name = '-'.join(pick_parts)
	# 	self.picking_id.write({'name': f"{pick_name}-{count}"})

	# 	#Renaming back due picking after combined
	# 	due_pickings = self.env['stock.picking'].search([('picking_type_code','=','outgoing'),('sale_id','=',self.picking_id.sale_id.id),('id','!=',self.picking_id.id),('id','not in',combined_pick_ids)])
	# 	if due_pickings:
	# 		for due in due_pickings:
	# 			count += 1
	# 			due_name = due.name
	# 			due_parts = due_name.split('-')[:3]
	# 			due_name = '-'.join(due_parts)
	# 			due.write({'name': f"{due_name}-{count}"})

	# 	other_prepares = self.env['stock.picking'].search([
	# 		('sale_id','=',self.picking_id.sale_id.id),
	# 		('picking_type_code','=','internal'),
	# 		('picking_type_id.sequence_code','=','PICK'),
	# 	])
		
	# 	done_prepares = other_prepares.filtered(lambda x: x.state == 'done')
	# 	is_half_done = False
	# 	is_fully_done = False
	# 	is_open = False
	# 	if len(done_prepares) == len(other_prepares):
	# 		is_fully_done = True
	# 	elif len(done_prepares) > 0 and len(done_prepares) < len(other_prepares):
	# 		is_half_done = True
	# 	else:
	# 		is_open = True

	# 	due_prepares = self
	# 	count_3 = 0
	# 	combined_prep_ids = []
	# 	done_moves = self.env['stock.move']
	# 	for prepare in other_prepares:
	# 		print(prepare.id, '1212121212121')
	# 		count_3 += 1
	# 		if prepare.id in prepare_pick.ids and prepare.state not in ['done','cancel']:
	# 			print('kesini ???????????????')
	# 			for mv in prepare.move_ids_without_package:
	# 				mv.write({'picking_id': prepare_pick.id, 'move_dest_ids': mv.move_dest_ids})

	# 			combined_prep_ids.append(prepare.id)
	# 			prepare.unlink()
	# 		else:
	# 			if prepare.state == 'done':
	# 				done_moves += prepare.move_ids_without_package

	# 			if prepare:
	# 				other_prep_name = f"{prepare.name}-{count_3}"
	# 				prepare.write({'name': other_prep_name})

	# 	#Renaming the related prepare from picking id
	# 	count_2 = 1
	# 	related_prepare_lines = self.picking_id.mapped('move_ids_without_package')
	# 	move_orig_ids = self.env['stock.move']
	# 	for related_prep in related_prepare_lines:
	# 		print(related_prep.move_orig_ids, 'related_prep=====================')
	# 		move_orig_ids += related_prep.move_orig_ids
	# 	# move_orig_ids = related_prepare_lines.mapped('move_orig_ids')
	# 	related_prepare = move_orig_ids.mapped('picking_id')[0]
	# 	prepare_name = related_prepare.name
	# 	prepare_parts = prepare_name.split('-')[:3]
	# 	prepare_name = '-'.join(prepare_parts)
	# 	related_prepare.write({'name': f"{prepare_name}-{count_2}"})
	# 	print('related_prepare: ', related_prepare.name, '/////////////////')

	# 	#Renaming back the due prepares
	# 	due_prepares = other_prepares.filtered(lambda x: x.id != related_prepare.id and x.id not in combined_prep_ids)
	# 	for prep in due_prepares:
	# 		count_2 += 1
	# 		prep_name = prep.name
	# 		prep_parts = prep_name.split('-')[:3]
	# 		prep_name = '-'.join(prep_parts)
	# 		prep.write({'name': f"{prep_name}-{count_2}"})

	# 	returns = self.env['stock.picking']
	# 	new_prepare_list = []
	# 	if done_prepares:
	# 		for dn_prep in done_prepares:
	# 			if dn_prep.state == 'done':
	# 				count_2 += 1
	# 				sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.stock.sales.return')], limit=1)
	# 				return_wizard = self.env['stock.return.picking'].create({'picking_id': dn_prep.id})
	# 				result = return_wizard.with_context(is_combine=True).create_returns()
	# 				new_return = self.env['stock.picking'].browse(result.get('res_id'))
	# 				new_return.action_confirm()
	# 				new_return.action_assign()
	# 				if new_return.state == 'assigned':
	# 					new_return.button_validate()

	# 				returns += new_return
	# 				new_prep_name = dn_prep.name
	# 				new_prep_parts = new_prep_name.split('-')[:3]
	# 				new_prep_name = '-'.join(new_prep_parts)
	# 				new_prepare = dn_prep.with_context(is_split=True).copy({'name': f"{new_prep_name}-{count_2}"})
	# 				new_move_ids = new_prepare.mapped('move_ids_without_package')
	# 				product_ids = new_move_ids.mapped('product_id')
	# 				move_ids = self.picking_id.move_ids_without_package.filtered(lambda x: x.product_id.id in product_ids.ids)
	# 				if move_ids:
	# 					for new_mv in new_prepare.move_ids_without_package:
	# 						new_mv.write({'picking_id': related_prepare.id})
	# 					new_prepare.unlink()
	# 					related_prepare.action_confirm()
	# 				else:
	# 					new_prepare_list.append(new_prepare.id)

	# 	new_prepares = self.env['stock.picking'].browse(new_prepare_list)
	# 	for new in new_prepares:
	# 		new.action_confirm()

	# 	count_4 = 0
	# 	for ret in returns:
	# 		count_4 += 1
	# 		ret_name = ret.name
	# 		ret_parts = ret_name.split('-')[:3]
	# 		ret_name = '-'.join(ret_parts)
	# 		ret.write({'name': f"{ret_name}-{count_4}"})

	# 	if picking_name.endswith(', '):
	# 		picking_name = picking_name[:-2]
	# 	body = f"This picking is combined from {picking_name}"
	# 	self.picking_id.message_post(body=body)
	# 	return {
	# 		'type': 'ir.actions.client',
	# 		'tag': 'reload', 
	# 	}