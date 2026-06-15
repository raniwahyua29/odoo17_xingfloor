from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo import _
class XingfloorChangeCustomerWizard(models.TransientModel):
	_name = 'xf.change.customer.wizard'
	_description = 'Xingfloor Change Customer Wizard'

	sale_order_id = fields.Many2one(
		'sale.order',
		readonly=True
	)

	all = fields.Boolean(string='All')

	partner_id = fields.Many2one(
		'res.partner',
		required=True,
		check_company=True,
		domain="[('id', 'in', partners_domain)]"
	)

	partners_domain = fields.Many2many(
		'res.partner',
		compute='_compute_partners_domain',
		store=False
	)

	delivery_address = fields.Char(
		string='Delivery Address',
	)

	jobsite_address = fields.Char(
		string='Jobsite Address',
	)

	is_partner_have_child = fields.Boolean(
		compute='_compute_is_partner_have_child'
	)

	company_id = fields.Many2one(
		'res.company',
		default=lambda self: self.env.company,
		readonly=True
	)

	@api.model
	def default_get(self, fields_list):
		res = super().default_get(fields_list)

		sale = self.env['sale.order'].browse(
			self.env.context.get('default_sale_order_id')
		)
		if sale:
			res['sale_order_id'] = sale.id
			res['partner_id'] = sale.partner_id.id
			res['delivery_address'] = sale.delivery_address
			res['jobsite_address'] = sale.jobsite_address
		
		return res

	@api.depends('partner_id','partner_id.child_ids')
	def _compute_is_partner_have_child(self):
		for order in self:
			order.is_partner_have_child = bool(
				order.partner_id and order.partner_id.child_ids
			)

	def action_search_more_partner(self):
		self.ensure_one()

		param = self.env['ir.config_parameter'].sudo()
		raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
		restrict_to_own = raw_value.lower() in ['true', '1']

		childs = self.env['res.partner']
		user = self.env.user
		user_roles = user.xf_user_type_ids.mapped('type')

		if not self.is_partner_have_child:
			parent = self.partner_id.parent_id
			if not parent:
				childs = self.env['res.partner']
			else:
				if restrict_to_own and 'salesperson' in user_roles:
					if 'assistant' in user_roles and user.supervisor_ids:
						spv_id = user.supervisor_ids.mapped('id')

						spv_childs = self.env['res.partner'].sudo().search([
							('id', 'child_of', parent.id),
							('salesperson_ids', 'in', spv_id),
							('approval_state', 'in', ['approved', False])
						])

						childs = self.env['res.partner'].sudo().search([
							('id', 'child_of', parent.id),
							('salesperson_ids', 'in', user.id),
							('approval_state', 'in', ['approved', False])
						]) + spv_childs
					else:
						childs = self.env['res.partner'].sudo().search([
							('id', 'child_of', parent.id),
							('salesperson_ids', 'in', user.id),
							('approval_state', 'in', ['approved', False])
						])
				else:
					childs = self.env['res.partner'].sudo().search([
						('id', 'child_of', parent.id),
						('id', '!=', parent.id),
						('approval_state', 'in', ['approved', False])
					])
		else:
			if restrict_to_own and 'salesperson' in user_roles:
				if 'assistant' in user_roles and user.supervisor_ids:
					spv_id = user.supervisor_ids.mapped('id')

					spv_childs = self.env['res.partner'].sudo().search([
						('id', 'child_of', self.partner_id.id),
						('salesperson_ids', 'in', spv_id),
						('approval_state', 'in', ['approved', False])
					])

					childs = self.env['res.partner'].sudo().search([
						('id', 'child_of', self.partner_id.id),
						('salesperson_ids', 'in', user.id),
						('approval_state', 'in', ['approved', False])
					]) + spv_childs
				else:
					childs = self.env['res.partner'].sudo().search([
						('id', 'child_of', self.partner_id.id),
						('salesperson_ids', 'in', user.id),
						('approval_state', 'in', ['approved', False])
					])
			else:
				childs = self.env['res.partner'].sudo().search([
					('id', 'child_of', self.partner_id.id),
					('id', '!=', self.partner_id.id),
					('approval_state', 'in', ['approved', False])
				])

		# === CREATE LINES ===
		lines = []
		for child in childs:
			lines.append((0, 0, {
				'partner_id': child.id,
				'phone': child.phone,
				'email': child.email,
				'company_id': child.company_id.id,
				'parent_id': child.parent_id.id,
				'sale_id': self.sale_order_id.id if self.sale_order_id else False,
			}))

		wiz = self.env['xf.select.partner.wizard'].sudo().create({
			'change_customer_wizard_id': self.id,
			'xf_select_partnerline_wiz_ids': lines,
		})

		return {
			'name': 'Search: Customer',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.select.partner.wizard',
			'view_mode': 'form',
			'res_id': wiz.id,
			'target': 'new',
			'context': {
				'from_change_customer': True,
				'change_customer_wizard_id': self.id,
			}
		}


	def _compute_partners_domain(self):
		for wiz in self:
			sale = wiz.sale_order_id
			wiz.partners_domain = sale.partners_domain if sale else False
			
	@api.onchange('partner_id')
	def _onchange_partner_id(self):
		if not self.sale_order_id:
			return

		if self.partner_id == self.sale_order_id.partner_id:
			return

		# if not self.partner_id:
		# 	self.delivery_address = False
		# 	self.jobsite_address = False
		# 	return

		partner = self.partner_id

		if partner.parent_id:
			partner = partner.parent_id

		# self.delivery_address = partner.contact_address_complete or ''
		# self.jobsite_address = partner.contact_address_complete or ''

	def _get_blocked_invoices(self, invoices):
		return invoices.filtered(
			lambda inv:
			inv.state == 'posted' and
			inv.payment_state in ('paid', 'in_payment')
		)

	def _get_target_records(self):
		self.ensure_one()

		SaleOrder = self.env['sale.order']
		AccountMove = self.env['account.move']
		Picking = self.env['stock.picking']
		Survey = self.env['xf.site.survey']
		Task = self.env['project.task']
		# selalu include main sale order
		orders = self.sale_order_id
		invoices = AccountMove.browse()
		pickings = Picking.browse()
		surveys = Survey.browse()
		tasks = Task.browse()

		if not self.all:
			return orders, invoices, pickings, surveys, tasks

		main_sale_id = self.sale_order_id.id

		# === SALE ORDER TURUNAN (KECUALI TOPUP) ===
		related_orders = SaleOrder.search([
			('sale_id', '=', main_sale_id),
			'|','|','|','|',
			('is_touch_up_order', '=', True),
			('is_repair_order', '=', True),
			('is_other_order', '=', True),
			('is_warranty_order', '=', True),
			('is_topup_order', '=', False),
		])

		# === TOP UP ORDER (PAKAI topup_sale_id) ===
		topup_orders = SaleOrder.search([
			('topup_sale_id', '=', main_sale_id),
			('is_topup_order', '=', True),
		])

		warranty_orders = SaleOrder.search([
			('sale_warranty_id', '=', main_sale_id),
		])

		orders |= related_orders | topup_orders | warranty_orders

		# === INVOICE TERKAIT SALE ORDER UTAMA ===
		invoices = AccountMove.search([
			('sale_id', '=', main_sale_id),
			('move_type', 'in', ('out_invoice', 'out_refund')),
			('state', '!=', 'cancel'),
		])

		# === DELIVERY ORDER ===
		pickings = Picking.search([
			('sale_id', '=', main_sale_id)
		])

		# === SITE SURVEY ===
		surveys = Survey.search([
			('sale_id', '=', main_sale_id),
		])

		# === PROJECT TASK ===
		tasks = Task.search([
			('origin_sale_order_id', '=', main_sale_id),
		])

		return orders, invoices, pickings, surveys, tasks

	def action_apply_change_customer(self):
		self.ensure_one()

		if self.partner_id and self.partner_id.is_company and not self.partner_id.parent_id:
			raise ValidationError(
				_(
					"You cannot select a company directly. "
					"Please select an individual contact (child) under the company '%s'."
				) % self.partner_id.name
			)

		orders, invoices, pickings, surveys, tasks = self._get_target_records()

		# === CEK INVOICE TERKUNCI ===
		blocked_invoices = self._get_blocked_invoices(invoices)
		if blocked_invoices:
			raise ValidationError(_(
				"Some related invoices are already paid or reconciled and cannot be modified.\n\n"
				"Invoice(s):\n%s\n\n"
				"Please reset the invoice to Draft or unreconcile the payment before changing the customer."
			) % '\n'.join(blocked_invoices.mapped('name')))

		# === UPDATE SALE ORDERS ===
		orders.with_context(skip_tax_validation=True).write({
			'partner_id': self.partner_id.id,
			'delivery_address': self.delivery_address,
			'jobsite_address': self.jobsite_address,
		})

		# === UPDATE INVOICES (YANG MASIH BOLEH) ===
		if invoices:
			invoices.write({
				'partner_id': self.partner_id.id,
				'delivery_address': self.delivery_address,
				'jobsite_address': self.jobsite_address,
			})

		# === DELIVERY ORDER ===
		if pickings:
			pickings.write({
				'partner_id': self.partner_id.id,
				'delivery_address': self.delivery_address,
				'jobsite_address': self.jobsite_address,
			})

		# === SITE SURVEY ===
		if surveys:
			surveys.write({
				'customer_id': self.partner_id.id,
				'jobsite_address': self.jobsite_address,
			})

		# === PROJECT TASK ===
		if tasks:
			tasks.write({
				'partner_id': self.partner_id.id,
				'jobsite_address': self.jobsite_address,
				'delivery_address': self.delivery_address,
			})

		if self.all and tasks:
			self.sale_order_id.action_link_work_order()


		return {'type': 'ir.actions.act_window_close'}

