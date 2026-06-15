# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.


from collections import defaultdict
from datetime import datetime, timedelta
from operator import itemgetter
from re import findall as regex_findall

from odoo import _, api, Command, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools.float_utils import float_compare, float_is_zero, float_round
from odoo.tools.misc import clean_context, OrderedSet, groupby
from odoo.exceptions import UserError, ValidationError
from markupsafe import Markup
import logging
import threading
_logger = logging.getLogger(__name__)
class StockMove(models.Model):
	_inherit = "stock.move"

	is_self_collect = fields.Boolean('Is Self Collect', compute="_compute_is_self_collect", store=True)
	self_collect_qty = fields.Float('Self Collect Qty')
	prepared_qty = fields.Float('Prepared Qty')
	move_line_check = fields.Boolean('Stock Move Line Check', compute="_compute_move_line_from_picking", store=True)
	product_delivery_date = fields.Datetime('Delivery Date', compute="_compute_product_delivery_date")
	sqft = fields.Float(string='Sqft', compute="_compute_sqft", store=True)
	area = fields.Char('Area', related="sale_line_id.area")
	categ_id = fields.Many2one('product.category', string="Product Category", related="sale_line_id.product_template_id.categ_id")
	padlock_no = fields.Char('Lock Number')
	product_template_id = fields.Many2one('product.template',
		readonly=False,
		search='_search_product_template_id', copy=True, store=True)
	product_id = fields.Many2one('product.product',
		string="Product",
		change_default=True, ondelete='restrict', index='btree_not_null', copy=True)
	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	supply_type = fields.Selection(string='Supply Type Selection', related="supply_type_id.supply_type")
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
	is_reserve_order = fields.Boolean('Is Reserve Order', compute="_compute_is_reserve_order" )
	analytic_account_id = fields.Many2one('account.analytic.account', 'Analytic Account', compute="_compute_analytic_account", store=True)
	# original_quantity = fields.Float( string='Original Quantity', compute='_compute_original_quantity', store=True, readonly=False)
	material_line_id = fields.Many2one('xingfloor.project.task.material')
	analytic_distribution = fields.Json(string="Analytic Distribution")
	analytic_precision = fields.Integer(
		"Analytic Precision",
		default=lambda self: self.env['decimal.precision'].precision_get('Percentage Analytic'),
	)
	date = fields.Datetime(required=False)
	is_bring_together = fields.Boolean(
		string='Is Bring Together',
		compute='_compute_is_bring_together',
		store=True,
	)

	@api.depends('picking_id','picking_id.sale_id','picking_id.sale_id.order_line.is_bring_together','picking_id.sale_id.order_line.product_id','product_id','product_uom_qty','product_uom','description_picking',)
	def _compute_is_bring_together(self):
		for move in self:
			if not move.picking_id or not move.picking_id.sale_id or not move.product_id:
				move.is_bring_together = False
				continue

			move_qty_ref = move.product_uom._compute_quantity(move.product_uom_qty, move.product_id.uom_id)

			sol = move.picking_id.sale_id.order_line.filtered(
				lambda l: l.product_id.id == move.product_id.id
				and l.is_bring_together
				and l.product_uom._compute_quantity(l.product_uom_qty, move.product_id.uom_id) == move_qty_ref
				and (l.name or '') == (move.description_picking or '')
			)

			move.is_bring_together = bool(sol)


	@api.depends('product_id','product_uom','product_uom_qty')
	def _compute_sqft(self):
		for line in self:
			sqft_uom = line.product_uom.category_id.uom_ids.filtered(lambda x: x.is_sqft)[:1]
			if sqft_uom and line.product_id and line.product_uom_qty > 0 and not line.product_uom.is_sqft:
				converted_qty = line.product_uom._compute_quantity(line.product_uom_qty, sqft_uom)
				line.sqft = converted_qty
			elif line.product_id and line.product_uom_qty > 0 and line.product_uom.is_sqft:
				line.sqft = line.product_uom_qty
			else:
				line.sqft = 0

	@api.depends('picking_id.sale_id', 'picking_id.sale_id.is_lh_order', 'purchase_line_id')
	def _compute_analytic_account(self):
		for line in self:
			analytic_account_id = self.env['account.analytic.account'].sudo().search([('is_lh_order','=',True)], limit=1)
			if line.picking_id.is_lh_order and analytic_account_id:
				line.analytic_account_id = analytic_account_id
				line.analytic_distribution = {analytic_account_id.id: 100.0}
			elif line.purchase_line_id:
				line.analytic_account_id = line.purchase_line_id.analytic_account_id
				line.analytic_distribution = {line.purchase_line_id.analytic_account_id.id: 100.0}
			else:
				line.analytic_distribution = {}
				line.analytic_account_id = False



		
	# def _get_in_svl_vals(self, forced_quantity):
	# 	svl_vals_list = []
	# 	for move in self:
	# 		move = move.with_company(move.company_id)
	# 		valued_move_lines = move._get_in_move_lines()
	# 		valued_quantity = 0
	# 		for valued_move_line in valued_move_lines:
	# 			valued_quantity += valued_move_line.product_uom_id._compute_quantity(valued_move_line.quantity, move.product_id.uom_id)
	# 		unit_cost = move.product_id.standard_price
	# 		if move.product_id.cost_method != 'standard':
	# 			unit_cost = abs(move._get_price_unit())  # May be negative (i.e. decrease an out move).
	# 		if move.picking_id.currency_id.id != move.picking_id.purchase_currency_id.id and move.picking_id.currency_date and move.picking_id.picking_type_id.sequence_code != 'RET':
	# 			if move.picking_id.currency_rate == 0:
	# 				raise UserError("Please fill in the currency date and rate!")
	# 			unit_cost = move.picking_id.currency_rate
	# 			move.product_id.standard_price = unit_cost
	# 			new_currency_date = move.picking_id.currency_date.date()
	# 			current_currency_rate = move.picking_id.purchase_currency_id.rate_ids.filtered(lambda x: x.name == new_currency_date)
	# 			if current_currency_rate:
	# 				current_currency_rate.write({'inverse_company_rate': unit_cost})
	# 			else: 
	# 				new_currency_line = self.env['res.currency.rate'].create({
	# 					'name': new_currency_date,
	# 					'company_id': self.env.company.id, 
	# 					'inverse_company_rate': unit_cost,
	# 					'currency_id': move.picking_id.purchase_currency_id.id
	# 				})
	# 		svl_vals = move.product_id._prepare_in_svl_vals(forced_quantity or valued_quantity, unit_cost)
	# 		svl_vals.update(move._prepare_common_svl_vals())
	# 		if forced_quantity:
	# 			svl_vals['description'] = 'Correction of %s (modification of past move)' % (move.picking_id.name or move.name)
	# 		svl_vals_list.append(svl_vals)
	# 	return svl_vals_list

	@api.depends('location_id')
	def _compute_is_reserve_order(self):
		for record in self:
			record.is_reserve_order = True
			record.is_reserve_order = False if record.picking_id.picking_type_id.sequence_code != 'RSV' else True



	@api.model
	def write(self, vals):
		for line in self:
			changes = []
			for field, new_value in vals.items():
				if field not in line._fields:
					continue

				old_value = line[field]
				if isinstance(old_value, (float)) or isinstance(new_value, (float)):
					old_value = "{:,.0f}".format(old_value)
					new_value = "{:,.0f}".format(new_value)
				elif line._fields[field].type in ['char', 'text', 'html']:
					old_value = old_value or ''
					new_value = new_value or ''
				elif isinstance(old_value, bool) and field != 'name':
					old_value = '✔️' if old_value else '✖️'
					new_value = '✔️' if new_value else '✖️'
				elif isinstance(old_value, (fields.Date, fields.Datetime)) and hasattr(old_value, 'strftime'):
					old_value = old_value.strftime('%d/%m/%Y')
				if isinstance(new_value, (fields.Date, fields.Datetime)) and hasattr(new_value, 'strftime'):
					new_value = new_value.strftime('%d/%m/%Y')


				if line._fields[field].type == 'many2one':
					old_value = line[field].display_name or ''
					new_value = self.env[line._fields[field].comodel_name].browse(new_value).display_name if new_value else ''

				if str(old_value) != str(new_value):
					label = line._fields[field].string or field
					if not old_value:
						old_value = 'False'
					changes.append(f"<li><b>{label}</b>: {old_value} → {new_value}</li>")

			# if changes and line.picking_id:
			# 	message = f"<p>Changes in Stock Move ID <b>{line.id}</b>:</p><ul>{''.join(changes)}</ul>"
			# 	line.picking_id.message_post(body=Markup(message))

		res = super(StockMove, self).write(vals)
		context = self.env.context
		for move in self:
			if move.picking_id.picking_type_code in ['internal', 'incoming'] and move.quantity >= 0 and move.quantity != move.prepared_qty:
				self.env.cr.execute("""
					UPDATE stock_move
					SET prepared_qty = %s 
					WHERE id = %s
				""", (move.quantity, move.id))

			if move.picking_id.picking_type_code == 'internal' and move.picking_id.picking_type_id.sequence_code == 'PICK':
				product = move.product_id
				move_qty_ref = move.product_uom._compute_quantity(move.product_uom_qty, product.uom_id)

				sale_line_id = move.picking_id.sale_id.order_line.filtered(
					lambda line: line.product_id == product and
					line.product_uom._compute_quantity(line.product_uom_qty, product.uom_id) == move_qty_ref
				)[:1]

				for mvline in move.move_line_ids:
					if sale_line_id:
						sale_line_id = sale_line_id[0]
						if sale_line_id.location_id:
							self.env.cr.execute("""
								UPDATE stock_move_line
								SET location_id = %s 
								WHERE id = %s
							""", (sale_line_id.location_id.id, mvline.id))

			
		return res



	
	def _assign_picking(self):
		""" Try to assign the moves to an existing picking that has not been
		reserved yet and has the same procurement group, locations and picking
		type (moves should already have them identical). Otherwise, create a new
		picking to assign them to. """
		Picking = self.env['stock.picking']
		grouped_moves = groupby(self, key=lambda m: m._key_assign_picking())
		for group, moves in grouped_moves:
			moves = self.env['stock.move'].concat(*moves)
			new_picking = False
			# Could pass the arguments contained in group but they are the same
			# for each move that why moves[0] is acceptable
			picking = moves[0]._search_picking_for_assignation()
			if picking:
				# If a picking is found, we'll append `move` to its move list and thus its
				# `partner_id` and `ref` field will refer to multiple records. In this
				# case, we chose to wipe them.
				vals = {}
				if any(picking.partner_id.id != m.partner_id.id for m in moves):
					vals['partner_id'] = False
				if any(picking.origin != m.origin for m in moves):
					vals['origin'] = False
				if vals:
					picking.write(vals)
			else:
				# Don't create picking for negative moves since they will be
				# reverse and assign to another picking
				moves = moves.filtered(lambda m: float_compare(m.product_uom_qty, 0.0, precision_rounding=m.product_uom.rounding) >= 0)
				if not moves:
					continue
				new_picking = True
				picking = Picking.create(moves._get_new_picking_values())

			moves.write({'picking_id': picking.id})
			if moves.picking_id.picking_type_code == 'internal' and moves.picking_id.picking_type_id.sequence_code == 'PICK':
				for mv in moves:
					product = mv.product_id
					move_qty_ref = mv.product_uom._compute_quantity(mv.product_uom_qty, product.uom_id)

					sale_line_id = mv.picking_id.sale_id.order_line.filtered(
						lambda line: line.product_id == product and
						line.product_uom._compute_quantity(line.product_uom_qty, product.uom_id) == move_qty_ref
					)[:1]
					# sale_line_id = mv.picking_id.sale_id.order_line.filtered(lambda x: x.product_id.id == mv.product_id.id and x.product_uom_qty == mv.product_uom_qty)[:1]
					if sale_line_id and sale_line_id.location_id:
						mv.write({ 'location_id': sale_line_id.location_id.id })
						# self.env.cr.execute("""
						# 	UPDATE stock_move
						# 	SET location_id = %s 
						# 	WHERE id = %s
						# """, (sale_line_id.location_id.id, mv.id))
			moves._assign_picking_post_process(new=new_picking)
		return True

	
	@api.depends('picking_id.sale_id.order_line.product_delivery_date')
	def _compute_product_delivery_date(self):
		for record in self:
			# Ensure the record has a picking_id and it's related to a sale order
			if record.picking_id and record.picking_id.picking_type_code in ['internal', 'outgoing']:
				# Find the corresponding sale order line for the product_id
				sale_line = self.env['sale.order.line'].search([
					('product_id', '=', record.product_id.id),
					('order_id', '=', record.picking_id.sale_id.id)
				], limit=1)
				
				# If a matching sale line is found, get the product_delivery_date
				if sale_line:
					record.product_delivery_date = sale_line.product_delivery_date
				else:
					record.product_delivery_date = record.picking_id.scheduled_date
			else:
				record.product_delivery_date = record.picking_id.scheduled_date
	
	# @api.depends('picking_id.sale_id.order_line.self_collect_qty')
	# def _compute_self_collect(self):
	#     for record in self:
	#         sale_line = self.env['sale.order.line'].search([('product_id', '=', record.product_id.id)], limit=1)
	#         if record.picking_id.picking_type_code == 'internal' and not record.picking_id.backorder_id:
	#             record.is_self_collect = sale_line.is_self_collect
	#             record.self_collect_qty = sale_line.self_collect_qty
	#             record.quantity = sale_line.self_collect_qty if sale_line.self_collect_qty and sale_line.self_collect_qty < record.product_uom_qty else record.product_uom_qty
	#         elif record.picking_id.picking_type_code == 'outgoing' and not record.picking_id.backorder_id:
	#             record.is_self_collect == sale_line.is_self_collect
	#             record.self_collect_qty = sale_line.self_collect_qty
	#         else:
	#             record.is_self_collect = False
	#             record.self_collect_qty = 0
	#             record.quantity = record.product_uom_qty
	
	@api.depends('move_line_ids','picking_id.state')
	def _compute_move_line_from_picking(self):
		for move in self:
			move = move.with_context(skip_tax_validation=True)
			if move.move_line_ids and len(move.move_line_ids) > 1 and move.picking_id.state != 'cancel':
				move.move_line_check = True
				move.picking_id.sale_id.move_line_check = True
			else:
				move.picking_id.sale_id.move_line_check = False
				move.move_line_check = False

	def _do_unreserve(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')

		if 'driver' in user_type or 'preparer' in user_type or 'installer' in user_type:
			pass
		elif not self.env.user.has_group("xingfloor_custom.xf_sales_manager_group"):
			for record in self:
				user_id = False
				user_name = ''
				if record.picking_id.sale_id.user_id:
					user_id = record.picking_id.sale_id.user_id.id
					user_name = record.picking_id.sale_id.user_id.name
				elif record.picking_id.partner_id.user_id:
					user_id = record.picking_id.partner_id.user_id.id
					user_name = record.picking_id.partner_id.user_id.name
				else:
					pass

				context = self.env.context
				is_combine = context.get('is_combine')
				if user_id and user_id != self.env.user.id and record.picking_id.picking_type_code == 'outgoing' and record.picking_id.state == 'assigned' and is_combine != True:
					raise ValidationError("Sorry, you are not allowed to unreserve this delivery order. This DO is belong to salesperson "+ user_name +'.')
				else:
					pass
		else:
			pass

		moves_to_unreserve = OrderedSet()
		for move in self:
			if move.state == 'cancel' or (move.state == 'done' and move.scrapped) or move.picked:
				# We may have cancelled move in an open picking in a "propagate_cancel" scenario.
				# We may have done move in an open picking in a scrap scenario.
				continue
			elif move.state == 'done':
				raise UserError(_("You cannot unreserve a stock move that has been set to 'Done'."))
			moves_to_unreserve.add(move.id)
		moves_to_unreserve = self.env['stock.move'].browse(moves_to_unreserve)
		ml_to_unlink = OrderedSet()
		moves_not_to_recompute = OrderedSet()
		for ml in moves_to_unreserve.move_line_ids:
			if ml.picked:
				moves_not_to_recompute.add(ml.move_id.id)
				continue
			ml_to_unlink.add(ml.id)
		ml_to_unlink = self.env['stock.move.line'].browse(ml_to_unlink)
		moves_not_to_recompute = self.env['stock.move'].browse(moves_not_to_recompute)
		ml_to_unlink.unlink()
		# `write` on `stock.move.line` doesn't call `_recompute_state` (unlike to `unlink`),
		# so it must be called for each move where no move line has been deleted.
		(moves_to_unreserve - moves_not_to_recompute)._recompute_state()
		return True

	
	@api.onchange('quantity','prepared_qty','product_uom_qty')
	def onchange_prepare_quantity(self):
		for move in self:
			if any(move.quantity < 0 for move in self):
				raise ValidationError(_("Quantiy can't less than 0"))
			if move.picking_id.picking_type_code == 'internal':
				user_type = self.env.user.xf_user_type_ids.mapped('type')
				if user_type and ('preparer' not in user_type and 'admin' not in user_type):
					raise ValidationError("Sorry, you are not allowed to change this prepare transfer")
				elif move.quantity >= 0 and move.prepared_qty != move.quantity:
					move.prepared_qty = move.quantity
				else:
					pass

				if move.prepared_qty > 0 and move.prepared_qty > move.product_uom_qty and not self.env.context.get('is_increase'):
					if move.product_id.virtual_available < move.quantity and move.product_id.product_tmpl_id.type == 'product':
						raise ValidationError("Sorry, you cannot confirm this order. The forecast stock is not enough!")
					else:
						raise ValidationError(_("Prepared quantity can't be greater than the ordered quantity."))

			if move.picking_id.picking_type_code == 'outgoing':
				user_type = self.env.user.xf_user_type_ids.mapped('type')
				if user_type and ('driver' not in user_type and 'admin' not in user_type):
					raise ValidationError("Sorry, you are not allowed to change this delivery transfer")
				# if move.prepared_qty == 0 and move.quantity != 0:
				# 	raise ValidationError(_("This product has not been prepared yet."))
				# if move.prepared_qty > 0 and move.quantity == 0:
				# 	raise ValidationError(_("Delivery quantity can't set to 0"))
				# if move.quantity > 0 and move.quantity > move.prepared_qty:
				# 	raise ValidationError(_("Delivery quantity can't be greater than the prepared quantity."))
				# else:
				# 	pass

	@api.depends('self_collect_qty')
	def _compute_is_self_collect(self):
		for record in self:
			if record.self_collect_qty > 0:
				record.is_self_collect = True
			else:
				record.is_self_collect = False

	@api.depends('move_orig_ids.date', 'move_orig_ids.state', 'state', 'date')
	def _compute_delay_alert_date(self):
		for move in self:
			if move.state in ('done', 'cancel'):
				move.delay_alert_date = False
				continue
			prev_moves = move.move_orig_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.date)
			prev_max_date = max(prev_moves.mapped("date"), default=False)
			if prev_max_date and move.date and prev_max_date > move.date:
				move.delay_alert_date = prev_max_date
			else:
				move.delay_alert_date = False


class StockMoveLine(models.Model):
	_inherit = 'stock.move.line'

	@api.model
	def create(self, vals):
		if 'lot_id' not in vals:
			lot = self.env['stock.lot'].search([
				('product_id', '=', vals.get('product_id')),
				('product_qty', '>', vals.get('quantity')),
			], limit=1)

			if lot:
				vals['lot_id'] = lot.id
		return super(StockMoveLine, self).create(vals)
	
	jobsite_address = fields.Text(
		string="Jobsite Address",
		related="picking_id.jobsite_address",
		store=True
	)

	def _free_reservation(self, product_id, location_id, quantity, lot_id=None, package_id=None, owner_id=None, ml_ids_to_ignore=None):
		""" When editing a done move line or validating one with some forced quantities, it is
		possible to impact quants that were not reserved. It is therefore necessary to edit or
		unlink the move lines that reserved a quantity now unavailable.

		:param ml_ids_to_ignore: OrderedSet of `stock.move.line` ids that should NOT be unreserved
		"""
		self.ensure_one()
		if ml_ids_to_ignore is None:
			ml_ids_to_ignore = OrderedSet()
		ml_ids_to_ignore |= self.ids

		if self.move_id._should_bypass_reservation(location_id):
			return

		# We now have to find the move lines that reserved our now unavailable quantity. We
		# take care to exclude ourselves and the move lines were work had already been done.
		outdated_move_lines_domain = [
			('state', 'not in', ['done', 'cancel']),
			('product_id', '=', product_id.id),
			('lot_id', '=', lot_id.id if lot_id else False),
			('location_id', '=', location_id.id),
			('owner_id', '=', owner_id.id if owner_id else False),
			('package_id', '=', package_id.id if package_id else False),
			('quantity_product_uom', '>', 0.0),
			('picked', '=', False),
			('id', 'not in', tuple(ml_ids_to_ignore)),
		]

		# We take the current picking first, then the pickings with the latest scheduled date
		def current_picking_first(cand):
			return (
				cand.picking_id != self.move_id.picking_id,
				-(cand.picking_id.scheduled_date or cand.move_id.date).timestamp()
				if (cand.picking_id.scheduled_date or cand.move_id.date) and (cand.picking_id or cand.move_id)
				else -cand.id)

		outdated_candidates = self.env['stock.move.line'].search(outdated_move_lines_domain).sorted(current_picking_first)

		# As the move's state is not computed over the move lines, we'll have to manually
		# recompute the moves which we adapted their lines.
		move_to_reassign = self.env['stock.move']
		to_unlink_candidate_ids = set()

		rounding = self.product_uom_id.rounding
		for candidate in outdated_candidates:
			move_to_reassign |= candidate.move_id
			if float_compare(candidate.quantity_product_uom, quantity, precision_rounding=rounding) <= 0:
				quantity -= candidate.quantity_product_uom
				to_unlink_candidate_ids.add(candidate.id)
				if float_is_zero(quantity, precision_rounding=rounding):
					break
			else:
				candidate.quantity -= candidate.product_id.uom_id._compute_quantity(quantity, candidate.product_uom_id, rounding_method='HALF-UP')
				break

		move_line_to_unlink = self.env['stock.move.line'].browse(to_unlink_candidate_ids)
		if self.env['ir.config_parameter'].sudo().get_param('stock.break_mto'):
			for m in (move_line_to_unlink.move_id | move_to_reassign):
				m.write({
					'procure_method': 'make_to_stock',
					'move_orig_ids': [Command.clear()]
				})
		move_line_to_unlink.unlink()
		move_to_reassign._action_assign()