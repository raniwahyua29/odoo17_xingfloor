from odoo import models, fields
from odoo.exceptions import ValidationError

class XfDecreaseStockWizard(models.TransientModel):
	_name = 'xf.decrease.stock.wizard'
	_description = 'Decrease Stock'
	_inherit = ['mail.thread', 'mail.activity.mixin']

	quant_id = fields.Many2one('stock.quant', 'Quant')
	decrease_reason = fields.Char('Decrease Reason')
	product_id = fields.Many2one('product.product', 'Product')
	inventory_diff_quantity = fields.Float('Difference')
	qty_available = fields.Float('Stock On Hand')
	reserved_quantity = fields.Float('Reserved Quantity')

	def action_submit_decrease_reason(self):
		if self.decrease_reason == False:
			raise ValidationError('Please input the reason.')

		adjuast_qty = self.qty_available + self.inventory_diff_quantity
		self.env['xf.stock.adjustment.history'].create({
			'product_id': self.product_id.id,
			'old_qty': self.qty_available,
			'adjuast_qty': adjuast_qty,
			'assigner_id': self.env.user.id,
			'decrease_reason': self.decrease_reason,
		})
		self.quant_id.write({'decrease_reason': self.decrease_reason})
		self.quant_id.with_context(is_apply_inventory=False).action_apply_inventory()

		orders = self.env['sale.order.line'].sudo().search([
			('order_id.company_id','=',self.env.company.id),
			('product_id','=',self.product_id.id),
			('order_id.state','not in',['draft','sent'])
		])
		if orders:
			salespersons = orders.mapped('order_id.user_id')
			users = self.env['res.users'].sudo().search([('id','in',salespersons.ids)])
			partner_ids = users.mapped('partner_id')
			for partner in partner_ids:
				qty_available = self.qty_available if self.qty_available % 2 == 1 else int(self.qty_available)
				decrease_stock = qty_available + self.inventory_diff_quantity
				if decrease_stock.is_integer():
					decrease_stock = int(decrease_stock)
				message = f"{self.env.user.name} has adjusted the stock of the product {self.product_id.name} to be lower than previouus stock. This is due to {self.decrease_reason}. The decrease stock is from {qty_available} qty to {decrease_stock} qty."
				self.env['mail.message'].sudo().create({
					'body': message,
					'subtype_id': self.env.ref("mail.mt_note").id,
					'model': 'product.template',
					'res_id': self.product_id.product_tmpl_id.id,
					'partner_ids': partner,
					'message_type': 'notification',
					'record_name': self.product_id.name
				})

				self.env['bus.bus'].sudo()._sendone(
					partner, 'simple_notification', {
						'title': "Decrease Stock",
						'message': message,
						'sticky': False
					}
				)

				if adjuast_qty < self.reserved_quantity:
					reserved_quantity = self.reserved_quantity
					if reserved_quantity % 2 == 0:
						reserved_quantity = int(reserved_quantity)
					message = f"{self.env.user.name} has adjusted stock below the reserve quantity.\nProduct: {self.product_id.name}\nReserved Quantity: {reserved_quantity} Qty"
					self.env['mail.message'].sudo().create({
						'body': message,
						'subtype_id': self.env.ref("mail.mt_note").id,
						'model': 'product.template',
						'res_id': self.product_id.product_tmpl_id.id,
						'partner_ids': partner,
						'message_type': 'notification',
						'record_name': self.product_id.name
					})


					self.env['bus.bus'].sudo()._sendone(
						partner, 'simple_notification', {
							'title': "Decrease Below Reserved Stock",
							'message': message,
							'type': 'danger',
							'sticky': True
						}
					)
					