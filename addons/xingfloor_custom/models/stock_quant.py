# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from psycopg2 import Error, OperationalError
from lxml import etree

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, date
from odoo.osv import expression
from odoo.tools.float_utils import float_compare, float_is_zero, float_round


class StockQuant(models.Model):
	_inherit = 'stock.quant'

	decrease_reason = fields.Char('Decrease Reason')
	is_lot = fields.Boolean('Is Lot', help="Used when product tracking is lot number", compute="_compute_is_lot", store=True)
	active = fields.Boolean('Active', default=True)

	@api.depends('product_id','product_id.tracking')
	def _compute_is_lot(self):
		for quant in self:
			if quant.product_id and quant.product_id.tracking == 'lot':
				quant.is_lot = True
			else:
				quant.is_lot = False



	def action_apply_inventory(self):
		products_tracked_without_lot = []
		decreased_quants = []
		increased_products = self.env['product.product']
		for quant in self:
			context = self.env.context
			if quant.inventory_diff_quantity < 0 and context.get('is_apply_inventory') == True:
				decrease_wiz = self.env['xf.decrease.stock.wizard'].create({
					'quant_id': quant.id,
					'product_id': quant.product_id.id,
					'inventory_diff_quantity': quant.inventory_diff_quantity,
					'qty_available': quant.quantity,
					'reserved_quantity': quant.reserved_quantity
				})

				return {
					'name': 'Decrease Reason',
					'type': 'ir.actions.act_window',
					'view_mode': 'form',
					'views': [(False, 'form')],
					'res_model': 'xf.decrease.stock.wizard',
					'target': 'new',
					'res_id': decrease_wiz.id
				}

			if quant.inventory_diff_quantity < 0:
				decreased_quants.append((quant.product_id, quant.decrease_reason))

			if quant.inventory_diff_quantity > 0:
				adjuast_qty = quant.quantity + quant.inventory_diff_quantity
				self.env['xf.stock.adjustment.history'].create({
					'product_id': quant.product_id.id,
					'old_qty': quant.quantity,
					'adjuast_qty': adjuast_qty,
					'assigner_id': self.env.user.id,
				})
				increased_products |= quant.product_id

			rounding = quant.product_uom_id.rounding
			if fields.Float.is_zero(quant.inventory_diff_quantity, precision_rounding=rounding)\
					and fields.Float.is_zero(quant.inventory_quantity, precision_rounding=rounding)\
					and fields.Float.is_zero(quant.quantity, precision_rounding=rounding):
				continue
			if quant.product_id.tracking in ['lot', 'serial'] and\
					not quant.lot_id and quant.inventory_quantity != quant.quantity and not quant.quantity:
				products_tracked_without_lot.append(quant.product_id.id)
		# for some reason if multi-record, env.context doesn't pass to wizards...
		ctx = dict(self.env.context or {})
		ctx['default_quant_ids'] = self.ids
		quants_outdated = self.filtered(lambda quant: quant.is_outdated)
		if quants_outdated:
			ctx['default_quant_to_fix_ids'] = quants_outdated.ids
			return {
				'name': _('Conflict in Inventory Adjustment'),
				'type': 'ir.actions.act_window',
				'view_mode': 'form',
				'views': [(False, 'form')],
				'res_model': 'stock.inventory.conflict',
				'target': 'new',
				'context': ctx,
			}
		if products_tracked_without_lot:
			ctx['default_product_ids'] = products_tracked_without_lot
			return {
				'name': _('Tracked Products in Inventory Adjustment'),
				'type': 'ir.actions.act_window',
				'view_mode': 'form',
				'views': [(False, 'form')],
				'res_model': 'stock.track.confirmation',
				'target': 'new',
				'context': ctx,
			}

		self._apply_inventory()
		self.inventory_quantity_set = False

		for product_id, decrease_reason in decreased_quants:
			# Shift soft reservations backward if needed
			soft_reservations = self.env['xf.soft.reservation'].sudo().search([
				('product_id', '=', product_id.id),
				('status', 'in', ['reserved', 'waiting', 'partial'])
			], order='sequence desc, id desc')
			
			total_reserved = sum(soft_reservations.mapped('reserve_qty'))
			new_available_qty = product_id.qty_available
			if new_available_qty < total_reserved:
				shortage = total_reserved - new_available_qty
				for sr in soft_reservations:
					if shortage <= 0:
						break
					if sr.reserve_qty > 0:
						shift_qty = min(shortage, sr.reserve_qty)
						old_reserve = sr.reserve_qty
						old_queue = sr.queue_qty
						
						incoming_pos = self.env['purchase.order.line'].sudo().search([
							('product_id', '=', product_id.id),
							('state', 'in', ['purchase', 'done'])
						], order='date_planned asc')
						incoming_po = incoming_pos.filtered(lambda p: p.qty_received < p.product_qty)
						total_incoming = sum(p.product_qty - p.qty_received for p in incoming_po)

						prior_queued = self.env['xf.soft.reservation'].sudo().search([
							('product_id', '=', product_id.id),
							('queue_qty', '>', 0),
							('sequence', '<', sr.sequence)
						])
						prior_queue_qty = sum(prior_queued.mapped('queue_qty'))
						available_for_this = total_incoming - prior_queue_qty

						eta_date = False
						if incoming_po and available_for_this > 0:
							first_po = incoming_po[0]
							eta_date = first_po.date_planned or first_po.order_id.date_planned
							if available_for_this >= (sr.queue_qty + shift_qty):
								po_details = f"Covered by PO {first_po.order_id.name}"
							else:
								po_details = f"Partially covered by PO {first_po.order_id.name}"
						else:
							po_details = "Need to do adjustment or Purchase Order"

						sr.sudo().write({
							'reserve_qty': sr.reserve_qty - shift_qty,
							'queue_qty': sr.queue_qty + shift_qty,
							'eta_date': eta_date,
							'po_details': po_details
						})
						shortage -= shift_qty
						
						def fmt_qty(qty):
							return int(qty) if qty == int(qty) else round(qty, 2)
						
						uom_name = sr.uom_id.name if sr.uom_id else product_id.uom_id.name
						
						history_desc = f"Stock adjusted by {self.env.user.name}, reason: {decrease_reason or 'Inventory Adjustment'}. Reserve qty decreased from {fmt_qty(old_reserve)} {uom_name} to {fmt_qty(sr.reserve_qty)} {uom_name} Queue qty increased from {fmt_qty(old_queue)} {uom_name} to {fmt_qty(sr.queue_qty)} {uom_name}"
						self.env['xf.soft.reservation.history'].sudo().create({
							'reservation_id': sr.id,
							'action_type': 'updated',
							'description': history_desc,
							'user_id': self.env.user.id,
							'recipient_id': sr.salesperson_id.id
						})
						
						if sr.salesperson_id and sr.salesperson_id.partner_id:
							partner = sr.salesperson_id.partner_id
							msg = f"Your soft reservation for {product_id.name} on order {sr.order_id.name if sr.order_id else 'Unknown'} was modified due to a stock decrease ({decrease_reason or 'Inventory Adjustment'}). Reserved qty reduced by {shift_qty}."
							self.env['mail.message'].sudo().create({
								'body': msg,
								'subtype_id': self.env.ref("mail.mt_note").id,
								'model': 'sale.order',
								'res_id': sr.order_id.id if sr.order_id else False,
								'partner_ids': partner,
								'message_type': 'notification',
								'record_name': sr.order_id.name if sr.order_id else ''
							})
							self.env['bus.bus'].sudo()._sendone(
								partner, 'simple_notification', {
									'title': "Soft Reservation Adjusted",
									'message': msg,
									'type': 'danger',
									'sticky': True
								}
							)

		if increased_products:
			self.env['sale.order'].sudo()._reallocate_soft_reservations(increased_products)