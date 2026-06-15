from odoo import models, api, fields, _, SUPERUSER_ID
from odoo.fields import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tools import frozendict
class SaleAdvancePaymentInv(models.TransientModel):
	_inherit = 'sale.advance.payment.inv'

	def _prepare_down_payment_section_values(self, order):
		context = {'lang': order.partner_id.lang}
		sequence = order.order_line and order.order_line[-1].sequence + 1 or 10
		if context.get('sequence'):
			sequence = context.get('sequence')
		so_values = {
			'name': _('Downpayment'),
			'product_uom_qty': 0.0,
			'order_id': order.id,
			'display_type': 'line_section',
			'is_downpayment': True,
			'sequence': sequence,
		}

		del context
		return so_values

	@api.model
	def default_get(self, fields):
		res = super(SaleAdvancePaymentInv, self).default_get(fields)
		active_ids = self.env.context.get('active_ids')
		orders = self.env['sale.order'].browse(active_ids)
		if orders:
			for order in orders:
				if order.amount_total == 0:
					raise ValidationError("Please input the price first ("+ order.name + ")")
		return res

	def _prepare_down_payment_lines_values(self, order):
		"""Override to handle zero price_unit case"""
		self.ensure_one()

		if self.advance_payment_method == 'percentage':
			percentage = self.amount / 100
		else:
			percentage = self.fixed_amount / order.amount_total if order.amount_total else 1

		order_lines = order.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment)
		base_downpayment_lines_values = self._prepare_base_downpayment_line_values(order)

		tax_base_line_dicts = [
			line._convert_to_tax_base_line_dict(
				analytic_distribution=line.analytic_distribution,
				handle_price_include=False
			)
			for line in order_lines
		]
		computed_taxes = self.env['account.tax']._compute_taxes(tax_base_line_dicts)
		down_payment_values = []
		for line, tax_repartition in computed_taxes['base_lines_to_update']:
			taxes = line['taxes'].flatten_taxes_hierarchy()
			fixed_taxes = taxes.filtered(lambda tax: tax.amount_type == 'fixed')
			down_payment_values.append([
				taxes - fixed_taxes,
				line['analytic_distribution'],
				tax_repartition['price_subtotal']
			])
			for fixed_tax in fixed_taxes:
				if fixed_tax.price_include:
					continue

				if fixed_tax.include_base_amount:
					pct_tax = taxes[list(taxes).index(fixed_tax) + 1:]\
						.filtered(lambda t: t.is_base_affected and t.amount_type != 'fixed')
				else:
					pct_tax = self.env['account.tax']
				down_payment_values.append([
					pct_tax,
					line['analytic_distribution'],
					line['quantity'] * fixed_tax.amount
				])

		downpayment_line_map = {}
		analytic_map = {}
		for tax_id, analytic_distribution, price_subtotal in down_payment_values:
			grouping_key = frozendict({'tax_id': tuple(sorted(tax_id.ids))})
			downpayment_line_map.setdefault(grouping_key, {
				**base_downpayment_lines_values,
				**grouping_key,
				'product_uom_qty': 0.0,
				'price_unit': 0.0,
			})
			downpayment_line_map[grouping_key]['price_unit'] += price_subtotal
			if analytic_distribution:
				analytic_map.setdefault(grouping_key, [])
				analytic_map[grouping_key].append((price_subtotal, analytic_distribution))

		for key, line_vals in downpayment_line_map.items():
			if analytic_map.get(key):
				line_analytic_distribution = {}
				for price_subtotal, account_distribution in analytic_map[key]:
					for account, distribution in account_distribution.items():
						line_analytic_distribution.setdefault(account, 0.0)
						if line_vals.get('price_unit', 0) != 0:
							line_analytic_distribution[account] += price_subtotal / line_vals['price_unit'] * distribution
				line_vals['analytic_distribution'] = line_analytic_distribution
			line_vals['price_unit'] = order.currency_id.round(line_vals['price_unit'] * percentage)

		return list(downpayment_line_map.values())

	def _create_invoices(self, sale_orders):
		self.ensure_one()
		is_lh_order = sale_orders.filtered(lambda x: x.is_lh_order)
		if self.advance_payment_method == 'delivered' and not is_lh_order:
			return sale_orders._create_invoices(final=self.deduct_down_payments, grouped=not self.consolidated_billing)
		elif self.advance_payment_method == 'delivered' and is_lh_order:
			for sale in sale_orders:
				down_payment_line_added = sale.order_line.filtered(lambda x: x.is_downpayment)
				if down_payment_line_added:
					sale.with_context(lh_fully_downpayment=True).create_lh_invoices()
				else:
					sale.with_context(advance_payment_method=self.advance_payment_method, amount=self.amount, fixed_amount=self.fixed_amount).create_lh_invoices()
		else:
			self.sale_order_ids.ensure_one()
			self = self.with_company(self.company_id)
			order = self.sale_order_ids
			invoice = self.env['account.move']
			if order.is_lh_order:
				install_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id'))
				install_lines = order.order_line.filtered(lambda x: x.product_id.id == install_product)[:1]

				if not self.product_id:
					self.company_id.sudo().sale_down_payment_product_id = self.env['product.product'].create(
						self._prepare_down_payment_product_values()
					)
					self._compute_product_id()

				SaleOrderline = self.env['sale.order.line'].with_context(sale_no_log_for_new_lines=True)
				if not any(line.display_type and line.is_downpayment for line in order.order_line):
					if install_lines:
						last_lines = install_lines.sequence
						SaleOrderline.create(
							self.with_context(sequence=last_lines+1)._prepare_down_payment_section_values(order)
						)
					else:
						SaleOrderline.create(
							self._prepare_down_payment_section_values(order)
						)

				dp_vals = self._prepare_down_payment_lines_values(order)
				
				dp_vals = sorted(
					dp_vals,
					key=lambda v: abs(v.get('price_unit', 0.0)),
					reverse=True
				)[:1]
				
				down_payment_lines = SaleOrderline.create(dp_vals)
				order.with_context(lh_downpayment=True,advance_payment_method=self.advance_payment_method, amount=self.amount/100, fixed_amount=self.fixed_amount).create_lh_invoices()
			else:
				if not self.product_id:
					self.company_id.sudo().sale_down_payment_product_id = self.env['product.product'].create(
						self._prepare_down_payment_product_values()
					)
					self._compute_product_id()

				SaleOrderline = self.env['sale.order.line'].with_context(sale_no_log_for_new_lines=True)
				if not any(line.display_type and line.is_downpayment for line in order.order_line):
					SaleOrderline.create(
						self._prepare_down_payment_section_values(order)
					)

				dp_vals = self._prepare_down_payment_lines_values(order)

				dp_vals = sorted(
					dp_vals,
					key=lambda v: abs(v.get('price_unit', 0.0)),
					reverse=True
				)[:1]

				down_payment_lines = SaleOrderline.create(dp_vals)

				invoice = self.env['account.move'].sudo().create(
					self._prepare_invoice_values(order, down_payment_lines)
				)

				if self.advance_payment_method == 'fixed':
					delta_amount = (invoice.amount_total - self.fixed_amount) * (1 if invoice.is_inbound() else -1)
					invoice.advance_payment_method = 'fixed'
					invoice.fixed_amount = self.fixed_amount
					if not order.currency_id.is_zero(delta_amount):
						receivable_line = invoice.line_ids\
							.filtered(lambda aml: aml.account_id.account_type == 'asset_receivable')[:1]
						product_lines = invoice.line_ids\
							.filtered(lambda aml: aml.display_type == 'product')
						tax_lines = invoice.line_ids\
							.filtered(lambda aml: aml.tax_line_id.amount_type not in (False, 'fixed'))

						if product_lines and tax_lines and receivable_line:
							line_commands = [Command.update(receivable_line.id, {
								'amount_currency': receivable_line.amount_currency + delta_amount,
							})]
							delta_sign = 1 if delta_amount > 0 else -1
							for lines, attr, sign in (
								(product_lines, 'price_total', -1),
								(tax_lines, 'amount_currency', 1),
							):
								remaining = delta_amount
								lines_len = len(lines)
								for line in lines:
									if order.currency_id.compare_amounts(remaining, 0) != delta_sign:
										break
									amt = delta_sign * max(
										order.currency_id.rounding,
										abs(order.currency_id.round(remaining / lines_len)),
									)
									remaining -= amt
									line_commands.append(Command.update(line.id, {attr: line[attr] + amt * sign}))
							invoice.line_ids = line_commands

				invoice = invoice.sudo(self.env.su)
				if self.advance_payment_method == 'percentage':
					invoice.advance_payment_method = 'percentage'
					invoice.percentage_downpayment = self.amount/100

				poster = self.env.user._is_internal() and self.env.user.id or SUPERUSER_ID
				invoice.with_user(poster).message_post_with_source(
					'mail.message_origin_link',
					render_values={'self': invoice, 'origin': order},
					subtype_xmlid='mail.mt_note',
				)

				title = _("Down payment invoice")
				order.with_user(poster).message_post(
					body=_("%s has been created", invoice._get_html_link(title=title)),
				)
			return invoice


	def _prepare_invoice_values(self, order, so_lines):
		self.ensure_one()

		down_payment_dict = {}

		for line in so_lines:
			product_id = line.product_id.id
			if product_id not in down_payment_dict:
				down_payment_dict[product_id] = Command.create(
					line._prepare_invoice_line(
						name=self._get_down_payment_description(order),
						quantity=1.0,
					)
				)
		down_payment_lines = list(down_payment_dict.values())
		
		not_duplicated_lines = set()
		other_lines = []
		for line in order.order_line:
			if line in so_lines:
				continue
			if line.product_id.id not in not_duplicated_lines and line.product_id.id not in down_payment_lines:
				not_duplicated_lines.add(line.product_id.id)
				other_lines.append(Command.create(
					line._prepare_invoice_line(
						quantity=0,
						price_unit=0,
					)
				))

		invoice_lines = down_payment_lines + other_lines

		return {
			**order._prepare_invoice(),
			'invoice_line_ids': invoice_lines,
			'is_lumpsum': order.is_lumpsum,
		}