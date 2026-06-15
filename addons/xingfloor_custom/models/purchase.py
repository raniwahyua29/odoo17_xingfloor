from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError
from collections import defaultdict
from datetime import datetime
from odoo.fields import Command
from dateutil.relativedelta import relativedelta

from odoo.tools.float_utils import float_compare, float_is_zero, float_round
from odoo.tools.misc import clean_context, OrderedSet, groupby
from odoo.tools import float_is_zero, format_date, float_round, float_compare
import re
class PurchaseOrder(models.Model):
	_inherit = 'purchase.order'

	sale_ids = fields.Many2many('sale.order', 'xf_sale_purchase_rel','xf_sale_id','purchase_id',string="Sales Order", compute="_compute_sale_ids", store=True)
	is_lh_order = fields.Boolean('LH Order', tracking=True)
	internal_note_display = fields.Html(string="Notes")
	has_notes_content = fields.Boolean(compute='_compute_has_notes_content',store=False)
	shipping_to = fields.Char(string="Ship To", store=True, default=lambda self: ", ".join(filter(None, [self.env.company.street, self.env.company.street2])))
	number = fields.Char(string="Fax", store=True)

	def copy(self, default=None):
		for order in self:
			default = dict(default or {})
			default.update({
				'is_lh_order': False,

			})

		return super(PurchaseOrder, self).copy(default=default)

	def _prepare_invoice(self):
		"""Prepare the dict of values to create the new invoice for a purchase order.
		"""
		self.ensure_one()
		move_type = self._context.get('default_move_type', 'in_invoice')

		partner_invoice = self.env['res.partner'].browse(self.partner_id.address_get(['invoice'])['invoice'])
		partner_bank_id = self.partner_id.commercial_partner_id.bank_ids.filtered_domain(['|', ('company_id', '=', False), ('company_id', '=', self.company_id.id)])[:1]
		invoice_vals = {
			'ref': self.partner_ref or '',
			'move_type': move_type,
			'narration': self.notes,
			'currency_id': self.currency_id.id,
			'partner_id': partner_invoice.id,
			'fiscal_position_id': (self.fiscal_position_id or self.fiscal_position_id._get_fiscal_position(partner_invoice)).id,
			'payment_reference': self.partner_ref or '',
			'partner_bank_id': partner_bank_id.id,
			'invoice_origin': self.name,
			'invoice_payment_term_id': self.payment_term_id.id,
			'invoice_line_ids': [],
			'company_id': self.company_id.id,
			'is_lh_order': self.is_lh_order,
			'reference_no': self.name,
		}
		return invoice_vals

	@api.model
	def create(self, vals):
		seq_date = fields.Datetime.context_timestamp(self, datetime.now())
		year = seq_date.strftime('%y')
		month = seq_date.strftime('%m')
		sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.purchase.order'),('company_id','=',self.env.company.id)], limit=1)

		if sequence:
			prefix = sequence.prefix or ''
			padding = sequence.padding or 0
			last_order = self.env['purchase.order'].sudo().search(
				[('name', 'like', f"{prefix}{year}{month}%")], order='name desc', limit=1
			)
			
			number_po = sequence.number_next_actual
			if last_order and prefix in last_order.name:
				last_number = last_order.name.replace(f"{prefix}{year}{month}", '')
				if last_number.isdigit():
					number_po = int(last_number) + sequence.number_increment

			while True:
				next_number = f"{prefix}{year}{month}{str(number_po).zfill(padding)}"
				if not self.env['purchase.order'].search([('name', '=', next_number)]):
					vals['name'] = next_number
					sequence.number_next_actual = number_po + sequence.number_increment
					break
				number_po += sequence.number_increment

		return super(PurchaseOrder, self).create(vals)

	@api.model
	def write(self, vals):
		for data in self:
			if data.sale_ids and data.date_planned and vals.get('date_planned') != False:
				old = data.date_planned.strftime('%d-%m-%Y')
				today = datetime.now()
				date_obj = today
				if vals.get('date_planned'):
					date_obj = datetime.strptime(vals.get('date_planned'), '%Y-%m-%d %H:%M:%S')
				new = date_obj.strftime('%d-%m-%Y')
				if old != new:
					new_date_planned = date_obj.strftime('%d %b %Y')
					old_date_planned = data.date_planned.strftime('%d %b %Y')
					if old_date_planned == False:
						old_date_planned = '-'

					display_message = f"The expected arrival date has been changed from {old_date_planned} to {new_date_planned} on Purchase order {data.name}"
					for sale in data.sale_ids:
						summary = "Expected Arrival Notification"
						sale.activity_schedule(
							summary=summary,
							note=display_message,
							user_id=sale.user_id.id,
						)
						sale.user_id.firebase_fcm_send(title=summary, body=display_message)

			if data.sale_ids and data.date_planned and vals.get('date_planned') == False:
				old_date_planned = data.date_planned.strftime('%d %b %Y')
				display_message = f"The expected arrival date {old_date_planned} has been removed on Purchase order {data.name}"
				for sale in data.sale_ids:
					summary = "Expected Arrival Notification"
					sale.activity_schedule(
						summary=summary,
						note=display_message,
						user_id=sale.user_id.id,
					)
					sale.user_id.firebase_fcm_send(title=summary, body=display_message)

		res = super(PurchaseOrder, self).write(vals)
		if 'date_planned' in vals:
			self.with_context(notify_eta_change=True)._update_soft_reservations_eta()
		return res

	def _prepare_picking(self):
		res = super()._prepare_picking()
		# copy shipping_to to picking note or custom field
		if self.shipping_to:
			res['shipping_to'] = self.shipping_to
		return res

	# def onchange_change_expected_arrival(self):
	# 	if self.date_planned:
	# 		date_planned = self.date_planned.strftime('%d %b %Y')
	# 		display_message = f"The expected arrival date has change to {date_planned} on Purchase order {self.name}"
	# 		for sale in self.sale_ids:
	# 			sale.message_post(body=display_message)
	# 	else:
	# 		date_planned = self.date_planned.strftime('%d %b %Y')
	# 		display_message = f"The expected arrival date removed by {self.env.user.name} on purchase order {self.name}"
	# 		for sale in self.sale_ids:
	# 			sale.message_post(body=display_message)


	@api.depends('date_planned')
	def _compute_sale_ids(self, read=True):
		for order in self:
			order.sale_ids = False
			# if order.date_planned:
			# 	ins = self.env['stock.move'].search([])
			# 	ins_per_product = defaultdict(list)
			# 	for in_ in ins:
			# 		ins_per_product[in_.product_id.id].append({
			# 			'qty': in_.product_qty,
			# 			'move': in_,
			# 			'move_dests': in_._rollup_move_dests()
			# 		})

			# 	lines = []
			# 	for pol in order.order_line:
			# 		for in_ in ins_per_product[pol.product_id.id]:
			# 			product_rounding = pol.product_id.uom_id.rounding
			# 			if float_is_zero(in_['qty'], precision_rounding=product_rounding):
			# 				continue
			# 			lines.append(self._prepare_report_line(in_['qty'], move_in=in_['move'], read=read))

			# 	purchase_list = []
			# 	sale_list = []
			# 	if lines:
			# 		for po in lines:
			# 			document_po_name = po.get('document_in', {}).get('_name') if isinstance(po.get('document_in'), dict) else None
			# 			document_po_id = po.get('document_in', {}).get('id') if isinstance(po.get('document_in'), dict) else None
			# 			if document_po_name and document_po_name == 'purchase.order':
			# 				purchase_list.append(document_po_id)

			# 		for line in lines:
			# 			if line and line.get('document_in'):
			# 				# Assuming 'data' is the dictionary that contains this structure:
			# 				document_in_name = line.get('document_in', {}).get('_name')
			# 				document_in_id = line.get('document_in', {}).get('id')

			# 				if document_in_name == 'sale.order' and purchase_list and order.id in purchase_list:
			# 					sale_list.append(document_in_id)

			# 	sale_ids = self.env['sale.order'].search([('id','in',sale_list)])
			# 	order.sale_ids = sale_ids

			# else:
			# 	order.sale_ids = False

	def _prepare_report_line(self, quantity, move_out=None, move_in=None, replenishment_filled=True, product=False, reserved_move=False, in_transit=False, read=True):
		product = product or (move_out.product_id if move_out else move_in.product_id)
		is_late = move_out.date < move_in.date if (move_out and move_in) else False

		move_to_match_ids = self.env.context.get('move_to_match_ids') or []
		move_in_id = move_in.id if move_in else None
		move_out_id = move_out.id if move_out else None
		line = {
			'document_in': False,
			'document_out': False,
			'receipt_date': False,
			'delivery_date': False,
			'product': {
				'id': product.id,
				'display_name': product.display_name,
			},
			'replenishment_filled': replenishment_filled,
			'is_late': is_late,
			'quantity': float_round(quantity, precision_rounding=product.uom_id.rounding),
			'move_out': move_out,
			'move_in': move_in,
			'reservation': self._get_reservation_data(reserved_move) if reserved_move else False,
			'in_transit': in_transit,
			'is_matched': any(move_id in [move_in_id, move_out_id] for move_id in move_to_match_ids),
			'uom_id' : product.uom_id.read()[0] if read else product.uom_id,
		}
		if move_in:
			document_in = move_in._get_source_document()
			line.update({
				'move_in' : move_in.read()[0] if read else move_in,
				'document_in' : {
					'_name' : document_in._name,
					'id' : document_in.id,
					'name' : document_in.display_name,
				} if document_in else False,
				'receipt_date': format_date(self.env, move_in.date),
			})

		if move_out:
			document_out = move_out._get_source_document()
			line.update({
				'move_out' : move_out.read()[0] if read else move_out,
				'document_out' : {
					'_name' : document_out._name,
					'id' : document_out.id,
					'name' : document_out.display_name,
					'user_id': document_out.user_id.name,
				} if document_out else False,
				'delivery_date': format_date(self.env, move_out.date),
			})
			if move_out.picking_id and read:
				line['move_out'].update({
					'picking_id': move_out.picking_id.read(fields=['id', 'priority'])[0],
				})
		return line

	@api.depends('notes')
	def _compute_has_notes_content(self):
		"""Check if notes field has actual content"""
		for record in self:
			if not record.notes:
				record.has_notes_content = False
			else:
				# Remove HTML tags
				text = re.sub(r'<[^>]+>', '', record.notes)
				# Remove whitespace
				text = text.strip()
				record.has_notes_content = bool(text)


	def _update_soft_reservations_eta(self):
		for purchase in self:
			for line in purchase.order_line:
				if line.product_id and line.product_qty > 0:
					queued_reservations = self.env['xf.soft.reservation'].sudo().search([
						('product_id', '=', line.product_id.id),
						('queue_qty', '>', 0)
					], order='sequence asc')
					
					if queued_reservations:
						incoming_pos = self.env['purchase.order.line'].sudo().search([
							('product_id', '=', line.product_id.id),
							('state', 'in', ['purchase', 'done'])
						], order='date_planned asc')
						incoming_po = incoming_pos.filtered(lambda p: p.qty_received < p.product_qty)
						
						total_incoming = sum(p.product_qty - p.qty_received for p in incoming_po)
						
						for req in queued_reservations:
							eta_date = False
							po_details = False
							if incoming_po and total_incoming > 0:
								first_po = incoming_po[0]
								eta_date = first_po.date_planned or first_po.order_id.date_planned
								if total_incoming >= req.queue_qty:
									po_details = f"Covered by PO {first_po.order_id.name}"
								else:
									po_details = f"Partially covered by PO {first_po.order_id.name}"
								total_incoming -= req.queue_qty
							else:
								po_details = "Need to do adjustment or Purchase Order"
							
							old_eta = req.eta_date
							req.sudo().write({
								'eta_date': eta_date,
								'po_details': po_details
							})

							if self.env.context.get('notify_eta_change') and old_eta != eta_date:
								if req.sale_line_id and req.sale_line_id.order_id:
									sale_order = req.sale_line_id.order_id
									old_eta_str = old_eta.strftime('%d %b %Y') if old_eta else '-'
									new_eta_str = eta_date.strftime('%d %b %Y') if eta_date else '-'
									msg = f"The expected arrival date for {line.product_id.display_name} has changed from {old_eta_str} to {new_eta_str}."
									sale_order.activity_schedule(
										summary="ETA Changed Notification",
										note=msg,
										user_id=sale_order.user_id.id,
									)
									if hasattr(sale_order.user_id, 'firebase_fcm_send'):
										sale_order.user_id.firebase_fcm_send(title="ETA Changed", body=msg)

	def button_confirm(self):
		res = super(PurchaseOrder, self).button_confirm()
		self._update_soft_reservations_eta()
		return res


	def button_cancel(self):
		res = super(PurchaseOrder, self).button_cancel()
		self._update_soft_reservations_eta()
		return res
class PurchaseOrderLine(models.Model):
	_inherit = 'purchase.order.line'

	analytic_account_id = fields.Many2one('account.analytic.account', 'Analytic Account', store=True, compute="_compute_analytic_account")

	@api.depends('order_id.is_lh_order')
	def _compute_analytic_account(self):
		for line in self:
			analytic_account_id = self.env['account.analytic.account'].sudo().search([('is_lh_order','=',True)], limit=1)
			if line.order_id.is_lh_order and analytic_account_id:
				line.analytic_account_id = analytic_account_id
				line.analytic_distribution = {analytic_account_id.id: 100.0}
			else:
				line.analytic_distribution = {}
				line.analytic_account_id = False


	def _prepare_account_move_line(self, move=False):
		self.ensure_one()
		aml_currency = move and move.currency_id or self.currency_id
		date = move and move.date or fields.Date.today()
		res = {
			'display_type': self.display_type or 'product',
			'name': self.name,
			'product_id': self.product_id.id,
			'product_uom_id': self.product_uom.id,
			'quantity': self.qty_to_invoice,
			'discount': self.discount,
			'price_unit': self.currency_id._convert(self.price_unit, aml_currency, self.company_id, date, round=12),
			'tax_ids': [(6, 0, self.taxes_id.ids)],
			'purchase_line_id': self.id,
			'analytic_account_id': self.analytic_account_id.id,
			'analytic_distribution': self.analytic_distribution,
		}
		if self.analytic_distribution and not self.display_type:
			res['analytic_distribution'] = self.analytic_distribution
		return res
	
	def write(self, vals):
		res = super(PurchaseOrderLine, self).write(vals)
		if 'date_planned' in vals:
			orders = self.mapped('order_id')
			orders.with_context(notify_eta_change=True)._update_soft_reservations_eta()
		return res
	
	