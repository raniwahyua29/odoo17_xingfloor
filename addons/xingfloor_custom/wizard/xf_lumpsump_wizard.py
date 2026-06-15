from odoo import api, fields, models, _
from odoo.tools.misc import format_amount
from odoo.exceptions import ValidationError

class XfLumpsumpWizard(models.TransientModel):
	_name = "xf.lumpsump.wizard"
	_description = "Xingfloor Lump Sum Wizard"


	sale_id = fields.Many2one('sale.order', 'Sale Order')
	amount_untaxed = fields.Float('Untaxed Amount', compute="_compute_amounts", store=True)
	amount_total = fields.Float('Total Amount', compute="_compute_amounts", store=True)
	is_include_tax = fields.Boolean('Is Include Tax')
	lumpsump = fields.Float('Lump Sum')
	lumpsump_minimum = fields.Float('Lump Sum Minimum', compute="_compute_lumpsump_minimum", store=True)
	xf_lumpsump_line_ids = fields.One2many('xf.lumpsump.line.wizard','xf_lumpsump_product_id')
	account_move_id = fields.Many2one('account.move', 'Account Move')


	# @api.depends('xf_lumpsump_line_ids', 'sale_id.pricelist_id', 'sale_id.order_line')
	# def _compute_lumpsump_minimum(self):
	# 	for record in self:
	# 		total_minimum = 0.0
	# 		for line in record.xf_lumpsump_line_ids:
	# 			if line.product_id and record.sale_id.pricelist_id:
	# 				price = record.sale_id.pricelist_id._get_product_price(line.product_id, line.quantity)

	# 				total_minimum += price * line.quantity
	# 		record.lumpsump_minimum = total_minimum

	@api.depends('xf_lumpsump_line_ids', 'sale_id.pricelist_id', 'sale_id.order_line')
	def _compute_lumpsump_minimum(self):
		for record in self:
			total = 0.0
			if record.sale_id:
				for line in record.sale_id.order_line:
					if line.price_unit and line.product_id.pricelist_item_ids and line.product_uom:
						product_price_unit = line._get_display_price()
						fixed_price_unit = product_price_unit / line.product_uom.factor
						fixed_price_unit = round(fixed_price_unit, 2)
						total += fixed_price_unit * line.product_uom_qty
			
			record.lumpsump_minimum = total

	def action_lumpsump(self):
		self.sale_id.is_lumpsum = True
		self.account_move_id.is_lumpsum = True
		if not self.xf_lumpsump_line_ids:
			raise ValidationError("Please add a line first!")
		
		if self.sale_id and self.lumpsump_minimum > self.lumpsump:
			formatted_minimum = format_amount(self.env, self.lumpsump_minimum, self.sale_id.currency_id)
			raise ValidationError(f"Lumpsump cannot be lower than lumpsump minimum! ({formatted_minimum})")
	
		for line in reversed(self.xf_lumpsump_line_ids):
			if line.supply_type_id and line.sale_order_line and not line.sale_order_line.optional_from_popover:
				company = self.sale_id.company_id
				rounding_product = company.xf_rounding_product_id
				if not rounding_product:
					raise ValidationError(_("Set Rounding Product first before using lumpsum feature!"))

				current_amount = self.amount_total if self.is_include_tax else self.amount_untaxed
				target_amount = self.lumpsump

				rounding_taxes = self.sale_id.fiscal_position_id.map_tax(
					rounding_product.taxes_id.filtered(lambda t: not t.company_id or t.company_id == company)
				)

				if self.is_include_tax and rounding_taxes:
					taxes_comp = rounding_taxes.compute_all(
						1.0,
						currency=self.sale_id.currency_id,
						quantity=1,
						product=rounding_product,
						partner=self.sale_id.partner_id
					)
					tax_rate = taxes_comp['total_included'] / taxes_comp['total_excluded'] if taxes_comp['total_excluded'] != 0 else 1.0
				else:
					tax_rate = 1.0

				adjustment = (target_amount - current_amount) / tax_rate

				min_seq = min(self.sale_id.order_line.mapped('sequence') or [10])
				self.env['sale.order.line'].sudo().create({
					'order_id': self.sale_id.id,
					'product_id': rounding_product.id,
					'name': rounding_product.name,
					'product_uom_qty': 1,
					'price_unit': adjustment,
					'tax_id': [(6, 0, rounding_taxes.ids)],
					'product_uom': rounding_product.uom_id.id,
					'sequence': min_seq - 1,
					'is_lumpsum_line': True,
				})

				if self.is_include_tax:
					self.sale_id.sudo().with_context(lumpsump=True)._compute_amounts()
				break

			elif line.account_move_line_id:
				company = self.account_move_id.company_id
				rounding_product = company.xf_rounding_product_id
				if not rounding_product:
					raise ValidationError(_("Set Rounding Product first before using lumpsum feature!"))

				current_amount = self.amount_total if self.is_include_tax else self.amount_untaxed
				target_amount = self.lumpsump

				rounding_taxes = self.account_move_id.fiscal_position_id.map_tax(
					rounding_product.taxes_id.filtered(lambda t: not t.company_id or t.company_id == company)
				)

				if self.is_include_tax and rounding_taxes:
					taxes_comp = rounding_taxes.compute_all(
						1.0,
						currency=self.account_move_id.currency_id,
						quantity=1,
						product=rounding_product,
						partner=self.account_move_id.partner_id
					)
					tax_rate = taxes_comp['total_included'] / taxes_comp['total_excluded'] if taxes_comp['total_excluded'] != 0 else 1.0
				else:
					tax_rate = 1.0

				adjustment = (target_amount - current_amount) / tax_rate

				min_seq = min(self.account_move_id.invoice_line_ids.mapped('sequence') or [10])
				self.env['account.move.line'].sudo().create({
					'move_id': self.account_move_id.id,
					'product_id': rounding_product.id,
					'name': rounding_product.name,
					'quantity': 1,
					'price_unit': adjustment,
					'tax_ids': [(6, 0, rounding_taxes.ids)],
					'account_id': rounding_product.property_account_income_id.id or 
								rounding_product.categ_id.property_account_income_categ_id.id,
					'product_uom_id': rounding_product.uom_id.id,
					'sequence': min_seq - 1,
					'is_lumpsum_line': True,
				})

				if self.is_include_tax:
					self.account_move_id.sudo().with_context(lumpsump=True)._compute_amount()
				break
		return
	
	@api.depends('sale_id.amount_untaxed', 'sale_id.total_amount')
	def _compute_amounts(self):
		for record in self:
			amount_untaxed = 0.0
			amount_total = 0.0
			for line in record.xf_lumpsump_line_ids:
				if line.sale_order_line:
					taxes = line.sale_order_line.tax_id.compute_all(
							line.sale_order_line.price_unit,
							currency=line.sale_order_line.currency_id,
							quantity=line.quantity,
							product=line.sale_order_line.product_id,
							partner=line.sale_order_line.order_id.partner_id
						)
				else:
					taxes = line.account_move_line_id.tax_ids.compute_all(
						line.price_unit,
						currency=line.account_move_line_id.currency_id,
						quantity=line.quantity,
						product=line.product_id,
						partner=line.account_move_line_id.partner_id
					)
				tax_rate = taxes['total_included'] / taxes['total_excluded'] if taxes['total_excluded'] != 0 else 1

				untaxed_price = line.price_unit * line.quantity
				total_price = (line.price_unit * line.quantity) * tax_rate
				
				amount_untaxed += untaxed_price
				amount_total += total_price
				
			
			record.amount_untaxed = amount_untaxed
			record.amount_total = amount_total


class XfLumpsumpLineWizard(models.TransientModel):
	_name = "xf.lumpsump.line.wizard"
	_description = "Xingfloor Lump Sum Line Wizard"

	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
	xf_lumpsump_product_id = fields.Many2one('xf.lumpsump.wizard',ondelete='cascade')
	product_id = fields.Many2one('product.product', 'Product')
	quantity = fields.Float('Quantity')
	price_unit = fields.Float('Price Unit')
	product_uom = fields.Many2one('uom.uom', 'Unit of Measure')
	sale_order_line = fields.Many2one('sale.order.line', 'Sale Order Line')
	account_move_line_id = fields.Many2one('account.move.line', 'Account Move Line')