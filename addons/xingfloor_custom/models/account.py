from odoo import models, fields, api, _
from datetime import datetime
from math import ceil
from odoo.exceptions import UserError, ValidationError
from odoo.tools import frozendict, is_html_empty, float_compare, float_round, formatLang
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from odoo.tools.misc import format_date, get_lang
from odoo import Command
import xmlrpc.client
import math
import json
import ssl
import re
from markupsafe import Markup
from lxml import etree
TRACKED_FIELDS = {
	'installation_group_id',
	'product_id',
	'supply_install_id',
	'area',
	'name',
	'account_id',
	'analytic_distribution',
	'sqft',
	'quantity',
	'product_uom_id',
	'price_unit',
	'discount',
	'tax_ids',
	'optional_from_popover',
	'balance',
	'sale_line_ids',
}

TYPE_REVERSE_MAP = {
	'entry': 'entry',
	'out_invoice': 'out_refund',
	'out_refund': 'entry',
	'in_invoice': 'in_refund',
	'in_refund': 'entry',
	'out_receipt': 'out_refund',
	'in_receipt': 'in_refund',
}

class AccountMove(models.Model):
	_inherit = 'account.move'

	jobsite_address = fields.Text('Jobsite Address', tracking=True)
	sale_id = fields.Many2one('sale.order', 'Sale Order', tracking=True)
	is_manual_currency_rate = fields.Boolean('Apply Manual Exchange', tracking=True, compute="_compute_manual_currency_rate", store=True)
	manual_currency_rate = fields.Float('Rate', digits=(12,12), tracking=500, compute="_compute_manual_currency_rate", store=True)
	main_currency_id = fields.Many2one('res.currency', 'Main Currency', related="company_id.currency_id")
	amount_in_main_currency = fields.Float('Amount in Main Currency', tracking=True, compute="_compute_manual_currency_rate", store=True)
	is_rebate = fields.Boolean('Is Rebate', tracking=True)
	rebate_percentage = fields.Float('Rebate Percentage', tracking=True)
	rebate_amount = fields.Monetary('Rebate Amount', tracking=True, compute="_compute_rebate_amount" , store=True)
	rebate_line_ids = fields.One2many('account.move.line','rebate_move_id', string="Rebate Journal Items")
	deducted_margin = fields.Monetary('Deducted Margin', compute="_compute_deducted_margin_from_invoice", store=True)
	not_paid_and_file_attached = fields.Boolean('Not Paid and File Attached', compute='_compute_not_paid_and_file_attached', store=True)
	attention = fields.Text('Attention', tracking=True)
	phone_attention = fields.Char('Phone Attention', related="partner_id.phone", tracking=True)
	is_partner_have_child = fields.Boolean('Is Partner Have Child', compute="_compute_is_partner_have_child", store=True)
	referral_fee = fields.Float('Referral Fee')
	trip_account_move_id = fields.Many2one('account.move', 'Trip Journal Entry')
	delivery_address = fields.Char(string="Delivery Address", required=True, tracking=True)
	expired_date = fields.Integer(string="Days Expired", compute="_compute_expired_info", store=True)
	expiration_date_display = fields.Char(string="", compute="_compute_expired_info", store=True)
	partner_shipping_id = fields.Many2one(
		comodel_name='res.partner',
		string='Default Delivery Address',
		compute='_compute_partner_shipping_id', store=True, readonly=False, precompute=True,
		check_company=True,
		help="The delivery address will be used in the computation of the fiscal position.",
	)
	terms_type = fields.Selection(related='company_id.terms_type')
	main_term_condition = fields.Html(
		string="Main Term and Condition", 
		compute="_compute_main_term_condition", 
		store=True, readonly=False, precompute=True)
	is_lumpsum = fields.Boolean("Lump Sum Order")
	supply_type_ids = fields.Many2many('xf.supply.type', 'sale_line_team_rel', 'sale_line_id','team_id', related="team_id.supply_type_ids")
	self_collect_qty = fields.Float('Self Collect Qty', inverse="_set_location")
	partner_id = fields.Many2one(
	'res.partner',
	string="Partner",
	tracking=True
	)
	partners = fields.Many2many('res.partner', compute='_compute_partners', store=False)
	partner_domain = fields.Char(
		compute='_compute_partner_domain',
		readonly=True,
		store=False,
	)
	delivery_orders = fields.Many2many(
		'stock.picking',
		string='Deliveries',
		compute='_compute_delivery_orders',
		store=False 
	)
	is_floor_uneven = fields.Boolean(tracking=True, store=True)
	revision_count = fields.Integer('Revision Count')
	tax_totals_without_rebate = fields.Binary(
		compute="_compute_tax_totals_without_rebate",
		exportable=False
	)
	issync_from_xingfloor = fields.Boolean('Synced from XTF', tracking=True)
	xingfloor_reference = fields.Integer(string='XTF Reference', tracking=True)
	livinghut_reference = fields.Integer(string='Living Hut Reference', tracking=True)
	livinghut_synced = fields.Boolean('Living Hut Synced', tracking=True)
	is_lh_order = fields.Boolean('LH order', tracking=True)
	laying_direction = fields.Char(string='Laying Direction', tracking=True)
	padlock_no = fields.Char(string="Lock No.")
	date_order = fields.Datetime(string="Order Date")
	other_user_ids = fields.Many2many('res.users', 'account_salesperson_user_rel','salesperson_acc_id','user_id', string="Main Salespersons", tracking=True)
	invoice_user_id = fields.Many2one(
			string='Other Salesperson',
			comodel_name='res.users',
			copy=False,
			tracking=True,
			compute='_compute_invoice_default_sale_person',
			store=True,
			readonly=False,
		)
	payment_date = fields.Date(
		string="Payment Date",
		store=True,
		compute="_compute_payment_date"
	)
	percentage_downpayment = fields.Float(
		string="DP %",
		help="The percentage of amount to be invoiced in advance.")
	fixed_amount = fields.Monetary(
		string="DP (Fixed)",
		help="The fixed amount to be invoiced in advance.")
	advance_payment_method = fields.Selection(
		selection=[
			('delivered', "Regular invoice"),
			('percentage', "Down payment (percentage)"),
			('fixed', "Down payment (fixed amount)"),
		],
		string="Invoice Type",
		default=False,
		help="A standard invoice is issued with all the order lines ready for invoicing,"
			"according to their invoicing policy (based on ordered or delivered quantity).")
	total_balance = fields.Monetary(string='Total Balance', store=True)
	total_balance_gst = fields.Monetary(string='Total Balance GST', store=True)
	net_gst = fields.Monetary(string='Net GST', store=True, default=0.0)
	net_sales = fields.Monetary(string='Net Sales', store=True, default=0.0)
	total_cn = fields.Monetary(string='Total CN', store=True, default=0.0)
	total_dn = fields.Monetary(string='Total DN', store=True, default=0.0)
	rounding_adjustment_amount = fields.Monetary(string="Adjustment", store=True, default=0.0,)

	amount_in_words = fields.Char(
		compute='_compute_amount_in_words',
		string='Amount In Words'
	)
	gross_subtotal = fields.Monetary(
		compute='_compute_gross_and_discount',
		currency_field='currency_id',
		store=True,
	)
	total_discount = fields.Monetary(
		compute='_compute_gross_and_discount',
		currency_field='currency_id',
		store=True,
	)
	supplier_invoice = fields.Char('Supplier Invoice', tracking=True)
	reference_no = fields.Char('Reference Number', tracking=True)
	cn_rebate_type = fields.Selection([
		('rebate','Rebate'),
		('return','Return Stock'),
		('discount','Discount'),
	], string="Rebate Type", default=False)
	analytic_plan_id = fields.Many2one(
		'account.analytic.plan',
		string='Project',
		context={'short_name': True},
		domain=[
			('parent_id', '!=', False),
			('parent_path', '=like', '1/%'),
		],
	)
	department_id = fields.Many2one(
		'account.analytic.account',
		string='Department',
		domain="[('plan_id', '=', analytic_plan_id)]",
	)

	def action_view_xingfloor_order(self):
		self.ensure_one()
		sale_order = self.env['sale.order'].sudo().search([('id','=',int(self.xingfloor_reference))],limit=1)
		if not sale_order:
			raise UserError("No related sales order found.")

		xtf_partner = self.company_id.xf_xtf_partner_id.sudo()
		dest_company_id = self.env['res.company'].sudo().search([('partner_id','=',xtf_partner.id)],limit=1)
		action = self.env.ref('sale.sale_order_menu').id
		action_id = self.env['ir.actions.actions'].browse(action)
		menu_id = self.env.ref('sale.menu_sale_order').id
		base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
		# action_id['domain'] = [('id','in',invoice_ids)]
		if not base_url:
			raise ValidationError("Base URL not found!")
		if base_url.endswith('/'):
			base_url = base_url[:-1]

		if dest_company_id and menu_id and action_id and sale_order:
			url_form_link = f"{base_url}/web?#id={sale_order.id}&cids={dest_company_id.id}&menu_id={menu_id}&action=317&model=sale.order&view_type=form"
			# url_form_link = f"{base_url}/web?#action={action_id.id}&model=sale.order&view_type=form&cids={dest_company_id.id}&menu_id={menu_id}&id={sale_order.id}"
			return {
				'name': 'Sale Order',
				'res_model': 'ir.actions.act_url',
				'type': 'ir.actions.act_url',
				'url': url_form_link,
				'target': 'new',
			}


	def action_update_old_lh_invoices(self):
		invoices = self.env['account.move'].sudo().search([('move_type','=','out_invoice'),('company_id','=',self.env.company.id)])
		for inv in invoices:
			old_name = inv.name.split('-')
			if len(old_name) == 3:
				last_number = old_name[2]
				new_number = f"LHINV-{last_number}"
				inv.write({'name': new_number})


	@api.depends('rebate_percentage','amount_untaxed_signed','sale_id','invoice_line_ids')
	def _compute_rebate_amount(self):
		for inv in self:
			is_downpayment = inv.invoice_line_ids.filtered(lambda x: x.is_downpayment)
			if inv.rebate_percentage > 0 and inv.amount_untaxed_signed:
				if not inv.sale_id.rebate_percentage == 0 and inv.rebate_percentage > 0 and is_downpayment:
					inv.rebate_amount = inv.rebate_percentage * inv.amount_untaxed_signed
				elif not is_downpayment:
					inv.rebate_amount = inv.rebate_percentage * inv.amount_untaxed_signed
				else:
					inv.rebate_amount = 0
			elif is_downpayment and inv.rebate_percentage > 0 and inv.sale_id and inv.advance_payment_method == 'delivered':
				invoices = inv.sale_id.invoice_ids.filtered(lambda x: x.state != 'cancel')
				amount = 0
				for am in invoices:
					amount += am.amount_untaxed_signed
				inv.rebate_amount = inv.rebate_percentage * amount
			else:
				inv.rebate_amount = 0


	def _check_fiscalyear_lock_date(self):
		for move in self:
			lock_date = move.company_id._get_user_fiscal_lock_date()
			special_lock_date = move.company_id.special_lock_date
			if self.env.user.has_group("xingfloor_custom.xf_group_special_lock_date"):
				if move.date and special_lock_date and move.date <= special_lock_date:
					if self.user_has_groups("account.group_account_manager"):
						message = _(
							"You cannot add/modify entries prior to and inclusive of the lock date %s.",
							format_date(self.env, lock_date),
						)
					else:
						message = _(
							"You cannot add/modify entries prior to and inclusive of the lock date %s. Check the company settings or ask someone with the 'Adviser' role",
							format_date(self.env, lock_date),
						)
					raise UserError(message)
			else:
				if move.date <= lock_date:
					if self.user_has_groups("account.group_account_manager"):
						message = _(
							"You cannot add/modify entries prior to and inclusive of the lock date %s.",
							format_date(self.env, lock_date),
						)
					else:
						message = _(
							"You cannot add/modify entries prior to and inclusive of the lock date %s. Check the company settings or ask someone with the 'Adviser' role",
							format_date(self.env, lock_date),
						)
					raise UserError(message)
		return True
	
	@api.onchange('is_rebate')
	def onchange_rebate_percentage(self):
		for inv in self:
			if not inv.is_rebate:
				inv.rebate_percentage = 0
				

	def relink_invoice_to_sales_order(self):
		invoices = self.env['account.move'].sudo().search([('sale_id','!=',False),('move_type','=','out_invoice'),('sale_id.invoice_status','=','to invoice')])
		for rec in invoices:
			if rec.sale_id:
				for aml in rec.invoice_line_ids:
					sol = rec.sale_id.order_line.filtered(lambda x: x.product_id.id == aml.product_id.id and x.product_uom_qty == aml.quantity)[:1]
					if sol:
						aml.sale_line_ids = sol
			else:
				for aml in rec.invoice_line_ids:
					aml.sale_line_ids = False


	def copy(self, default=None):
		for order in self:
			default = dict(default or {})
			
			default.update({
				'livinghut_reference': False,
				'is_lh_order': False,
				'is_rebate': False,
				'rebate_percentage': 0
			})
		return super(AccountMove, self).copy(default=default)

	def action_update_sync_to_living_hut(self):
		lh_orders = self.filtered(lambda x: x.livinghut_reference)
		if not lh_orders:
			raise ValidationError("Sorry, the transaction don't have Living Hut ID. Please check with your administrator.")

		context = dict(self._context or {})
		for record in lh_orders:
			if record.invoice_line_ids:
				company = record.company_id
				base_url = company.xf_url_data
				db_name = company.xf_database_name
				username = company.xf_username_key
				password = company.xf_password_key
				analytic_account_id = record.invoice_line_ids[0].analytic_account_id
				dest_company_id = analytic_account_id.dest_company_id
				dest_company_id = dest_company_id.sudo()

				if not base_url or not db_name or not username or not password:
					return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Please configure your company Server URL!'}

				common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
				models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
				common.version()
				uid = common.authenticate(db_name, username, password, {})
				models.execute_kw(db_name, uid, password, 'res.users', 'write', [[uid], {'company_id': dest_company_id.id}])

				if base_url.endswith('/'):
					base_url = base_url[:-1]

				partner_data = {}
				try:
					nameMove = ''
					posted_before = False
					syncMove = models.execute_kw(db_name, uid, password,
						'account.move', 'search_read', [[['id', '=', int(record.livinghut_reference)]]], {'fields': ['id', 'name','state'], 'limit': 1})
					if syncMove:
						nameMove = syncMove[0]['name']
						if syncMove[0]['state'] == 'posted':
							posted_before = True
							_ = models.execute_kw(db_name, uid, password, 'account.move', 'button_draft', [[syncMove[0]['id']]])
							_ = models.execute_kw(db_name, uid, password, 'account.move', 'button_cancel', [[syncMove[0]['id']]])

						_ = models.execute_kw(db_name, uid, password, 'account.move', 'unlink', [syncMove[0]['id']], {})

					syncPartner = record.partner_id
					syncPartner = models.execute_kw(db_name, uid, password,
						'res.partner', 'search_read', [[['id', '=', syncPartner.id]]], {'fields': ['id', 'name'], 'limit': 1})
					if not syncPartner:
						partner_data = {
							'name': record.partner_id.name,
							'email': record.partner_id.email,
							'phone': record.partner_id.phone,
							'active': record.partner_id.active,
							'city': record.partner_id.city,
							'street': record.partner_id.street,
							'parent_id': record.partner_id.parent_id.id,
							'company_type': record.partner_id.company_type
						} if record.partner_id else {}
						syncPartner = models.execute_kw(db_name, uid, password, 'res.partner', 'create', [partner_data])
						syncPartner = models.execute_kw(db_name, uid, password,
							'res.partner', 'search_read', [[['id', '=', syncPartner]]], {'fields': ['name'], 'limit': 1})

					invoice_line = []
					line_ids = []
					dest_uom = self.env['uom.uom']
					for line in record.invoice_line_ids:
						product = line.product_id.product_tmpl_id
						product_info = {
							'name': product.name,
							'active': product.active,
							'sale_ok': product.sale_ok,
							'standard_price': product.standard_price,
							'default_code': product.default_code,
							'qty_available': product.qty_available,
							'list_price': product.list_price,
							'detailed_type': product.detailed_type,
						} if product else False

						product = product_info
						syncProduct = line.product_id
						syncProduct = models.execute_kw(db_name, uid, password,
							'product.product', 'search_read', [[['id', '=', syncProduct.id]]], {'fields': ['id', 'name'], 'limit': 1})

						if not syncProduct:
							if product['default_code']:
								syncProduct = models.execute_kw(db_name, uid, password,
									'product.product', 'search_read', [[['default_code', '=', product['default_code']]]], {'fields': ['id', 'name'], 'limit': 1})
							if not syncProduct:
								syncProduct = models.execute_kw(db_name, uid, password,
									'product.product', 'search_read', [[['name', '=', product['name']]]], {'fields': ['id', 'name'], 'limit': 1})
							if not syncProduct:
								product_template_id = models.execute_kw(db_name, uid, password, 'product.template', 'create', [product])
								syncProduct = models.execute_kw(db_name, uid, password,
									'product.product', 'search_read', [[['product_tmpl_id', '=', product_template_id]]], {'fields': ['id', 'name'], 'limit': 1})

						dest_uom = self.env['uom.uom'].search([
							('id', '=', line.product_uom.id),
						], limit=1)
						invoice_line.append({
							'product_id' : syncProduct[0]['id'] if product else False,
							'name': line.name,
							'quantity': line.quantity,
							'price_unit': line.price_unit,
							'company_id': dest_company_id.id,
							'credit': line.credit,
							'debit': line.debit,
							'installation_group_id': line.installation_group_id.id,
							'supply_install_id': line.supply_install_id.id,
							'area': line.area,
							'is_landed_costs_line': line.is_landed_costs_line,
							'tax_ids': False,
							'product_uom_id': dest_uom.id,
						})

					syncPartner = False
					if record.partner_id:
						syncPartner = models.execute_kw(db_name, uid, password,
							'res.partner', 'search_read', [[['name', '=', record.partner_id.name]]], {'fields': ['id', 'name'], 'limit': 1})
						if not syncPartner:
							syncPartner = models.execute_kw(db_name, uid, password, 'res.partner', 'create', [partner_data])
							syncPartner = models.execute_kw(db_name, uid, password,
								'res.partner', 'search_read', [[['id', '=', syncPartner]]], {'fields': ['id','name'], 'limit': 1})
					
					for item in invoice_line:
						item.update({
							'partner_id': syncPartner[0]['id'] if syncPartner != False else False,
							'product_uom_id': dest_uom.id,
						})

					if nameMove:
						syncRecord = models.execute_kw(db_name, uid, password, 'account.move', 'create', [{
							'name': nameMove,
							'invoice_date': record.invoice_date and record.invoice_date.strftime('%Y-%m-%d') or False,
							'invoice_date_due': record.invoice_date_due and record.invoice_date_due.strftime('%Y-%m-%d') or False,
							'company_id' : dest_company_id.id,
							'partner_id': syncPartner[0]['id'] if syncPartner != False and record.move_type == 'out_invoice' else dest_company_id.xf_xtf_partner_id.id,
							'move_type': record.move_type,
							'issync_from_xingfloor': True,
							'xingfloor_reference': record.id,
							'journal_id': dest_company_id.xf_receivable_journal_id.id if record.move_type == 'out_invoice' else dest_company_id.xf_payable_journal_id.id,
							'invoice_line_ids': [(0, 0, line) for line in invoice_line],
							'ref': record.ref,
							'purchase_vendor_bill_id': record.purchase_vendor_bill_id.id,
							'date': record.date,
							'payment_reference': record.payment_reference,
							'partner_bank_id': record.partner_bank_id.id,
							'invoice_payment_term_id': record.invoice_payment_term_id.id,
							'narration': record.narration,
						}])
						syncRecord = models.execute_kw(db_name, uid, password,
								'account.move', 'search_read', [[['id', '=', syncRecord]]], {'fields': ['id','journal_id','line_ids'], 'limit': 1})
						
						if record.move_type == 'out_invoice':
							models.execute_kw(
								db_name, uid, password,
								'account.move', 'write',
								[[syncRecord[0]['id']], {
									'jobsite_address': record.jobsite_address,
									'delivery_address': record.delivery_address,
									'is_floor_uneven': record.is_floor_uneven,
								}]
							)

						line_ids = syncRecord[0]['line_ids']
						default_payable_account = dest_company_id.xf_source_account_id
						xf_xtf_payable_acc_id = dest_company_id.xf_xtf_payable_acc_id
						if default_payable_account and xf_xtf_payable_acc_id:
							syncLines = models.execute_kw(db_name, uid, password,
									'account.move.line', 'search_read', [[['id', 'in', line_ids]]], {'fields': ['id','account_id']})
							

							if syncLines:
								default_payable_account = default_payable_account.sudo()
								xf_xtf_payable_acc_id = xf_xtf_payable_acc_id.sudo()
								for aml in syncLines:
									if aml['account_id'][0] == default_payable_account.id:
										models.execute_kw(
											db_name, uid, password,
											'account.move.line', 'write',
											[[aml['id']], {
												'account_id': xf_xtf_payable_acc_id.id,
											}]
										)

							syncInvoiceID = int(syncRecord[0]['id'])
							record.sudo().write({
								'livinghut_synced' : True,
								'livinghut_reference' : syncInvoiceID
							})

							if posted_before:
								models.execute_kw(db_name, uid, password, 'account.move', 'action_post', [syncRecord[0]['id']], {})

							today = datetime.now() + relativedelta(hours=7)
							today = today.strftime("%d-%m-%Y %H:%M:%S")
							body = f"This bill has been synchronized to {dest_company_id.name} : {base_url} (ID: {syncRecord[0]['id']}) on {today}"
							record.sudo().message_post(body=body)
							seq = self.env['ir.sequence'].next_by_code('xf.api.log.sequence') or 'New'
							self.env['xf.api.log'].create({
								'name': seq,
								'message': f"Successfully update to living hut with ID: {syncInvoiceID}",
								'state': 'success',
								'user_id': self.env.user.id,
								'res_id': record.id,
								'res_name': record.name
							})
							return {'status': 200, 'message': f"<br/><strong>{record.name}</strong>"}
						else:
							if not xf_xtf_payable_acc_id:
								seq = self.env['ir.sequence'].next_by_code('xf.api.log.sequence') or 'New'
								self.env['xf.api.log'].create({
									'name': seq,
									'message': f"Default XTF account in Living Hut is not found.",
									'state': 'failed',
									'user_id': self.env.user.id,
									'res_id': record.id,
									'res_name': record.name
								})
							if not default_payable_account:
								seq = self.env['ir.sequence'].next_by_code('xf.api.log.sequence') or 'New'
								self.env['xf.api.log'].create({
									'name': seq,
									'message': f"Default payable account is not found.",
									'state': 'failed',
									'user_id': self.env.user.id,
									'res_id': record.id,
									'res_name': record.name
								})
							return {'status': 500, 'message': f"<br/><strong>{record.name}</strong> : {msg}"}

				except Exception as msg:
					seq = self.env['ir.sequence'].next_by_code('xf.api.log.sequence') or 'New'
					self.env['xf.api.log'].create({
						'name': seq,
						'message': msg,
						'state': 'failed',
						'user_id': self.env.user.id,
						'res_id': record.id,
						'res_name': record.name
					})
					return {'status': 500, 'message': f"<br/><strong>{record.name}</strong> : {msg}"}


	def action_sync_to_living_hut(self):
		if self.move_type != 'in_invoice':
			raise ValidationError("Sorry, this sync is allowed for Bills Transaction only.")

		lh_orders = self.filtered(lambda x: x.is_lh_order)
		if not lh_orders:
			raise ValidationError("Sorry, the transaction is not LH Order.")

		synced_bills = self.filtered(lambda x: x.livinghut_reference)
		if synced_bills:
			raise ValidationError("Sorry, the transaction has been sync to living hut. Please use update button.")
		print(lh_orders, 'lh_orders============')
		context = dict(self._context or {})
		for record in lh_orders:
			if record.invoice_line_ids and record.move_type == 'in_invoice':
				company = record.company_id
				base_url = company.xf_url_data
				db_name = company.xf_database_name
				username = company.xf_username_key
				password = company.xf_password_key
				analytic_account_id = record.invoice_line_ids[0].analytic_account_id
				dest_company_id = analytic_account_id.dest_company_id

				if not base_url or not db_name or not username or not password:
					return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Please configure your company Server URL!'}

				common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
				models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
				common.version()
				uid = common.authenticate(db_name, username, password, {})
				models.execute_kw(db_name, uid, password, 'res.users', 'write', [[uid], {'company_id': dest_company_id.id}])

				if base_url.endswith('/'):
					base_url = base_url[:-1]

				partner_data = {}
				try:
					syncPartner = record.partner_id
					syncPartner = models.execute_kw(db_name, uid, password,
						'res.partner', 'search_read', [[['id', '=', syncPartner.id]]], {'fields': ['id', 'name'], 'limit': 1})
					if not syncPartner:
						partner_data = {
							'name': record.partner_id.name,
							'email': record.partner_id.email,
							'phone': record.partner_id.phone,
							'active': record.partner_id.active,
							'city': record.partner_id.city,
							'street': record.partner_id.street,
							'parent_id': record.partner_id.parent_id.id,
							'company_type': record.partner_id.company_type
						} if record.partner_id else {}
						syncPartner = models.execute_kw(db_name, uid, password, 'res.partner', 'create', [partner_data])
						syncPartner = models.execute_kw(db_name, uid, password,
							'res.partner', 'search_read', [[['id', '=', syncPartner]]], {'fields': ['name'], 'limit': 1})

					invoice_line = []
					line_ids = []
					for line in record.invoice_line_ids:
						product = line.product_id.product_tmpl_id
						product_info = {
							'name': product.name,
							'active': product.active,
							'sale_ok': product.sale_ok,
							'standard_price': product.standard_price,
							'default_code': product.default_code,
							'qty_available': product.qty_available,
							'list_price': product.list_price,
							'detailed_type': product.detailed_type,
						} if product else False

						product = product_info
						syncProduct = False
						if line.display_type == 'product':
							syncProduct = line.product_id
							syncProduct = models.execute_kw(db_name, uid, password,
								'product.product', 'search_read', [[['id', '=', syncProduct.id]]], {'fields': ['id', 'name'], 'limit': 1})

							if not syncProduct:
								if product['default_code']:
									syncProduct = models.execute_kw(db_name, uid, password,
										'product.product', 'search_read', [[['default_code', '=', product['default_code']]]], {'fields': ['id', 'name'], 'limit': 1})
								if not syncProduct:
									syncProduct = models.execute_kw(db_name, uid, password,
										'product.product', 'search_read', [[['name', '=', product['name']]]], {'fields': ['id', 'name'], 'limit': 1})
								if not syncProduct:
									product_template_id = models.execute_kw(db_name, uid, password, 'product.template', 'create', [product])
									syncProduct = models.execute_kw(db_name, uid, password,
										'product.product', 'search_read', [[['product_tmpl_id', '=', product_template_id]]], {'fields': ['id', 'name'], 'limit': 1})

						dest_uom = self.env['uom.uom'].search([
							('id', '=', line.product_uom.id),
						], limit=1)
						invoice_line.append({
							'product_id' : syncProduct[0]['id'] if syncProduct else False,
							'name': line.name,
							'quantity': line.quantity,
							'price_unit': line.price_unit,
							'company_id': dest_company_id.id if dest_company_id else False,
							'credit': line.credit,
							'debit': line.debit,
							'installation_group_id': line.installation_group_id.id if line.installation_group_id else False,
							'supply_install_id': line.supply_install_id.id if line.supply_install_id else False,
							'area': line.area,
							'is_landed_costs_line': line.is_landed_costs_line,
							'tax_ids': False, 
							'display_type': line.display_type,
							'product_uom_id': dest_uom.id,
						})

					syncPartner = False
					if record.partner_id:
						syncPartner = models.execute_kw(db_name, uid, password,
							'res.partner', 'search_read', [[['id', '=', record.partner_id.id]]], {'fields': ['id', 'name'], 'limit': 1})
						if not syncPartner:
							syncPartner = models.execute_kw(db_name, uid, password, 'res.partner', 'create', [partner_data])
							syncPartner = models.execute_kw(db_name, uid, password,
								'res.partner', 'search_read', [[['id', '=', syncPartner]]], {'fields': ['id','name'], 'limit': 1})
					
					for item in invoice_line:
						item.update({
							'partner_id': syncPartner[0]['id'] if syncPartner != False else False,
							'product_uom_id': dest_uom.id,
						})

					syncRecord = models.execute_kw(db_name, uid, password, 'account.move', 'create', [{
						'invoice_date': record.invoice_date and record.invoice_date.strftime('%Y-%m-%d') or False,
						'invoice_date_due': record.invoice_date_due and record.invoice_date_due.strftime('%Y-%m-%d') or False,
						'company_id' : dest_company_id.id,
						'partner_id': syncPartner[0]['id'] if syncPartner != False and record.move_type == 'out_invoice' else dest_company_id.xf_xtf_partner_id.id,
						'move_type': record.move_type,
						'issync_from_xingfloor': True,
						'xingfloor_reference': record.id,
						'journal_id': dest_company_id.xf_receivable_journal_id.id if record.move_type == 'out_invoice' else dest_company_id.xf_payable_journal_id.id,
						'invoice_line_ids': [(0, 0, line) for line in invoice_line],
						'ref': record.ref,
						'purchase_vendor_bill_id': record.purchase_vendor_bill_id.id,
						'date': record.date,
						'payment_reference': record.payment_reference,
						'partner_bank_id': record.partner_bank_id.id,
						'invoice_payment_term_id': record.invoice_payment_term_id.id,
						'attention': record.attention,
						'phone_attention': record.phone_attention,
						'invoice_user_id': record.invoice_user_id.id,
						'is_rebate': record.is_rebate,
						'rebate_percentage': record.rebate_percentage,
						'rebate_amount': record.rebate_amount,
						'narration': record.narration,

					}])

					syncRecord = models.execute_kw(db_name, uid, password,
							'account.move', 'search_read', [[['id', '=', syncRecord]]], {'fields': ['id','journal_id','line_ids','advance_payment_method','invoice_line_ids'], 'limit': 1})

					if record.move_type == 'out_invoice':
						models.execute_kw(
							db_name, uid, password,
							'account.move', 'write',
							[[syncRecord[0]['id']], {
								'jobsite_address': record.jobsite_address,
								'delivery_address': record.delivery_address,
								'is_floor_uneven': record.is_floor_uneven,
							}],
							{
								'context': {
									'is_sync_livinghut': True
								}
							}
						)
					
					line_ids = syncRecord[0]['line_ids']
					invoice_line_ids = syncRecord[0]['invoice_line_ids']
					default_payable_account = dest_company_id.xf_source_account_id
					xf_xtf_payable_acc_id = dest_company_id.xf_xtf_payable_acc_id
					if default_payable_account and xf_xtf_payable_acc_id and record.move_type == 'in_invoice':
						syncLines = models.execute_kw(db_name, uid, password,
								'account.move.line', 'search_read', [[['id', 'in', line_ids]]], {'fields': ['id','account_id']})

						if syncLines:
							default_payable_account = default_payable_account.sudo()
							xf_xtf_payable_acc_id = xf_xtf_payable_acc_id.sudo()
							for aml in syncLines:
								if aml['account_id'] and aml['account_id'][0] == default_payable_account.id:
									models.execute_kw(
										db_name, uid, password,
										'account.move.line', 'write',
										[[aml['id']], {
											'account_id': xf_xtf_payable_acc_id.id
										}]
									)

					default_payable_account = dest_company_id.xf_inv_source_account_id
					xf_xtf_receivable_acc_id = dest_company_id.xf_xtf_receivable_acc_id
					if default_payable_account and xf_xtf_receivable_acc_id and record.move_type == 'out_invoice':
						syncLines = models.execute_kw(db_name, uid, password,
								'account.move.line', 'search_read', [[['id', 'in', line_ids]]], {'fields': ['id','account_id']})
						
						if syncLines:
							default_payable_account = default_payable_account.sudo()
							xf_xtf_receivable_acc_id = xf_xtf_receivable_acc_id.sudo()
							for aml in syncLines:
								if aml['account_id'][0] == default_payable_account.id:
									models.execute_kw(
										db_name, uid, password,
										'account.move.line', 'write',
										[[aml['id']], {
											'account_id': xf_xtf_receivable_acc_id.id
										}]
									)

					syncInvoiceID = int(syncRecord[0]['id'])
					if syncInvoiceID:
						message_post = f"The invoice is sync from {record.name} by {self.env.user.name}"
						models.execute_kw(
							db_name, uid, password,
							'account.move', 'message_post',
							[[syncInvoiceID]],
							{
								'body': message_post,
								'message_type': 'comment',
								'subtype_xmlid': 'mail.mt_note'
							}
						)
						
					record.sudo().write({
						'livinghut_synced' : True,
						'livinghut_reference' : syncInvoiceID
					})
					today = datetime.now() + relativedelta(hours=7)
					today = today.strftime("%d-%m-%Y %H:%M:%S")
					body = f"This bill has been synchronized to {dest_company_id.name} : {base_url} (ID: {syncRecord[0]['id']}) on {today}"
					record.sudo().message_post(body=body)
					seq = self.env['ir.sequence'].next_by_code('xf.api.log.sequence') or 'New'
					self.env['xf.api.log'].create({
						'name': seq,
						'message': f"Successfully synced to living hut with ID: {syncInvoiceID}",
						'state': 'success',
						'user_id': self.env.user.id,
						'res_id': record.id,
						'res_name': record.name,
					})
				except Exception as msg:
					seq = self.env['ir.sequence'].next_by_code('xf.api.log.sequence') or 'New'
					self.env['xf.api.log'].create({
						'name': seq,
						'message': msg,
						'state': 'failed',
						'user_id': self.env.user.id,
						'res_id': record.id,
						'res_name': record.name,
					})
					return {'status': 500, 'message': f"<br/><strong>{record.name}</strong> : {msg}"}


	def xtf_button_draft(self):
		self.ensure_one()
		self.with_context(set_draft_only=True).button_draft()


	def button_draft(self):
		for move in self:
			if not self.env.context.get('set_draft_only'):
				if move.move_type == 'out_invoice':
					move.revision_count = move.revision_count + 1

				sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.out'),('company_id','=',self.env.company.id)], limit=1)
				split_name = move.name.split('-')
				if len(split_name) > 2 and move.move_type == 'out_invoice' and sequence:
					move_name = split_name[0:2]
					prefix = split_name[0]
					prefix_seq = sequence.prefix
					if prefix_seq.endswith('-'):
						prefix_seq = sequence.prefix[:-1]
					if prefix == prefix_seq:
						move_name = "-".join(move_name)
						move_name = move_name + f"-R{move.revision_count}"
						move.sudo().write({'name': move_name})
				elif len(split_name) == 2 and move.move_type == 'out_invoice' and sequence:
					prefix = split_name[0]
					prefix_seq = sequence.prefix
					if prefix_seq.endswith('-'):
						prefix_seq = sequence.prefix[:-1]
					if prefix == prefix_seq:
						move_name = move.name + f"-R{move.revision_count}"
						move.sudo().write({'name': move_name})
		return super(AccountMove, self).button_draft()


	@api.depends('name', 'journal_id')
	def _compute_made_sequence_hole(self):
		#CLOSE DEFAULT FUNCTION, NO NEED THE FEATURE
		for move in self:
			move.made_sequence_hole = False

	def _set_location(self):
		"""This method allows manual modification of location_id"""
		pass  # Odoo will now allow manual changes

	def _get_move_sequence(self, invoice):
		sequence = False

		last_account_move = self.env['account.move']
		year = invoice.invoice_date.strftime('%y')
		month = invoice.invoice_date.strftime('%m')
		if invoice.move_type == 'out_invoice':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.out'),('company_id','=',self.env.company.id)], limit=1)
		elif invoice.move_type == 'in_invoice':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.in'),('company_id','=',self.env.company.id)], limit=1)
		elif invoice.move_type == 'out_refund':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.refund_out'),('company_id','=',self.env.company.id)], limit=1)
		elif invoice.move_type == 'in_refund':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.refund_in'),('company_id','=',self.env.company.id)], limit=1)

		return sequence

	def action_open_currency_form(self):
		self.ensure_one()
		return {
			'type': 'ir.actions.act_window',
			'res_model': 'res.currency',
			'view_mode': 'form',
			'res_id': self.currency_id.id,
			'target': 'new',
		}

	def _get_last_transaction_xingfloors(self, invoice):
		sequence = self._get_move_sequence(invoice)
		last_account_move = self.env['account.move']
		year = invoice.invoice_date.strftime('%y')
		month = invoice.invoice_date.strftime('%m')

		if sequence:
			prefix = sequence.prefix or ''
			padding = sequence.padding or 0
			number = sequence.number_next_actual
			last_account_move = self.env['account.move'].sudo().search([('name', 'like', f"{prefix}{year}{month}%")], order='name desc', limit=1)
		print(last_account_move.name, 'last_account_move=========')
		return last_account_move


	def regenerate_invoice_number(self):
		for inv in self:
			if inv.invoice_date and '-' in inv.name:

				name_split = inv.name.split('-')
				if len(name_split) == 2:
					number_part = name_split[1]              
				elif len(name_split) == 3 and name_split[0] == "LH":
					number_part = name_split[2]              
				else:
					return  

				name_month = number_part[2:4]
				date = inv.invoice_date.strftime('%m')

				if date != name_month:
					new_move_number = ''
					last_invoice = inv._get_last_transaction_xingfloors(inv)
					sequence = inv._get_move_sequence(inv)
					new_number = 1
					prefix = sequence.prefix
					year = inv.invoice_date.strftime('%y')
					month = inv.invoice_date.strftime('%m')
					if sequence and sequence.implementation == 'no_gap':
						domain = [
							('name', 'like', f"{prefix}{year}{month}%")
						]

						moves = self.env['account.move'].search(domain)
						used_numbers = set()
						pattern = re.compile(
							rf"^{re.escape(prefix)}{year}{month}(\d+)(?:-R\d+)?$"
						)
						for move in moves:
							match = pattern.match(move.name)
							if match:
								used_numbers.add(int(match.group(1)))

						new_number = 1
						while new_number in used_numbers:
							new_number += 1

						new_move_number = f"{prefix}{year}{month}{str(new_number).zfill(sequence.padding)}"
					else:
						if last_invoice and sequence:
							padding = sequence.padding
							last_suffix = last_invoice.name.split('-')[-1]  
							last_number = last_suffix[4:]
							new_number = int(last_number) + 1 if last_number.isdigit() else 1


						while True:
							new_move_number = f"{prefix}{year}{month}{str(new_number).zfill(sequence.padding)}"
							if not self.env['account.move'].search([
								('name', '=', new_move_number),
							], limit=1):
								inv.name = new_move_number
								break
							new_number += 1

					inv.name = new_move_number

	@api.depends('invoice_date_due', 'invoice_payment_term_id', 'invoice_date')
	def _compute_expired_info(self):
		for record in self:
			today = date.today()
			due_date = record.invoice_date_due

			# Cek COD
			if record.invoice_payment_term_id and record.invoice_payment_term_id.name.strip().upper() == 'COD':
				due_date = record.invoice_date
			elif not due_date and record.invoice_payment_term_id and record.invoice_date:
				# Jika bukan COD dan invoice_date_due belum ada, hitung dari payment terms
				due_date = record.invoice_payment_term_id._compute_due_from_terms(record.invoice_date)

			# Simpan due date jika perlu
			# record.invoice_date_due = due_date

			if due_date:
				delta = (today - due_date).days
				record.expired_date = max(delta, 0)

				# Hitung 50 hari setelah due_date
				expire_date = due_date + timedelta(days=50)

				# Kalau due_date akhir bulan (30/31), majukan ke 1 bulan berikutnya
				if due_date.day >= 30:
					expire_date = (due_date.replace(day=1) + timedelta(days=32)).replace(day=1)

				record.expiration_date_display = f"expire on: {expire_date.strftime('%d/%m/%Y')}"
			else:
				record.expired_date = 0
				record.expiration_date_display = ""

			
	@api.model
	def _get_invoice_default_sale_team(self):
		team_id = False
		team = self.env['crm.team'].sudo().search([('is_default','=',True)],limit=1)
		if team:
			team_id = team.id
		return team_id

	team_id = fields.Many2one(
		'crm.team', string='Sales Team', default=_get_invoice_default_sale_team,
		compute='_compute_team_id', store=True, readonly=False,
		ondelete="set null", tracking=True,
		domain=lambda self: self._get_domain_sales_team(),
		copy=True)
	
	@api.depends('partner_id', 'company_id')
	def _compute_main_term_condition(self):
		default_user = self.env['res.users'].sudo().search(
			[('default_invoice_tnc', '!=', False), ('active', '=', True)],
			limit=1
		)
		for order in self:
			tnc = False
			if default_user:
				if order.company_id and order.company_id.id == 4:
					tnc = default_user.default_invoice_tnc_lh
				else:
					tnc = default_user.default_invoice_tnc

			if tnc and tnc.main_term_condition:
				order.main_term_condition = tnc.main_term_condition
			else:
				order_with_company = order.with_company(order.company_id)
				if order_with_company.terms_type == 'html' and order_with_company.company_id.invoice_main_terms_html:
					order.main_term_condition = _('Main Terms & Conditions (HTML): %s', order_with_company.company_id.invoice_main_terms_html)
				elif not is_html_empty(order_with_company.company_id.invoice_main_terms_html):
					order.main_term_condition = order.with_context(lang=order.partner_id.lang).company_id.invoice_main_terms_html
				else:
					order.main_term_condition = False

	@api.depends('partner_id','partner_id.child_ids')
	def _compute_is_partner_have_child(self):
		for order in self:
			if order.partner_id:
				if order.partner_id.child_ids:
					order.is_partner_have_child = True
				else:
					order.is_partner_have_child = False
			else:
				order.is_partner_have_child = False

	def action_search_more_partner(self):
		# Ambil setting dari parameter
		param = self.env['ir.config_parameter'].sudo()
		raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
		restrict_to_own = raw_value.lower() in ['true', '1']

		user = self.env.user
		user_roles = user.xf_user_type_ids.mapped('type')

		if not self.is_partner_have_child:
			parent = self.partner_id.parent_id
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
						('salesperson_ids', 'in', self.env.user.id),
						('approval_state', 'in', ['approved', False])
					])
					childs += spv_childs

				else:
					childs = self.env['res.partner'].sudo().search([
						('id', 'child_of', parent.id),
						('salesperson_ids', 'in', self.env.user.id),
						('approval_state', 'in', ['approved', False])
					])
			else:
				childs = self.env['res.partner'].sudo().search([
					('id', 'child_of', parent.id),
					('id', '!=', parent.id),
					('approval_state', 'in', ['approved', False])
				])
			# raise ValidationError("Sorry, this customer does not have any other contact persons.")
		else:
			# childs = self.env['res.partner'].sudo().search([('id', 'child_of', self.partner_id.id)])
			# Kalau setting aktif → filter berdasarkan salesperson user login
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
						('salesperson_ids', 'in', self.env.user.id),
						('approval_state', 'in', ['approved', False])
					])
					childs += spv_childs

				else:
					childs = self.env['res.partner'].sudo().search([
						('id', 'child_of', self.partner_id.id),
						('salesperson_ids', 'in', self.env.user.id),
						('approval_state', 'in', ['approved', False])
					])
			else:
				childs = self.env['res.partner'].sudo().search([
					('id', 'child_of', self.partner_id.id),
					('id', '!=', self.partner_id.id),
					('approval_state', 'in', ['approved', False])
				])


		xf_select_partnerline_wiz_ids = []
		for child in childs:
			values = {
				'partner_id': child.id,
				'phone': child.phone,
				'email': child.email,
				'company_id': child.company_id.id,
				'salesperson_ids': child.salesperson_ids,
				'parent_id': child.parent_id.id,
				'account_move_id': self.id,  # ← ganti ini
			}
			xf_select_partnerline_wiz_ids.append((0, 0, values))

		wiz = self.env['xf.select.partner.wizard'].create({
			'xf_select_partnerline_wiz_ids': xf_select_partnerline_wiz_ids
		})
		return {
			"name": "Search: Customer",
			"type": "ir.actions.act_window",
			"res_model": "xf.select.partner.wizard",
			'view_mode': 'form',
			'res_id': wiz.id,
			'target': 'new',
		}




	@api.depends('team_id', 'partner_id')
	def _compute_partners(self):
		for move in self:
			if not move.team_id:
				move.partners = False
				continue

			param = self.env['ir.config_parameter'].sudo()
			raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
			restrict_to_own = raw_value.lower() in ['true', '1']

			user = self.env.user
			user_type = user.xf_user_type_ids.mapped('type')

			if restrict_to_own:
				if 'salesperson' in user_type and 'admin' not in user_type:
					partners = self.env['res.partner'].sudo().search([
						('salesperson_ids', 'in', [user.id])
					])
				else:
					partners = self.env['res.partner'].sudo().search([])
			else:
				partners = self.env['res.partner'].sudo().search([('parent_id', '=', False)])
				if 'salesperson' in user_type:
					contact_persons = self.env['res.partner'].sudo().search([
						('parent_id', '!=', False),
						('salesperson_ids', '=', []),
						('approval_state', 'in', ['approved', False]),
					])
					parents = self.env['res.partner'].sudo().search([
						('salesperson_ids', '=', False),
						('company_type', '=', 'person'),
						('approval_state', 'in', ['approved', False]),
					])
					all_parents = self.env['res.partner'].sudo().search([
						('company_type', '=', 'company'),
						('salesperson_ids', '=', False),
						('approval_state', 'in', ['approved', False]),
					])
					independent_individuals = self.env['res.partner'].sudo().search([
						('company_type', '=', 'person'),  # harus person/individual
						('parent_id', '=', False),        # TIDAK boleh punya parent company
						('approval_state', 'in', ['approved', False]),
					])
					partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.ids))
					partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])

			filtered_ids = set()
			for p in partners:
				if p.parent_id:
					filtered_ids.add(p.parent_id.id)
				else:
					filtered_ids.add(p.id)

			move.partners = self.env['res.partner'].sudo().browse(list(filtered_ids))


	@api.onchange("partner_id")
	def _onchange_partner_id(self):
		if self.partner_id:
			if self.partner_id.job_position_id.is_home_owner:
				self.jobsite_address = self.partner_id.street
			self.attention = self.partner_id.name
		else:
			self.jobsite_address = False


	@api.depends('team_id')
	def _compute_partner_domain(self):
		for record in self:
			record.partner_domain = json.dumps(self._get_partner_domain())
	
	@api.model
	def _get_partner_domain(self):
		param = self.env['ir.config_parameter'].sudo()
		raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
		restrict_to_own = raw_value.lower() in ['true', '1']

		user = self.env.user
		user_types = user.xf_user_type_ids.mapped('type')

		if restrict_to_own:
			# Restrict aktif → filter ketat berdasar salesperson
			if 'salesperson' in user_types and 'assistant' in user_types and 'admin' not in user_types and user.supervisor_ids:
				spv_ids = self.env.user.supervisor_ids.mapped('id')
				supervisor_contacts = self.env['res.partner'].search([('has_salesperson','=',True),('salesperson_ids','in',spv_ids)])
				supervisor_contacts = list(set(supervisor_contacts.mapped('parent_id.id')))
				supervisor_contacts = [spv for spv in supervisor_contacts if spv]

				# Cari child yang salesperson = user
				child_namecards = self.env['res.partner'].sudo().search([
					('salesperson_ids', 'in', user.id),
					('approval_state', 'in', ['approved', False]),
				])
				company_ids = list(set(child_namecards.mapped('parent_id.id')))
				company_ids = [cid for cid in company_ids if cid]

				# Ambil individual tanpa parent, salesperson sama user atau kosong
				individuals = self.env['res.partner'].sudo().search([
					('company_type', '=', 'person'),
					('parent_id', '=', False),
					'|',
					('salesperson_ids', 'in', user.id),
					('salesperson_ids', '=', False),
					('approval_state', 'in', ['approved', False]),
				])

				partner_ids = company_ids + individuals.ids + supervisor_contacts
				return [('id', 'in', partner_ids)]
			elif 'salesperson' in user_types and 'admin' not in user_types:
				# Cari child yang salesperson = user
				child_namecards = self.env['res.partner'].sudo().search([
					('salesperson_ids', 'in', user.id),
					('approval_state', 'in', ['approved', False]),
				])
				company_ids = list(set(child_namecards.mapped('parent_id.id')))
				company_ids = [cid for cid in company_ids if cid]

				# Ambil individual tanpa parent, salesperson sama user atau kosong
				individuals = self.env['res.partner'].sudo().search([
					('company_type', '=', 'person'),
					('parent_id', '=', False),
					'|',
					('salesperson_ids', 'in', user.id),
					('salesperson_ids', '=', False),
					('approval_state', 'in', ['approved', False]),
				])

				partner_ids = company_ids + individuals.ids
				return [('id', 'in', partner_ids)]
			else:
				# Admin user → ambil semua parent & individual tanpa filter salesperson
				partners = self.env['res.partner'].sudo().search([
					'|',
					('parent_id', '=', False),
					('company_type', '=', 'company'),
					('approval_state', 'in', ['approved', False]),
				])
				return [('id', 'in', partners.ids)]
		else:
			# Restrict tidak aktif → gunakan filter dari kode yang kamu beri (gabungan child person & company)
			user_type = user_types
			if 'salesperson' in user_types and 'assistant' in user_types and 'admin' not in user_types and user.supervisor_ids:
				spv_ids = self.env.user.supervisor_ids.mapped('id')
				supervisor_contacts = self.env['res.partner'].search([('has_salesperson','=',True),('salesperson_ids','in',spv_ids)])
				supervisor_contacts = list(set(supervisor_contacts.mapped('parent_id.id')))
				supervisor_contacts = [spv for spv in supervisor_contacts if spv]
				
				# Filter ketika user salesperson tapi restrict off, gabungan dari kode kamu
				contact_persons = self.env['res.partner'].sudo().search([
					('parent_id', '!=', False),
					('salesperson_ids', '=', [])
				])
				parents = self.env['res.partner'].sudo().search([
					('salesperson_ids', '=', False),
					('company_type', '=', 'person')
				])
				all_parents = self.env['res.partner'].sudo().search([
					('company_type', '=', 'company'),
					('salesperson_ids', '=', False)
				])
				independent_individuals = self.env['res.partner'].sudo().search([
					('company_type', '=', 'person'),  # harus person/individual
					('parent_id', '=', False),        # TIDAK boleh punya parent company
					('approval_state', 'in', ['approved', False]),
				])
				partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.ids + supervisor_contacts))
				partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
				return [('id', 'in', partners.ids)]
			elif user_type and 'salesperson' in user_type:
				# Filter ketika user salesperson tapi restrict off, gabungan dari kode kamu
				contact_persons = self.env['res.partner'].sudo().search([
					('parent_id', '!=', False),
					('salesperson_ids', '=', [])
				])
				parents = self.env['res.partner'].sudo().search([
					('salesperson_ids', '=', False),
					('company_type', '=', 'person')
				])
				all_parents = self.env['res.partner'].sudo().search([
					('company_type', '=', 'company'),
					('salesperson_ids', '=', False)
				])
				independent_individuals = self.env['res.partner'].sudo().search([
					('company_type', '=', 'person'),  # harus person/individual
					('parent_id', '=', False),        # TIDAK boleh punya parent company
					('approval_state', 'in', ['approved', False]),
				])
				partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.ids))
				partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
				return [('id', 'in', partners.ids)]
			else:
				# User lain (admin misal) dapat semua individual & company utama (bukan child)
				partners = self.env['res.partner'].sudo().search([
					'|',
					'&',
						('company_type', '=', 'person'),
						('parent_id', '=', False),
					'&',
						('company_type', '=', 'company'),
						('parent_id', '=', False),
					('approval_state', 'in', ['approved', False])
				])
				return [('id', 'in', partners.ids)]







	@api.depends('invoice_user_id')
	def _compute_team_id(self):
		for move in self:
			if not move.invoice_user_id.sale_team_id or not move.is_sale_document(include_receipts=True):
				continue
			team_id = self.env['crm.team']._get_default_team_id(
				user_id=move.invoice_user_id.id,
				domain=self._get_domain_sales_team())

			#Xingfloor modification
			team = self.env['crm.team'].sudo().search([('is_default','=',True)],limit=1)
			if team:
				team_id = team.id
			move.team_id = team_id

	def _get_domain_sales_team(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		company = self.env.company
		domain = ['|', ('company_id', '=', False), ('company_id', '=', company.id)]
		if user_type and 'salesperson' in user_type:
			team_member = self.env['crm.team.member'].search([('user_id','=',self.env.user.id)],limit=1)
			own_teams = team_member.mapped('crm_team_id')
			supply_types = own_teams.supply_type_ids
			get_other_teams = self.env['crm.team']
			teams = self.env['crm.team'].sudo().search(['|', ('company_id', '=', False), ('company_id', '=', company.id)])
			for team in teams:
				if not team.supply_type_ids:
					get_other_teams += team
				elif team.is_sponsor:
					get_other_teams += team

				for supply_type in team.supply_type_ids:
					if not team.is_sponsor and supply_types and supply_type.id in supply_types.ids and get_other_teams and team.id not in get_other_teams.ids:
						get_other_teams += team
			sale_teams = get_other_teams + own_teams
			domain = [('id','in',sale_teams.ids)]
		return domain

	@api.depends('move_type','sale_id')
	def _compute_invoice_default_sale_person(self):
		# We want to modify the sale person only when we don't have one and if the move type corresponds to this condition
		# If the move doesn't correspond, we remove the sale person
		for move in self:
			if move.is_sale_document(include_receipts=True):
				if move.sale_id:
					move.invoice_user_id = move.sale_id.user_id
				else:
					move.invoice_user_id = move.invoice_user_id or self.env.user
			else:
				move.invoice_user_id = False

	@api.depends('message_attachment_count', 'payment_state')
	def _compute_not_paid_and_file_attached(self):
		for record in self:
			record.not_paid_and_file_attached = record.message_attachment_count >= 1 and record.payment_state != 'paid'

	@api.depends('sale_id','sale_id.deducted_margin')
	def _compute_deducted_margin_from_invoice(self):
		for move in self:
			if move.sale_id and move.sale_id.deducted_margin:
				move.deducted_margin = move.sale_id.deducted_margin
			else:
				move.deducted_margin = 0


	@api.depends('payment_id','payment_id.is_manual_currency_rate','currency_id','payment_id.main_currency_id')
	def _compute_manual_currency_rate(self):
		for move in self:
			if move.payment_id and move.payment_id.is_manual_currency_rate and move.payment_id.main_currency_id.id != move.currency_id.id:
				move.is_manual_currency_rate = move.payment_id.is_manual_currency_rate
				move.manual_currency_rate = move.payment_id.manual_currency_rate
				move.amount_in_main_currency = move.payment_id.amount_in_main_currency
			else:
				move.is_manual_currency_rate = False
				move.manual_currency_rate = 0
				move.amount_in_main_currency = 0

	@api.model
	def create(self, vals):
		if not vals.get('invoice_date'):
			vals['invoice_date'] = datetime.now().strftime('%Y-%m-%d')

		expiration_dt = datetime.strptime(str(vals.get('invoice_date')), '%Y-%m-%d')
		year = expiration_dt.strftime('%y')
		month = expiration_dt.strftime('%m')

		sequence = False
		if vals.get('move_type') == 'out_invoice':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.out'),('company_id','=',self.env.company.id)], limit=1)
		elif vals.get('move_type') == 'in_invoice':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.in'),('company_id','=',self.env.company.id)], limit=1)
		elif vals.get('move_type') == 'out_refund':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.refund_out'),('company_id','=',self.env.company.id)], limit=1)
		elif vals.get('move_type') == 'in_refund':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.refund_in'),('company_id','=',self.env.company.id)], limit=1)

		if sequence:
			prefix = sequence.prefix or ''
			padding = sequence.padding or 0
			number = sequence.number_next_actual
			context = self.env.context
			last_account_move = self.env['account.move'].sudo().search([('name', 'like', f"{prefix}{year}{month}{number}%")], order='name desc', limit=1)
			if vals.get('move_type') == 'out_invoice' or context.get('default_move_type') == 'out_invoice':
				last_account_move = self.env['account.move'].sudo().search([('name', 'like', f"{prefix}{year}{month}%")], order='name desc', limit=1)

			if last_account_move and prefix in last_account_move.name:
				last_number = last_account_move.name.replace(f"{prefix}{year}{month}", '')
				if vals.get('move_type') == 'out_invoice' or context.get('default_move_type') == 'out_invoice':
					split_name = last_account_move.name.split('-')
					if len(split_name) > 2:
						split_name = split_name[0:2]
						last_number = "-".join(split_name)
						last_number = last_number.replace(f"{prefix}{year}{month}", '')
				
				if last_number.isdigit():
					number = int(last_number) + 1
			if not last_account_move:
				number = 1

			while True:
				next_number = f"{prefix}{year}{month}{str(number).zfill(padding)}"
				if not self.env['account.move'].search([('name', '=', next_number)]):
					vals['name'] = next_number
					sequence.number_next_actual = number + sequence.number_increment
					break
				# number += sequence.number_increment
				number += 1

		sale = False
		if vals.get('invoice_origin'):
			sale = self.env['sale.order'].search([('name','=',vals.get('invoice_origin'))], limit=1)

		if sale:
			vals['referral_fee'] = sale.referral_fee
			vals['sale_id'] = sale.id
			vals['jobsite_address'] = sale.jobsite_address
			# if sale.is_rebate:
			# 	vals['is_rebate'] = sale.is_rebate
			# 	vals['rebate_percentage'] = sale.rebate_percentage
			# 	vals['rebate_amount'] = sale.rebate_amount
		res = super(AccountMove, self).create(vals)

		for inv in res:
			if inv.is_lh_order and inv.invoice_line_ids:
				analytic_distribution = inv.invoice_line_ids[0].analytic_distribution
				for item in inv.line_ids:
					item.analytic_distribution = analytic_distribution
			xingfloor_reference = self.env['sale.order'].with_company(self.env.company).sudo().search([('id','=',int(inv.xingfloor_reference))],limit=1)
			if inv.sale_id and inv.sale_id.is_rebate and inv.advance_payment_method == 'delivered' and not inv.issync_from_xingfloor:
				inv.is_rebate = True
				inv.rebate_percentage = sale.rebate_percentage
			if xingfloor_reference and xingfloor_reference.rebate_amount > 0 and inv.issync_from_xingfloor and inv.advance_payment_method == 'delivered':
				inv.is_rebate = xingfloor_reference.is_rebate
				inv.rebate_percentage = xingfloor_reference.rebate_percentage


				
		return res

	def write(self, vals):

		for inv in self:
			user = self.env.user
			user_type_ids = user.xf_user_type_ids
			context = self.env.context
			open_preview = context.get('open_preview') if context.get('open_preview') else False
			from_compute = context.get('from_compute_amount', False)

			if (
				not from_compute
				and not self.env.su
				and user.id not in (1, 2)
				and 'salesperson' in user_type_ids.mapped('type')
				and inv.create_uid
				and user != inv.create_uid
				and open_preview == False
				and not self.env.user.has_group("xingfloor_custom.xf_group_living_hut_administrator")
			):
				raise UserError(_(f"You are not allowed to edit this record.\nOnly {inv.create_uid.name} can make changes."))

			if vals.get('jobsite_address') and inv.sale_id and inv.sale_id.jobsite_address != vals.get('jobsite_address'):
				inv.sale_id.jobsite_address = vals.get('jobsite_address')
				if inv.sale_id.picking_ids:
					for pick in inv.sale_id.invoice_ids:
						pick.jobsite_address = vals.get('jobsite_address')
				if inv.sale_id.tasks_ids:
					for task in inv.sale_id.tasks_ids:
						task.jobsite_address = vals.get('jobsite_address')
			elif vals.get('jobsite_address') == False:
				vals['jobsite_address'] = inv.sale_id.partner_shipping_id.contact_address_complete
				if inv.sale_id.picking_ids:
					for pick in inv.sale_id.invoice_ids:
						pick.jobsite_address = inv.sale_id.partner_shipping_id.contact_address_complete
				if inv.sale_id.tasks_ids:
					for task in inv.sale_id.tasks_ids:
						task.jobsite_address = inv.sale_id.partner_shipping_id.contact_address_complete

			else:
				pass

			#Assign rebate when create
			# get_rebate_account = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rebate_account_id'))
			# get_rebate_account = self.env['account.account']
			# if inv.sale_id.rebate_type == "indoor":
			#     get_rebate_account = self.env.company.xf_rebate_account_id if self.env.company.xf_rebate_account_id else False
			# else:
			#     get_rebate_account = self.env.company.xf_rebate_account_outdoor_id if self.env.company.xf_rebate_account_outdoor_id else False

			# if get_rebate_account:
			#     exist_lines = inv.invoice_line_ids.filtered(lambda x: x.account_id.id == get_rebate_account.id)
			#     item_lines = inv.line_ids.filtered(lambda x: x.account_id.id == get_rebate_account.id)
			#     if not exist_lines and inv.rebate_percentage > 0 and inv.move_type == 'out_invoice':
			#         tax_ids = False
			#         if inv.invoice_line_ids:
			#             tax_ids = inv.invoice_line_ids[0].tax_ids
			#         invoice = self.env['account.move'].browse(inv.id)
			#         self._create_rebate_lines(invoice.rebate_amount, invoice, get_rebate_account.id, tax_ids)

			#     #Assign rebate when edit in invoice
			#     if exist_lines and vals.get('rebate_percentage') and vals.get('rebate_amount'):
			#         new_rebate_amount = vals['rebate_amount']
			#         old_rebate_amount = 0
			#         for rbl in exist_lines:
			#             old_rebate_amount += rbl.price_unit
			#         if old_rebate_amount != new_rebate_amount:
			#             for mvline in exist_lines:
			#                 mvline.price_unit = -new_rebate_amount
				# else:
				#     if exist_lines and item_lines and inv.rebate_percentage != 0 and vals.get('rebate_percentage') == 0:
				#         item_ids = item_lines.ids
				#         exist_ids = exist_lines.ids

				#         self.env['account.move.line'].browse(item_ids).unlink()
				#         self.env['account.move.line'].browse(exist_ids).unlink()

				#         inv._recompute_dynamic_lines()
				#         inv._compute_amount()


			# Combine item, don't delete
			# if vals.get('invoice_line_ids') and inv.sale_id and inv.move_type == 'out_invoice':
			#     invoice_line_ids = vals['invoice_line_ids']
			#     qty_changes = False
			#     for aml in invoice_line_ids:
			#         values = {}
			#         if len(aml) >= 3:
			#             values = aml[2]
			#         if values and values.get('quantity'):
			#             qty_changes = True
			#             break

			#     if qty_changes == True:
			#         grouped_by_product = {}
			#         for inv_line in inv.invoice_line_ids:
			#             product_id = inv_line.product_id.id
			#             if product_id not in grouped_by_product:
			#                 grouped_by_product[product_id] = []
			#             grouped_by_product[product_id].append({'quantity': inv_line.quantity})

			#         for product, item in grouped_by_product.items():
			#             multiple_invoice_lines = inv.invoice_line_ids.filtered(lambda x: x.product_id.id == product)
			#             multiple_sale_lines = inv.sale_id.order_line.filtered(lambda x: x.product_id.id == product)
			#             qty_sales = sum(sol.product_uom_qty for sol in multiple_sale_lines)
			#             if len(multiple_sale_lines) > 1 and len(multiple_invoice_lines) == 1 and qty_sales >= multiple_invoice_lines.quantity:
			#                 multiple_invoice_lines.sale_line_ids = False                        
			#                 multiple_invoice_lines.sale_line_ids = multiple_sale_lines

		res = super(AccountMove, self).write(vals)
					
		for inv in self:
			for invline in inv.invoice_line_ids:
				print(invline.xingfloor_so_line_id, '/invline.xingfloor_so_line_id')
				if invline.xingfloor_so_line_id:
					xingfloor_so_line_id = self.env['sale.order.line'].sudo().search([('id','=',invline.xingfloor_so_line_id)],limit=1)
					xingfloor_so_line_id.sudo()
					preserved_price = invline.price_unit

					invline.product_uom_id = xingfloor_so_line_id.product_uom.id

					if invline.price_unit != preserved_price:
						invline.price_unit = preserved_price

			# get_rebate_account = self.env['account.account']
			# if inv.sale_id.rebate_type == "indoor":
			# 	get_rebate_account = self.env.company.xf_rebate_account_id if self.env.company.xf_rebate_account_id else False
			# else:
			# 	get_rebate_account = self.env.company.xf_rebate_account_outdoor_id if self.env.company.xf_rebate_account_outdoor_id else False

			# if get_rebate_account:
			# 	exist_lines = inv.invoice_line_ids.filtered(lambda x: x.account_id.id == get_rebate_account.id)
			# 	item_lines = inv.line_ids.filtered(lambda x: x.account_id.id == get_rebate_account.id)
			# 	if not exist_lines and inv.rebate_percentage > 0 and inv.move_type == 'out_invoice':
			# 		tax_ids = False
			# 		if inv.invoice_line_ids:
			# 			tax_ids = inv.invoice_line_ids[0].tax_ids
			# 		invoice = self.env['account.move'].browse(inv.id)
			# 		self._create_rebate_lines(invoice.rebate_amount, invoice, get_rebate_account.id, tax_ids)

			# 	#Assign rebate when edit in invoice
			# 	if exist_lines and vals.get('rebate_percentage') and vals.get('rebate_amount'):
			# 		new_rebate_amount = vals['rebate_amount']
			# 		old_rebate_amount = 0
			# 		for rbl in exist_lines:
			# 			old_rebate_amount += rbl.price_unit
			# 		if old_rebate_amount != new_rebate_amount:
			# 			for mvline in exist_lines:
			# 				mvline.price_unit = -new_rebate_amount
				# elif exist_lines and inv.rebate_percentage == 0 and inv.state == 'draft' and inv.is_rebate:
				#     for ex in exist_lines:
				#         ex.unlink()

			if vals.get('invoice_date') and inv.move_type in ['out_invoice','in_invoice','out_refund','in_refund']:
				inv.regenerate_invoice_number()

			if inv.is_lh_order and inv.invoice_line_ids:
				analytic_distribution = inv.invoice_line_ids[0].analytic_distribution
				for item in inv.line_ids:
					item.analytic_distribution = analytic_distribution

			if inv.sale_id:
				for aml in inv.invoice_line_ids:
					sol = inv.sale_id.order_line.filtered(lambda x: x.product_id.id == aml.product_id.id and x.product_uom_qty == aml.quantity)[:1]
					if sol:
						aml.sale_line_ids = sol
			else:
				for aml in inv.invoice_line_ids:
					aml.sale_line_ids = False


		return res

	
	@api.model
	def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
		context = self.env.context
		user = self.env.user
		user_type = self.env.user.xf_user_type_ids.mapped('type')

		params = context.get('params') if context.get('params') else False
		invoice_ids = []
		if params and params.get('invoice_ids'):
			raw_invoice_ids = params.get('invoice_ids')
			if raw_invoice_ids:
				if isinstance(raw_invoice_ids, str):
					try:
						invoice_ids = json.loads(raw_invoice_ids)
					except Exception:
						try:
							invoice_ids = eval(raw_invoice_ids)
						except Exception:
							invoice_ids = []
				elif isinstance(raw_invoice_ids, list):
					invoice_ids = raw_invoice_ids

		if invoice_ids:
			domain = domain + [('id', 'in', invoice_ids)]

		if 'admin' not in user_type:
			if 'assistant' in user_type:
				domain = domain + ['|', ('invoice_user_id', 'in', [user.id, False] + user.supervisor_ids.ids), ('other_user_ids', 'in', [user.id, False] + user.supervisor_ids.ids)]
			else:
				domain = domain + ['|', ('invoice_user_id', '=', [user.id, False]), ('other_user_ids', 'in', [user.id, False])]

		records = super(AccountMove, self).web_search_read(domain, specification, offset, limit, order, count_limit)
		return records

	# Don't delete it
	# def read(self, fields=None, load='_classic_read'):
	#     records = super(AccountMove, self).read(fields=fields, load=load)
	#     user_type = self.env.user.xf_user_type_ids.mapped('type')
	#     user = self.env.user
	#     print('context: ', self.env.context, '==========')
	#     if 'admin' not in user_type:
	#         if 'assistant' in user_type:
	#             allowed_users = [self.env.user.id, False] + self.env.user.supervisor_ids.ids
	#             records = [record for record in records if (record.get('invoice_user_id') in allowed_users and record.get('move_type') == 'out_invoice') or record.get('move_type') != 'out_invoice']
	#         else:
	#             records = [record for record in records if (record.get('invoice_user_id') == self.env.user.id or self.env.user.id in record.get('other_user_ids', []) or self.env.user.id in record.get('other_user_ids', []) and record.get('move_type') == 'out_invoice') or record.get('move_type') != 'out_invoice']
	#     return records
	
	@api.model
	def read_group(self, domain, fields=None, groupby=None, offset=0, limit=None, orderby=False, lazy=False):
		user = self.env.user
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		
		move_types = [value for item in domain if isinstance(item, (tuple, list)) and len(item) == 3 and item[0] == 'move_type' and item[1] == '=' for value in [item[2]]]

		move_type = move_types[0] if move_types else None
		if 'admin' not in user_type and move_type == 'out_invoice':
			if 'assistant' in user_type:
				domain = domain + ['|',('invoice_user_id', 'in', [user.id, False] + user.supervisor_ids.ids), ('other_user_ids','in', [user.id, False] + user.supervisor_ids.ids)]
			else:
				domain = domain + ['|',('invoice_user_id', '=', [user.id, False]), ('other_user_ids','in', [user.id, False])]
		
		res = super(AccountMove, self).read_group(domain, fields, groupby, offset, limit, orderby, lazy)
		return res

	def _get_discount_allocation_account(self):
		if self.is_sale_document(include_receipts=True) and self.sale_id.is_sponsor:
			# xf_sponsor_order_discount_account_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sponsor_order_discount_account_id'))
			# xf_sponsor_order_discount_account_id = self.env['account.account'].sudo().browse(xf_sponsor_order_discount_account_id)
			xf_sponsor_order_discount_account_id = self.env.company.xf_sponsor_order_discount_account_id if self.env.company.xf_sponsor_order_discount_account_id else False
			if not xf_sponsor_order_discount_account_id:
				raise ValidationError("Please define default account discount for sponsor order first!, Please contact your administrator.")
			return xf_sponsor_order_discount_account_id
		if self.is_sale_document(include_receipts=True) and self.company_id.account_discount_expense_allocation_id:
			return self.company_id.account_discount_expense_allocation_id
		if self.is_purchase_document(include_receipts=True) and self.company_id.account_discount_income_allocation_id:
			return self.company_id.account_discount_income_allocation_id
		return None

	@api.onchange('rebate_percentage')
	def onchange_rebate_amount(self):
		for move in self:
			amount_untaxed = 0
			for line in move.invoice_line_ids:
				if not line.is_rebate:
					amount_untaxed += line.price_subtotal
			if move.rebate_percentage > 0:
				rebate_amount = amount_untaxed * move.rebate_percentage
				move.rebate_amount = rebate_amount
				move.sale_id.rebate_percentage = move.rebate_percentage
			else:
				move.rebate_amount = 0
		
	@api.depends('move_type', 'partner_id', 'company_id')
	def _compute_narration(self):
		super()._compute_narration()

		default_user = self.env['res.users'].sudo().search(
			[('default_invoice_tnc', '!=', False), ('active', '=', True)],
			limit=1
		)

		for order in self:
			if not default_user:
				continue

			if order.company_id and order.company_id.id == 4:
				tnc = default_user.default_invoice_tnc_lh
			else:
				tnc = default_user.default_invoice_tnc

			if not tnc:
				continue

			if not order.narration:
				order.narration = tnc.note

	def _compute_amount(self):
		super()._compute_amount()
		for move in self:
			# Kode existing untuk manual currency rate
			if move.is_manual_currency_rate and move.payment_id and move.payment_id.amount_in_main_currency != move.amount_total_signed and move.currency_id.id != move.main_currency_id.id:
				move.amount_total_signed = move.payment_id.amount_in_main_currency
			
			# Kode existing untuk lumpsump
			amount_untaxed = move.amount_untaxed
			amount_total = move.amount_untaxed + move.amount_tax
			if self.env.context.get('lumpsump'):
				decimal_part, _ = math.modf(amount_total)
				decimal_part = round(decimal_part, 2)
				if decimal_part == 0:
					pass
				elif decimal_part >= 0.5:
					amount_untaxed += (1 - decimal_part)
				else:
					amount_untaxed -= decimal_part

				move.amount_untaxed = amount_untaxed
				move.amount_total = move.amount_untaxed + move.amount_tax

	def _create_rebate_lines(self, amount, inv, get_rebate_account, tax_ids):
		self.ensure_one()
		if get_rebate_account:
			rebate_account = self.env['account.account'].browse(get_rebate_account)
			rebate_amount = inv.currency_id.round(amount)
			rebate_lines = [{
				'account_id': rebate_account.id,
				'name': rebate_account.name,
				'move_id': inv.id,
				'price_unit': -rebate_amount,
				'is_rebate': True,
				'currency_id': inv.currency_id.id,
				'tax_ids': tax_ids if tax_ids else False,
			}]
			self.env['account.move.line'].create(rebate_lines)
		return
	
	def _xf_reverse_moves_validation(self):
		if self.move_type == 'out_invoice' and self.sale_id:
			# sale_order_id = self.env['sale.order'].search([
			#     ('name', '=', self.invoice_origin),
			# ], limit=1)
			
			# if sale_order_id:
			undone_picking_ids = self.sale_id.picking_ids.filtered(lambda x: x.state not in ['done', 'cancel'] and x.picking_type_id.code == 'outgoing')

			if undone_picking_ids:
				raise UserError(_("All Delivery Order should be done before create credit note."))

		elif self.move_type == 'in_invoice':
			purchase_order_id = self.env['purchase.order'].search([
				('name', '=', self.invoice_origin)
			], limit=1)
			
			if purchase_order_id:
				undone_picking_ids = purchase_order_id.picking_ids.filtered(lambda x: x.state not in ['done', 'cancel'] and x.picking_type_id.code == 'incoming')

				if undone_picking_ids:
					raise UserError(_("All Receipt should be done before create debit note."))
	
	# Tidak pakai validasi lagi
	# def _reverse_moves(self, default_values_list=None, cancel=False):
	# 	# self._xf_reverse_moves_validation()
	# 	res = super(AccountMove, self)._reverse_moves(default_values_list=default_values_list, cancel=cancel)
	# 	return res
	
	def get_grouped_invoice_lines(self):
		source_so = None
		
		if self.issync_from_xingfloor:
			SaleOrder = self.env['sale.order'].sudo()
			ref_val = (self.ref or '').strip()
			origin_val = (self.invoice_origin or '').strip()

			def find_so(val):
				if not val: return None
				so = SaleOrder.search([('name', '=', val)], limit=1)
				if so: return so
				so = SaleOrder.search([('quotation_number', '=', val)], limit=1)
				if so: return so
				so = SaleOrder.search([('name', 'ilike', val)], limit=1)
				if so: return so
				so = SaleOrder.search([('quotation_number', 'ilike', val)], limit=1)
				return so if so else None

			if ref_val: source_so = find_so(ref_val)
			if not source_so and origin_val: source_so = find_so(origin_val)

		addon_map = {}
		if source_so:
			for sol in source_so.order_line:
				addon_map[sol.product_id.id] = sol.optional_from_popover

		self.ensure_one()
		processed_line_ids = set()
		herringbone_by_product = defaultdict(list)
		raw_groups = []
		current_main = None

		def is_herringbone(line):
			return line.sale_line_ids and any(
				l.supply_install_id and 'HERRINGBONE' in l.supply_install_id.name.upper()
				for l in line.sale_line_ids
			)

		for idx, line in enumerate(self.invoice_line_ids.sorted(key=lambda l: l.sequence)):
			if line.id in processed_line_ids:
				continue

			sale_line = line.sale_line_ids[:1] and line.sale_line_ids[0] or None
			is_addon = line.optional_from_popover

			if not is_addon:
				current_main = {'main': line, 'addons': [], 'index': idx}
				raw_groups.append(current_main)
			elif current_main:
				current_main['addons'].append(line)

			processed_line_ids.add(line.id)

		temp_result = []

		for group in raw_groups:
			main_line = group['main']

			if is_herringbone(main_line):
				sale_line = main_line.sale_line_ids[0]
				if sale_line.product_state != 'cancel':
					key = (sale_line.product_id.product_tmpl_id.id,
							sale_line.supply_install_id.id)
					herringbone_by_product[key].append(group)
			else:
				group['override_used_qty'] = main_line.used_qty or 0.0
				temp_result.append(group)

		for group_list in herringbone_by_product.values():
			if not group_list:
				continue

			origin_line = group_list[0]['main']
			idx = group_list[0]['index']
			
			origin_uom_cat = origin_line.product_uom_id.category_id 

			qty_total = 0.0
			subtotal_total = 0.0
			used_qty_total = 0.0
			
			names = set()
			merged_addons = []

			for g in group_list:
				qty_total += g['main'].quantity or 0.0
				subtotal_total += g['main'].price_subtotal
				used_qty_total += g['main'].used_qty or 0.0
				names.add(g['main'].name)
				
				for addon in g['addons']:
					addon_uom_cat = addon.product_uom_id.category_id
					is_same_uom = addon_uom_cat == origin_uom_cat
					
					if is_herringbone(addon) and is_same_uom:
						qty_total += addon.quantity or 0.0
						subtotal_total += addon.price_subtotal
						used_qty_total += addon.used_qty or 0.0
						names.add(addon.name)
					else:
						merged_addons.append(addon)

			qty_total = round(qty_total, 3)
			
			unit_price = subtotal_total / qty_total if qty_total else 0.0
			merged_name = ' + '.join(sorted(names))

			temp_result.append({
				'main': origin_line,
				'addons': merged_addons,
				'override_qty': qty_total,
				'override_subtotal': subtotal_total,
				'override_unit_price': unit_price,
				'override_name': merged_name,
				'override_used_qty': used_qty_total,
				'index': idx,
			})

		temp_result.sort(key=lambda x: x.get('index', 0))

		if self.is_lumpsum:
			lumpsum_line = None
			non_lumpsum_groups = []

			for group in temp_result:
				if group['main'].is_lumpsum_line:
					lumpsum_line = group
				else:
					non_lumpsum_groups.append(group)

			if lumpsum_line and non_lumpsum_groups:
				lumpsum_total = self.amount_untaxed
				total_qty = sum(g['override_qty'] if 'override_qty' in g else g['main'].quantity for g in non_lumpsum_groups)

				for group in non_lumpsum_groups:
					line_qty = group.get('override_qty', group['main'].quantity)
					
					if total_qty > 0:
						proportional_amount = (line_qty / total_qty) * lumpsum_total
						proportional_unit_price = proportional_amount / line_qty if line_qty > 0 else 0

						group['override_subtotal'] = proportional_amount
						group['override_unit_price'] = proportional_unit_price

			return non_lumpsum_groups

		return temp_result

	def action_lumpsump(self):
		self.ensure_one()
		xf_lumpsump_line_ids = []
		for line in self.invoice_line_ids:
			values = {
				'product_id': line.product_id.id,
				'quantity': line.quantity,
				'price_unit': line.price_unit,
				'product_uom': line.product_uom_id.id,
				'account_move_line_id': line.id,
			}
			xf_lumpsump_line_ids.append((0,0, values))


		wiz = self.env['xf.lumpsump.wizard'].create({
			'account_move_id': self.id,
			'xf_lumpsump_line_ids': xf_lumpsump_line_ids,
		})
			
		return {
			'type': 'ir.actions.act_window',
			'name': 'Lump Sum',
			'res_model': 'xf.lumpsump.wizard',
			'view_mode': 'form',
			'target': 'new',
			'res_id': wiz.id,
		}

	@api.depends('invoice_line_ids.sale_line_ids.order_id.picking_ids.state')
	def _compute_delivery_orders(self):
		for move in self:
			pickings = self.env['stock.picking']
			for line in move.invoice_line_ids:
				so = line.sale_line_ids.order_id
				if so:
					pickings |= so.picking_ids.filtered(lambda p: p.state != 'cancel')
			move.delivery_orders = pickings

	def _compute_tax_totals_without_rebate(self):
		"""Compute tax totals excluding rebate lines and their related taxes."""
		for move in self:

			if move.is_invoice(include_receipts=True):
				rebate_account_ids = []
				if move.company_id.xf_rebate_account_id:
					rebate_account_ids.append(move.company_id.xf_rebate_account_id.id)
				if move.company_id.xf_rebate_account_outdoor_id:
					rebate_account_ids.append(move.company_id.xf_rebate_account_outdoor_id.id)
				
				base_lines = move.invoice_line_ids.filtered(
					lambda l: l.display_type == 'product' and l.account_id.id not in rebate_account_ids
				)

				base_line_values_list = [l._convert_to_tax_base_line_dict() for l in base_lines]
				sign = move.direction_sign

				if move.id:
					epd_lines = move.line_ids.filtered(
						lambda line: line.display_type == 'epd' and line.account_id.id not in rebate_account_ids
					)

					base_line_values_list += [
						{
							**line._convert_to_tax_base_line_dict(),
							'handle_price_include': False,
							'quantity': 1.0,
							'price_unit': sign * line.amount_currency,
						}
						for line in epd_lines
					]

				kwargs = {
					'base_lines': base_line_values_list,
					'currency': move.currency_id or move.journal_id.currency_id or move.company_id.currency_id,
					'tax_lines': None,
					'is_company_currency_requested': move.currency_id != move.company_id.currency_id,
				}

				tax_totals = self.env['account.tax']._prepare_tax_totals(**kwargs)

				if move.invoice_cash_rounding_id:
					rounding_amount = move.invoice_cash_rounding_id.compute_difference(move.currency_id, tax_totals['amount_total'])
					totals = tax_totals
					totals['display_rounding'] = True
					if rounding_amount:
						if move.invoice_cash_rounding_id.strategy == 'add_invoice_line':
							totals['rounding_amount'] = rounding_amount
							totals['formatted_rounding_amount'] = formatLang(self.env, totals['rounding_amount'], currency_obj=move.currency_id)
						elif move.invoice_cash_rounding_id.strategy == 'biggest_tax':
							if totals['subtotals_order']:
								max_tax_group = max((
									tax_group
									for tax_groups in totals['groups_by_subtotal'].values()
									for tax_group in tax_groups
								), key=lambda tax_group: tax_group['tax_group_amount'])
								max_tax_group['tax_group_amount'] += rounding_amount
								max_tax_group['formatted_tax_group_amount'] = formatLang(self.env, max_tax_group['tax_group_amount'], currency_obj=move.currency_id)
						totals['amount_total'] += rounding_amount
						totals['formatted_amount_total'] = formatLang(self.env, totals['amount_total'], currency_obj=move.currency_id)

				move.tax_totals_without_rebate = tax_totals
			else:
				move.tax_totals_without_rebate = None
				
	def action_fill_so_fields(self):
		for inv in self:
			sale_orders = inv.invoice_line_ids.mapped('sale_line_ids.order_id')
			if not sale_orders:
				continue
			sale = sale_orders[0]
			updates = {}
			if not inv.padlock_no and sale.padlock_no:
				updates['padlock_no'] = sale.padlock_no
			if not inv.laying_direction and sale.laying_direction:
				updates['laying_direction'] = sale.laying_direction
			if updates:
				inv.write(updates)


	def action_post(self):
		for move in self:

			if not move.is_lh_order:
				for line in move.invoice_line_ids:

					if not line.product_id:
						continue

					if line.company_id.id == 1:
						if not line.sudo().with_context(active_test=False).tax_ids:
							raise ValidationError(_("Each invoice line must have at least one tax configured."))

		res = super(AccountMove, self).action_post()
		for move in self:
			dp_lines = move.invoice_line_ids.filtered(lambda x: x.product_id and x.is_downpayment)
			for invline in dp_lines:
				if invline.sale_line_ids:
					for sol in invline.sale_line_ids:
						if sol.is_downpayment:
							sol.price_unit = invline.price_unit
			if move.state == 'posted' and move.rebate_percentage > 0 and move.move_type == 'out_invoice':
				if not move.sale_id.is_rebate and move.is_rebate:
					return {
						'type': 'ir.actions.act_window',
						'name': 'Credit Note',
						'res_model': 'account.move.reversal',
						'view_mode': 'form',
						'target': 'new',
						'context': {'active_id': move.id, 'active_model': 'account.move','open_credit_note': True}
					}
				elif move.sale_id.is_rebate and move.advance_payment_method == 'delivered':
					return {
						'type': 'ir.actions.act_window',
						'name': 'Credit Note',
						'res_model': 'account.move.reversal',
						'view_mode': 'form',
						'target': 'new',
						'context': {'active_id': move.id, 'active_model': 'account.move','open_credit_note': True}
					}
				elif not move.sale_id:
					return {
						'type': 'ir.actions.act_window',
						'name': 'Credit Note',
						'res_model': 'account.move.reversal',
						'view_mode': 'form',
						'target': 'new',
						'context': {'active_id': move.id, 'active_model': 'account.move','open_credit_note': True}
					}
		return res

	@api.depends(
		'line_ids.matched_debit_ids',
		'line_ids.matched_credit_ids',
		'line_ids.full_reconcile_id'
	)
	def _compute_payment_date(self):
		for move in self:
			move.payment_date = False

			if move.move_type not in ('out_invoice', 'out_refund'):
				continue

			dates = []

			# Ambil semua move line invoice yang saldo customer
			receivable_lines = move.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')

			for line in receivable_lines:
				# Ambil matched debit
				for match in line.matched_debit_ids:
					pay_move = match.debit_move_id.move_id
					if pay_move and pay_move.payment_id:
						dates.append(pay_move.date)

				# Ambil matched credit
				for match in line.matched_credit_ids:
					pay_move = match.credit_move_id.move_id
					if pay_move and pay_move.payment_id:
						dates.append(pay_move.date)

			# Kalau ada multiple payment: ambil yang terakhir
			move.payment_date = max(dates) if dates else False

	@api.depends('currency_id', 'company_currency_id', 'amount_total', 'amount_total_signed')
	def _compute_amount_in_words(self):
		for move in self:
			currency = move.company_currency_id

			if move.currency_id and move.currency_id != move.company_currency_id:
				amount = abs(move.amount_total_signed or 0.0)
			else:
				amount = abs(move.amount_total or 0.0)

			if not amount:
				move.amount_in_words = False
				continue

			words = currency.with_context(lang='en_US').amount_to_text(amount).upper()

			if words.startswith(currency.name.upper()):
				words = words[len(currency.name):].strip()

			words = ' '.join(words.split())

			move.amount_in_words = words
	
	@api.depends('invoice_line_ids', 'invoice_line_ids.price_unit', 'invoice_line_ids.quantity', 'invoice_line_ids.discount')
	def _compute_gross_and_discount(self):
		for move in self:
			gross = 0.0
			discount = 0.0

			for line in move.invoice_line_ids:
				if line.display_type != 'product':
					continue

				line_gross = line.price_unit * line.quantity
				line_discount = line_gross * (line.discount / 100.0)

				gross += line_gross
				discount += line_discount

			move.gross_subtotal = gross
			move.total_discount = discount

	def button_cancel(self):
		if self.env.context.get('disable_cancel_from_so'):
			return True
		return super(AccountMove, self).button_cancel()

class AccountMoveLine(models.Model):
	_inherit = 'account.move.line'

	rebate_move_id = fields.Many2one('account.move', 'Entry Ref')
	is_rebate = fields.Boolean('Is Rebate')
	sqft = fields.Float(string='Sqft', compute="_compute_sqft", store=True, readonly=False, tracking=True)
	account_id = fields.Many2one(
		comodel_name='account.account',
		string='Account',
		compute='_compute_account_id', store=True, readonly=False, precompute=True,
		inverse='_inverse_account_id',
		index=False,  # covered by account_move_line_account_id_date_idx defined in init()
		auto_join=True,
		ondelete="cascade",
		domain="[('deprecated', '=', False), ('account_type', '!=', 'off_balance')]",
		check_company=True,
		tracking=True,
		copy=True
	)
	jobsite_address = fields.Text('Jobsite Address')
	is_lumpsump = fields.Boolean('Is Line Lump Summed?')
	price_unit = fields.Float(digits='XF Accurate Decimal')
	product_uom_qty_alias = fields.Float(string='Lump Sum Quantity')
	price_total_target = fields.Monetary(string='Lump Sum Price', currency_field='currency_id')
	is_include_tax_target = fields.Boolean(string='Include Tax', default=False)
	original_quantity = fields.Float(string='Original Qty', readonly=True, copy=False)
	original_quantity_so = fields.Float(string='Original Qty SO', readonly=True, copy=False)
	installation_group_id = fields.Many2one('xf.installation.group', 'Installation')
	supply_install_id = fields.Many2one('xf.supply.and.installation.type', 'Supply & Install Type', store=True)
	area = fields.Char('Area')
	uom_reference = fields.Char('UoM Reference', compute="_compute_uom_reference", store=True)
	product_uom = fields.Many2one(
			comodel_name='uom.uom',
			string="Unit of Measure",
			compute='_compute_product_uom',
			store=True, readonly=False, precompute=True, ondelete='restrict',
			domain="[('category_id', '=', product_uom_category_id)]")
	product_uom_qty = fields.Float(
		string="Quantity",
		compute='_compute_product_uom_qty',
		digits='Product Unit of Measure', default=1.0,
		store=True, readonly=False, required=True, precompute=True)
	order_id = fields.Many2one(
		comodel_name='sale.order',
		string="Order Reference",
		required=True, ondelete='cascade', index=True, copy=False)
	product_packaging_qty = fields.Float(
		string="Packaging Quantity",
		compute='_compute_product_packaging_qty',
		store=True, readonly=False, precompute=True)
	product_packaging_id = fields.Many2one(
		comodel_name='product.packaging',
		string="Packaging",
		compute='_compute_product_packaging_id',
		store=True, readonly=False, precompute=True,
		domain="[('sales', '=', True), ('product_id','=',product_id)]",
		check_company=True)
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type', default=lambda self: self._get_default_installation())
	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	product_template_id = fields.Many2one(
		string="Product Template",
		comodel_name='product.template',
		compute='_compute_product_template_id',
		readonly=False,
		search='_search_product_template_id', copy=True, store=True, force_save="1")
	installation_groups = fields.Many2many('xf.installation.group', compute="_compute_supply_install_ids")
	supply_install_ids2 = fields.Many2many('xf.supply.and.installation.type', compute="_compute_supply_install_ids")
	product_ids = fields.Many2many('product.template', 'product_tmpl_sol_rel','producttmpl_id','sol_id', string="Products", readonly=True, compute="_compute_installation_type")
	is_pricelist = fields.Boolean(string='Is Pricelist', compute="_compute_is_pricelist", readonly=True, store=True)
	is_lumpsum_line = fields.Boolean("Lump Sum Line")
	analytic_account_id = fields.Many2one('account.analytic.account', 'Analytic Account', compute="_compute_analytic_account", store=True)
	item_qty = fields.Float('Item Qty')
	item_price_unit = fields.Float('Item Price Unit')
	is_installation_product = fields.Boolean(compute='_compute_is_installation_product', store=True)
	used_qty = fields.Float('Used Qty', compute="_compute_used_qty", store=True)
	optional_from_popover = fields.Boolean(
		string='Package',
		store=True,
		readonly=False,
		copy=True
	)
	xingfloor_so_line_id = fields.Integer(string='XF SO Line', index=True)

	@api.depends('product_id')
	def _compute_is_installation_product(self):
		install_product_id = int(self.env['ir.config_parameter'].sudo().get_param(
			'xingfloor_custom.xf_installation_product_tmpl_id', 0
		))
		
		for line in self:
			line.is_installation_product = (
				line.product_id.product_tmpl_id.id == install_product_id
			)
	
	def write(self, vals):
		context = self.env.context

		if 'optional_from_popover' in vals and not context.get('stop_sync_from_so'):
			new_val = vals['optional_from_popover']
			for line in self:
				if line.xingfloor_so_line_id:
					so_line = self.env['sale.order.line'].sudo().browse(line.xingfloor_so_line_id)
					if so_line.exists() and so_line.optional_from_popover != new_val:
						so_line.with_context(stop_sync_from_inv=True).write({
							'optional_from_popover': new_val
						})
				
				if line.sale_line_ids:
					line.sale_line_ids.with_context(stop_sync_from_inv=True).write({
						'optional_from_popover': new_val
					})

		changes_per_move = {}

		if not set(vals.keys()) & TRACKED_FIELDS:
			return super().write(vals)

		for line in self:

			if line.tax_line_id:
				continue

			if line.account_id and line.account_id.account_type in (
				'tax', 'asset_receivable', 'liability_payable'
			):
				continue

			changes = []

			for field in TRACKED_FIELDS & vals.keys():
				field_def = line._fields[field]
				old_value = line[field]
				new_value = vals[field]

				if field_def.type == 'many2one':
					if (old_value.id if old_value else False) == new_value:
						continue
				elif field_def.type in ['many2many', 'one2many']:
					new_ids = set(old_value.ids)
					for command in new_value:
						if isinstance(command, (list, tuple)) and len(command) > 0:
							cmd = int(command[0])
							if cmd == 6:
								new_ids = set(command[2])
							elif cmd == 4:
								new_ids.add(command[1])
							elif cmd in (2, 3):
								new_ids.discard(command[1])
							elif cmd == 5:
								new_ids.clear()
					if set(old_value.ids) == new_ids:
						continue
				else:
					if old_value == new_value:
						continue

				if field_def.type == 'many2one':
					old_value = old_value.display_name if old_value else ''
					new_value = (
						self.env[field_def.comodel_name]
						.browse(new_value).display_name
						if new_value else ''
					)
				elif field_def.type in ['many2many', 'one2many']:
					old_value = ', '.join(old_value.mapped('display_name')) if old_value else 'None'
					new_value_records = self.env[field_def.comodel_name].browse(list(new_ids))
					new_value = ', '.join(new_value_records.mapped('display_name')) if new_value_records else 'None'
				elif field_def.type in ['float', 'monetary']:
					old_value = f"{old_value:,.2f}" if old_value else "0.00"
					new_value = f"{new_value:,.2f}" if new_value else "0.00"
				elif field_def.type in ['char', 'text']:
					old_value = old_value or ''
					new_value = new_value or ''
				else:
					old_value = str(old_value) if old_value else ''
					new_value = str(new_value) if new_value else ''

				changes.append(
					f"<li><b>{field_def.string}</b>: {old_value} → {new_value}</li>"
				)

			if changes and line.move_id:
				changes_per_move.setdefault(line.move_id, {})
				changes_per_move[line.move_id][line.id] = changes


		res = super().write(vals)


		return res

	def _sync_back_to_xf_batch(self, xf_ids, new_val):
		if not xf_ids:
			return

		so_lines = self.env['sale.order.line'].sudo().browse(xf_ids)

		if so_lines.exists():
			so_lines.with_context(stop_sync_from_so=True).write({
				'optional_from_popover': new_val
			})

	@api.depends('sale_line_ids.used_qty')
	def _compute_used_qty(self):
		for line in self:
			# invoice bisa link ke beberapa sale line, tapi biasanya 1
			sale_line = line.sale_line_ids[:1]  
			line.used_qty = sale_line.used_qty if sale_line else 0
			
	def is_first_downpayment(self, line):
		lines = line.move_id.invoice_line_ids.filtered(lambda x: x.is_downpayment)
		first_downpayment = False
		if lines and line.quantity == 0:
			first_downpayment = True
		return first_downpayment



	@api.depends('product_id','product_uom_id','quantity')
	def _compute_sqft(self):
		for line in self:
			sqft_uom = line.product_uom_id.category_id.uom_ids.filtered(lambda x: x.is_sqft)[:1]
			if sqft_uom and line.product_id and line.quantity > 0 and not line.product_uom_id.is_sqft:
				converted_qty = line.product_uom_id._compute_quantity(line.quantity, sqft_uom)
				line.sqft = converted_qty
			elif line.product_id and line.quantity > 0 and line.product_uom_id.is_sqft:
				line.sqft = line.quantity
			else:
				line.sqft = 0


	@api.depends('purchase_line_id','purchase_line_id.analytic_account_id', 'sale_line_ids.analytic_account_id', 'sale_line_ids', 'move_id.is_lh_order', 'stock_valuation_layer_ids','stock_valuation_layer_ids.stock_move_id')
	def _compute_analytic_account(self):
		for aml in self:
			if aml.purchase_line_id and aml.purchase_line_id.analytic_account_id:
				aml.analytic_account_id = aml.purchase_line_id.analytic_account_id
				aml.analytic_distribution = aml.purchase_line_id.analytic_distribution

			elif aml.sale_line_ids:
				for sol in aml.sale_line_ids:
					if sol.analytic_account_id:
						aml.analytic_account_id = sol.analytic_account_id
						aml.analytic_distribution = {sol.analytic_account_id.id: 100.0}
			elif aml.stock_valuation_layer_ids:
				move = aml.stock_valuation_layer_ids[0].stock_move_id
				if move.analytic_account_id:
					aml.analytic_account_id = move.analytic_account_id
					aml.analytic_distribution = {move.analytic_account_id.id: 100.0}
				else:
					move.analytic_account_id = False
					move.analytic_distribution = False
			else:
				aml.analytic_account_id = False

			if aml.stock_valuation_layer_ids:
				move = aml.stock_valuation_layer_ids[0].stock_move_id
				if move.analytic_account_id:
					for item in aml.move_id.line_ids:
						item.analytic_account_id = move.analytic_account_id
						item.analytic_distribution = {move.analytic_account_id.id: 100.0}
				else:
					for item in aml.move_id.line_ids:
						item.analytic_account_id = False
						item.analytic_distribution = False



	@api.onchange('installation_group_id', 'supply_type_id')
	def _onchange_product_domain(self):
		domain = []

		if self.supply_type_id and self.supply_type_id.supply_type == 'service':
			domain = [('detailed_type', '=', 'service')]

		elif self.installation_group_id:
			domain = [('installation_group_ids', 'in', [self.installation_group_id.id])]

		return {'domain': {'product_id': domain}}

	@api.depends('product_id.pricelist_item_ids')
	def _compute_is_pricelist(self):
		for line in self:
			line.is_pricelist = 1 if line.product_id.pricelist_item_ids else 0

	def _search_product_template_id(self, operator, value):
		return [('product_id.product_tmpl_id', operator, value)]
	
	def _get_default_installation(self):
		installation_type_id = False
		if self.order_id.subscription_state == False:
			last_line = self.order_id.order_line.sorted(key=lambda x: x.id and x.optional_from_popover == False and x.product_id.detailed_type != 'product' and x.package_installation_type_id, reverse=True)[0] if self.order_id.order_line else None
			if last_line and last_line.installation_type_id:
				installation_type_id = last_line.package_installation_type_id
		return installation_type_id

	# FX journal conversion only (not tied to XF Accurate Decimal on price_unit).
	XF_FX_DIGITS = 12
	XF_STANDARD_FX_DIGITS = 2

	def _xf_is_purchase_fx_context(self):
		"""Vendor bills, bill CN, stock valuation, and vendor payments."""
		self.ensure_one()
		move = self.move_id
		if not move:
			return False
		if move.move_type in ('in_invoice', 'in_refund'):
			return True
		if move.move_type == 'entry':
			if move.stock_move_id:
				return True
			if move.payment_id and move.payment_id.partner_type == 'supplier':
				return True
		return False

	@api.model
	def _xf_is_purchase_fx_payment(self, partner_type):
		return partner_type == 'supplier'

	@api.model
	def _xf_round_currency_rate(self, rate, is_purchase):
		"""Round company→document rate; purchase uses 12 dp on the quoted multiplier."""
		if not rate or rate == 1:
			return rate
		rate = float(rate)
		if is_purchase:
			multiplier = float_round(1.0 / rate, precision_digits=self.XF_FX_DIGITS)
			return 1.0 / multiplier if multiplier else rate
		return self._xf_round_company_to_document_rate_two_dp(rate)

	@api.model
	def _xf_round_company_journal_amount(self, amount, is_purchase=False, company=None):
		if amount in (False, None):
			return amount
		if is_purchase:
			return float_round(amount, precision_digits=self.XF_FX_DIGITS)
		company = company or self.env.company
		return company.currency_id.round(amount)

	def _xf_get_effective_currency_rate(self):
		"""DB rate, then 12 dp (purchase) or 2 dp (sales) on the multiplier."""
		self.ensure_one()
		if self.currency_id == self.company_currency_id:
			return 1.0
		full_rate = self.env['res.currency']._get_conversion_rate(
			self.company_currency_id,
			self.currency_id,
			self.company_id,
			self._get_rate_date(),
		)
		return self._xf_round_currency_rate(full_rate, self._xf_is_purchase_fx_context())

	def _xf_balance_from_amount_currency(self, amount_currency):
		self.ensure_one()
		if self.currency_id == self.company_currency_id:
			return amount_currency
		rate = self._xf_get_effective_currency_rate()
		if not rate:
			return amount_currency
		return self._xf_round_company_journal_amount(
			amount_currency / rate,
			is_purchase=self._xf_is_purchase_fx_context(),
			company=self.company_id,
		)

	def _xf_line_uses_fx_journal_precision(self):
		self.ensure_one()
		if not self.currency_id or not self.company_currency_id:
			return False
		if self.currency_id == self.company_currency_id:
			return False
		move = self.move_id
		if not move:
			return False
		if move.is_invoice(include_receipts=True):
			return True
		if move.move_type == 'entry' and move.payment_id:
			return True
		return False

	def _xf_snapshot_balance(self):
		self.ensure_one()
		if self._xf_line_uses_fx_journal_precision():
			return self._xf_round_company_journal_amount(
				self.balance,
				is_purchase=self._xf_is_purchase_fx_context(),
				company=self.company_id,
			)
		return self.company_id.currency_id.round(self.balance)

	@api.model
	def _xf_round_company_to_document_rate_two_dp(self, rate):
		"""
		Round the Odoo company→document rate to 2 decimal places in a way that matches user-facing FX quotes.
		"""
		if not rate or rate == 1:
			return rate
		rate = float(rate)
		if rate >= 1.0:
			return round(rate, 2)
		reciprocal = round(1.0 / rate, 2)
		if not reciprocal:
			return rate
		return 1.0 / reciprocal

	@api.depends(
		'currency_id', 'company_id', 'move_id.date', 'move_id.move_type',
		'move_id.stock_move_id', 'move_id.payment_id', 'move_id.payment_id.partner_type',
	)
	def _compute_currency_rate(self):
		super()._compute_currency_rate()
		for line in self:
			if not line.currency_rate or line.currency_rate == 1:
				continue
			if line.currency_id == line.company_currency_id:
				continue
			line.currency_rate = line._xf_get_effective_currency_rate()

	@contextmanager
	def _sync_invoice(self, container):
		if container['records'].env.context.get('skip_invoice_line_sync'):
			yield
			return

		def existing():
			return {
				line: {
					'amount_currency': line.currency_id.round(line.amount_currency),
					'balance': line._xf_snapshot_balance(),
					'currency_rate': line.currency_rate,
					'price_subtotal': line.currency_id.round(line.price_subtotal),
					'move_type': line.move_id.move_type,
				} for line in container['records'].with_context(
					skip_invoice_line_sync=True,
				).filtered(lambda l: l.move_id.is_invoice(True))
			}

		def changed(fname):
			return line not in before or before[line][fname] != after[line][fname]

		before = existing()
		yield
		after = existing()
		for line in after:
			if (
				line.display_type == 'product'
				and (not changed('amount_currency') or line not in before)
			):
				amount_currency = line.move_id.direction_sign * line.currency_id.round(line.price_subtotal)
				if line.amount_currency != amount_currency or line not in before:
					line.with_context(skip_invoice_line_sync=True).amount_currency = amount_currency
				if line.currency_id == line.company_id.currency_id:
					line.with_context(skip_invoice_line_sync=True).balance = amount_currency

		after = existing()
		for line in after:
			if (
				(changed('amount_currency') or changed('currency_rate') or changed('move_type'))
				and (not changed('balance') or (line not in before and not line.balance))
			):
				if line._xf_line_uses_fx_journal_precision():
					balance = line._xf_balance_from_amount_currency(line.amount_currency)
				else:
					balance = line.company_id.currency_id.round(
						line.amount_currency / line.currency_rate
					)
				line.with_context(skip_invoice_line_sync=True).balance = balance

		self._xf_rebalance_fx_invoice_payment_term_lines(
			container['records'].mapped('move_id'),
		)

		self.env.add_to_compute(self._fields['debit'], container['records'])
		self.env.add_to_compute(self._fields['credit'], container['records'])

	@api.depends(
		'move_id',
		'move_id.is_manual_currency_rate',
		'move_id.amount_in_main_currency',
		'amount_currency',
		'currency_rate',
		'display_type',
		'move_id.move_type',
	)
	def _compute_balance(self):
		for line in self:
			if line.display_type in ('line_section', 'line_note'):
				line.balance = False
			elif not line.move_id.is_invoice(include_receipts=True):
				# Only act as a default value when none of balance/debit/credit is specified
				# balance is always the written field because of `_sanitize_vals`.
				# Virtual record holds just the differences coming from the onchange
				# so we need to recover balance of stored lines to calculate correctly the
				# new line balance.
				active_line_ids = [lid for lid in self.env.context.get('line_ids', []) if isinstance(lid, int)]
				existing_lines = self.env['account.move.line'].browse(active_line_ids)
				outdated_lines = line.move_id.line_ids._origin
				new_lines = line.move_id.line_ids - line
				line.balance = -sum((existing_lines - outdated_lines + new_lines).mapped('balance'))

			if (
				line.move_id
				and line.move_id.is_manual_currency_rate
				and line.move_id.amount_in_main_currency
				and line.balance
			):
				if line.balance < 0:
					line.balance = -line.move_id.amount_in_main_currency
				elif line.balance > 0:
					line.balance = line.move_id.amount_in_main_currency
			elif line.move_id.is_invoice(include_receipts=True) and line.display_type == 'product':
				if line.currency_id != line.company_currency_id:
					line.balance = line._xf_balance_from_amount_currency(line.amount_currency)
				else:
					line.balance = line.amount_currency

	@api.model
	def _xf_rebalance_fx_invoice_payment_term_lines(self, moves):
		"""Receivable/payable absorbs per-line FX rounding so the move stays balanced."""
		for move in moves:
			if not move.is_invoice(True) or move.currency_id == move.company_id.currency_id:
				continue
			term_lines = move.line_ids.filtered(lambda l: l.display_type == 'payment_term')
			if len(term_lines) != 1:
				continue
			term_line = term_lines[0]
			other_lines = move.line_ids - term_line
			is_purchase = term_line._xf_is_purchase_fx_context()
			other_debit = 0.0
			other_credit = 0.0
			for line in other_lines:
				balance = self._xf_round_company_journal_amount(
					line.balance,
					is_purchase=is_purchase,
					company=move.company_id,
				)
				if balance > 0.0:
					other_debit += balance
				elif balance < 0.0:
					other_credit += -balance
			term_line.with_context(skip_invoice_line_sync=True).balance = (
				self._xf_round_company_journal_amount(
					other_credit - other_debit,
					is_purchase=is_purchase,
					company=move.company_id,
				)
			)

	def _convert_to_tax_base_line_dict(self):
		result = super()._convert_to_tax_base_line_dict()
		if self.currency_id != self.company_currency_id and self.move_id.is_invoice(include_receipts=True):
			rate = self._xf_get_effective_currency_rate()
			if rate:
				result['rate'] = rate
		return result

	@api.onchange('account_id')
	def _inverse_account_id(self):
		self._inverse_analytic_distribution()
		self._conditional_add_to_compute('tax_ids', lambda line: (
			line.account_id.tax_ids
			and not line.product_id.taxes_id.filtered(lambda tax: tax.company_id == line.company_id)
		))

	def _compute_account_id(self):
		term_lines = self.filtered(lambda line: line.display_type == 'payment_term')
		if term_lines:
			moves = term_lines.move_id
			self.env.cr.execute("""
				WITH previous AS (
					SELECT DISTINCT ON (line.move_id)
						'account.move' AS model,
						line.move_id AS id,
						NULL AS account_type,
						line.account_id AS account_id
					FROM account_move_line line
					WHERE line.move_id = ANY(%(move_ids)s)
					AND line.display_type = 'payment_term'
					AND line.id != ANY(%(current_ids)s)
				),
				properties AS(
					SELECT DISTINCT ON (property.company_id, property.name, property.res_id)
						'res.partner' AS model,
						SPLIT_PART(property.res_id, ',', 2)::integer AS id,
						CASE
							WHEN property.name = 'property_account_receivable_id' THEN 'asset_receivable'
							ELSE 'liability_payable'
						END AS account_type,
						SPLIT_PART(property.value_reference, ',', 2)::integer AS account_id
					FROM ir_property property
					JOIN res_company company ON property.company_id = company.id
					WHERE property.name IN ('property_account_receivable_id', 'property_account_payable_id')
					AND property.company_id = ANY(%(company_ids)s)
					AND property.res_id = ANY(%(partners)s)
				ORDER BY property.company_id, property.name, property.res_id, account_id
				),
				default_properties AS(
					SELECT DISTINCT ON (property.company_id, property.name)
						'res.partner' AS model,
						company.partner_id AS id,
						CASE
							WHEN property.name = 'property_account_receivable_id' THEN 'asset_receivable'
							ELSE 'liability_payable'
						END AS account_type,
						SPLIT_PART(property.value_reference, ',', 2)::integer AS account_id
					FROM ir_property property
					JOIN res_company company ON property.company_id = company.id
					WHERE property.name IN ('property_account_receivable_id', 'property_account_payable_id')
					AND property.company_id = ANY(%(company_ids)s)
					AND property.res_id IS NULL
				ORDER BY property.company_id, property.name, account_id
				),
				fallback AS (
					SELECT DISTINCT ON (account.company_id, account.account_type)
						'res.company' AS model,
						account.company_id AS id,
						account.account_type AS account_type,
						account.id AS account_id
					FROM account_account account
					WHERE account.company_id = ANY(%(company_ids)s)
					AND account.account_type IN ('asset_receivable', 'liability_payable')
					AND account.deprecated = 'f'
				)
				SELECT * FROM previous
				UNION ALL
				SELECT * FROM default_properties
				UNION ALL
				SELECT * FROM properties
				UNION ALL
				SELECT * FROM fallback
			""", {
				'company_ids': moves.company_id.ids,
				'move_ids': moves.ids,
				'partners': [f'res.partner,{pid}' for pid in moves.commercial_partner_id.ids],
				'current_ids': term_lines.ids
			})
			accounts = {
				(model, id, account_type): account_id
				for model, id, account_type, account_id in self.env.cr.fetchall()
			}
			for line in term_lines:
				account_type = 'asset_receivable' if line.move_id.is_sale_document(include_receipts=True) else 'liability_payable'
				move = line.move_id
				account_id = (
					accounts.get(('account.move', move.id, None))
					or accounts.get(('res.partner', move.commercial_partner_id.id, account_type))
					or accounts.get(('res.partner', move.company_id.partner_id.id, account_type))
					or accounts.get(('res.company', move.company_id.id, account_type))
				)
				if line.move_id.fiscal_position_id:
					account_id = line.move_id.fiscal_position_id.map_account(self.env['account.account'].browse(account_id))
				line.account_id = account_id

		product_lines = self.filtered(lambda line: line.display_type == 'product' and line.move_id.is_invoice(True))
		for line in product_lines:
			if line.product_id:
				fiscal_position = line.move_id.fiscal_position_id
				accounts = line.with_company(line.company_id).product_id\
					.product_tmpl_id.get_product_accounts(fiscal_pos=fiscal_position)
				if line.move_id.is_sale_document(include_receipts=True):
					if line.move_id.sale_id.journal_id:
						line.account_id = line.move_id.journal_id.default_account_id or accounts['income'] or line.account_id
					else:
						line.account_id = accounts['income'] or line.account_id
				elif line.move_id.is_purchase_document(include_receipts=True):
					line.account_id = accounts['expense'] or line.account_id
			elif line.partner_id:
				account_id = self.env['account.account']._get_most_frequent_account_for_partner(
					company_id=line.company_id.id,
					partner_id=line.partner_id.id,
					move_type=line.move_id.move_type,
				)
				if account_id:
					line.account_id = account_id
		for line in self:
			if not line.account_id and line.display_type not in ('line_section', 'line_note'):
				previous_two_accounts = line.move_id.line_ids.filtered(
					lambda l: l.account_id and l.display_type == line.display_type
				)[-2:].account_id
				if len(previous_two_accounts) == 1 and len(line.move_id.line_ids) > 2:
					line.account_id = previous_two_accounts
				else:
					line.account_id = line.move_id.journal_id.default_account_id
	
	@api.depends('account_id', 'company_id', 'discount', 'price_unit', 'quantity', 'currency_rate')
	def _compute_discount_allocation_needed(self):
		for line in self:
			line.discount_allocation_dirty = True
			discount_allocation_account = line.move_id._get_discount_allocation_account()

			if not discount_allocation_account or line.display_type != 'product' or line.currency_id.is_zero(line.discount):
				line.discount_allocation_needed = False
				continue
			
			discount_label = _("Discount")
			if line.move_id.sale_id and line.move_id.sale_id.is_sponsor:
				# xf_sponsor_order_discount_account_label = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sponsor_order_discount_account_label')
				xf_sponsor_order_discount_account_label = self.env.company.xf_sponsor_order_discount_account_label
				if xf_sponsor_order_discount_account_label:
					discount_label = _(xf_sponsor_order_discount_account_label)

			discounted_amount_currency = line.currency_id.round(line.move_id.direction_sign * line.quantity * line.price_unit * line.discount/100)
			discount_allocation_needed = {}
			discount_allocation_needed_vals = discount_allocation_needed.setdefault(
				frozendict({
					'account_id': line.account_id.id,
					'move_id': line.move_id.id,
					'currency_rate': line.currency_rate,
				}),
				{
					'display_type': 'discount',
					'name': discount_label,
					'amount_currency': 0.0,
				},
			)
			discount_allocation_needed_vals['amount_currency'] += discounted_amount_currency
			discount_allocation_needed_vals = discount_allocation_needed.setdefault(
				frozendict({
					'move_id': line.move_id.id,
					'account_id': discount_allocation_account.id,
					'currency_rate': line.currency_rate,
				}),
				{
					'display_type': 'discount',
					'name': discount_label,
					'amount_currency': 0.0,
				},
			)
			discount_allocation_needed_vals['amount_currency'] -= discounted_amount_currency
			line.discount_allocation_needed = {k: frozendict(v) for k, v in discount_allocation_needed.items()}

	def action_open_lumpsum_form(self):
		self.ensure_one()
		action = self.env.ref('xingfloor_custom.action_account_move_line_lumpsum_form').sudo().read()[0]
		action['res_id'] = self.id
		return action
	
	def action_confirm_lumpsum(self):
		if self.env.context.get('keep_lumpsum'):
			for record in self:
				# Simpan original_quantity hanya jika belum pernah disimpan
				if record.product_uom_qty_alias and record.quantity != record.product_uom_qty_alias:
					vals = {'quantity': record.product_uom_qty_alias}
					if not record.original_quantity:
						vals['original_quantity'] = record.quantity
					record.with_context(check_move_validity=False, skip_qty_update=True).write(vals)

				tax_excl = record.price_subtotal
				tax_incl = record.price_total

				if record.price_total_target != 0:
					if record.is_include_tax_target:
						if not tax_excl:
							raise ValidationError("Cannot calculate tax: subtotal is zero.")
						get_tax = round((tax_incl - tax_excl) / tax_excl, 2)
						new_total_unit_price = record.price_total_target / (1 + get_tax)
					else:
						new_total_unit_price = record.price_total_target

					qty = record.product_uom_qty_alias or record.quantity or 1.0
					new = new_total_unit_price / qty
					print('NEW : ', new, '==================')
					record.price_unit = new_total_unit_price / qty

				record._sync_lumpsum_to_sale()

	def _sync_lumpsum_to_sale(self):
		for line in self:
			sale_lines = line.sale_line_ids
			for sale_line in sale_lines:
				sale_line.write({
					'price_total_target': line.price_total_target,
					'is_include_tax_target': line.is_include_tax_target,
				})


	@api.depends('product_id')
	def _compute_product_template_id(self):
		for line in self:
			line.product_template_id = line.product_id.product_tmpl_id

	def _round_uom(self, qty, rounding):
		if rounding <= 0.0:
			raise ValueError("Rounding precision from UoM must be greater than zero.")
		return round(round(qty / rounding) * rounding, 10)
	
	@api.onchange('product_ids')
	def _onchange_product_ids(self):
		if self.product_ids:
			return {'domain': {'product_id': [('id', 'in', self.product_ids.ids)]}}
		return {'domain': {'product_id': []}}

	@api.depends('installation_type_id', 'supply_type_id', 'supply_type_id.supply_type', 'installation_group_id')
	def _compute_installation_type(self):
		for line in self:

			if line.move_id.move_type in ('in_invoice'):
				base_domain = [('purchase_ok', '=', True)]
			else:
				base_domain = [('sale_ok', '=', True)]

			if line.supply_type_id and line.supply_type_id.supply_type == 'service' and not line.installation_type_id:
				domain = base_domain + [
					('detailed_type', '=', 'service')
				]
				products = self.env['product.template'].search(domain)
				line.product_ids = products
				continue

			if line.installation_group_id:
				domain = base_domain + [
					('installation_group_ids', 'in', [line.installation_group_id.id])
				]
				products = self.env['product.template'].search(domain)
				line.product_ids = products
				continue

			domain = base_domain
			products = self.env['product.template'].search(domain)
			line.product_ids = products


	def assign_supply_install_type(self):
		account_line = self.env['account.move.line'].search([])
		for line in account_line:
			supply_install = self.env['xf.supply.and.installation.type'].search([('supply_type_id','=',line.supply_type_id.id),('installation_type_id','=',line.installation_type_id.id)], limit=1)
			line.write({'supply_install_id': supply_install.id})

	@api.onchange('supply_install_id')
	def onchange_xf_supply_install(self):
		for line in self:
			if line.supply_install_id:
				line.installation_type_id = line.supply_install_id.installation_type_id
				line.supply_type_id = line.supply_install_id.supply_type_id
			else:
				line.installation_type_id = False
				line.supply_type_id = False

	@api.depends('product_template_id')
	def _compute_supply_install_ids(self):
		for line in self:
			if line.product_template_id:
				self.supply_install_ids2 = self.product_template_id.supply_install_ids
				self.installation_groups = self.product_template_id.installation_group_ids
			else:
				supply_install_ids2 = self.env['xf.supply.and.installation.type'].search([])
				self.supply_install_ids2 = supply_install_ids2
				installation_groups = self.env['xf.installation.group'].search([])
				self.installation_groups = installation_groups
	
	@api.depends('product_id')
	def _compute_product_uom(self):
		for line in self:
			if not line.product_uom or (line.product_id.uom_id.id != line.product_uom.id):
				default_uom = line.product_id.sales_reference_uom_id if line.product_id.sales_reference_uom_id else line.product_id.uom_id
				line.product_uom = default_uom

	@api.depends('product_id', 'product_uom_qty', 'product_uom')
	def _compute_product_packaging_id(self):
		for line in self:
			# remove packaging if not match the product
			if line.product_packaging_id.product_id != line.product_id:
				line.product_packaging_id = False
			# suggest biggest suitable packaging matching the SO's company
			if line.product_id and line.product_uom_qty and line.product_uom:
				suggested_packaging = line.product_id.packaging_ids\
						.filtered(lambda p: p.sales and (p.product_id.company_id <= p.company_id <= line.company_id))\
						._find_suitable_product_packaging(line.product_uom_qty, line.product_uom)
				line.product_packaging_id = suggested_packaging or line.product_packaging_id

	@api.depends('product_packaging_id', 'product_uom', 'product_uom_qty')
	def _compute_product_packaging_qty(self):
		self.product_packaging_qty = 0
		for line in self:
			if not line.product_packaging_id:
				continue
			line.product_packaging_qty = line.product_packaging_id._compute_qty(line.product_uom_qty, line.product_uom)

	@api.depends('display_type', 'product_id', 'product_packaging_qty')
	def _compute_product_uom_qty(self):
		for line in self:
			if line.display_type:
				line.product_uom_qty = 0.0
				continue

			if not line.product_packaging_id:
				continue
			packaging_uom = line.product_packaging_id.product_uom_id
			qty_per_packaging = line.product_packaging_id.qty
			product_uom_qty = packaging_uom._compute_quantity(
				line.product_packaging_qty * qty_per_packaging, line.product_uom)   
			if float_compare(product_uom_qty, line.product_uom_qty, precision_rounding=line.product_uom.rounding) != 0:
				line.product_uom_qty = product_uom_qty
	
	def create(self, vals_list):
		if isinstance(vals_list, dict):
			vals_list = [vals_list]

		for vals in vals_list:
			if vals.get('xingfloor_so_line_id'):
				so_line = self.env['sale.order.line'].sudo().browse(vals['xingfloor_so_line_id'])
				if so_line.exists():
					vals['optional_from_popover'] = so_line.optional_from_popover
				continue

			move_id = vals.get('move_id')
			product_id = vals.get('product_id')
			
			if move_id and product_id:
				move = self.env['account.move'].sudo().browse(move_id)
				origin = move.ref
				if origin:
					so = self.env['sale.order'].sudo().search([('name', '=', origin)], limit=1)
					
					if so:
						match_so_line = so.order_line.sudo().filtered(
							lambda l: l.product_id.id == product_id
						)

						if match_so_line:
							target_line = match_so_line[0]
							vals['xingfloor_so_line_id'] = target_line.id
							vals['optional_from_popover'] = target_line.optional_from_popover
							
							if hasattr(target_line, 'original_quantity'):
								vals['original_quantity_so'] = target_line.original_quantity

		return super().create(vals_list)
	
			
	@api.depends(
	'product_uom', 'product_uom.uom_type', 'product_uom.is_sqft',
	'order_id.is_touch_up_order', 'order_id.is_repair_order', 'original_quantity_so', 'quantity', 'product_uom_id', 'sale_line_ids.product_uom_qty_alias'
	)
	def _compute_uom_reference(self):
		is_creating = self.env.context.get('is_first_creation')
		self = self.filtered(lambda x:x.id and x.move_type != 'in_invoice')

		for line in self:
			has_lumpsum_alias = any(sol.product_uom_qty_alias > 0 for sol in line.sale_line_ids)

			if is_creating and has_lumpsum_alias:
				line.uom_reference = f"{line.quantity} {line.product_uom_id.name}"
				continue
				
			uom_reference = ''
			if line.product_uom_id and line.quantity > 0:
				categ_id = self.env['uom.category'].search([
					('id', '=', line.product_uom_id.category_id.id)
				], limit=1)

				if categ_id and not line.order_id.is_touch_up_order and not line.order_id.is_repair_order:

					line_db_id = line.id or line._origin.id
					so_id = line.sale_line_ids.order_id.name if line.sale_line_ids else line.move_id.sale_id.name


					invoiced_lines = self.env['account.move.line'].browse([])

					if line_db_id:
						invoiced_lines = self.env['account.move.line'].search([
							('product_id', '=', line.product_id.id),
							('original_quantity_so', '=', line.original_quantity_so),
							('move_id.sale_id.name', '=', so_id),
							('move_id.state', 'in', ['draft', 'posted']),
							('id', '!=', line_db_id),
						])

					if invoiced_lines:
						actual_qty = line.quantity
					else:
						actual_qty = line.original_quantity_so if line.original_quantity_so > 0 else line.quantity

					if line.product_uom_id.uom_type == 'reference':
						sqft_lines = categ_id.uom_ids.filtered(lambda x: x.is_sqft)[:1]
						uom_reference = f"{actual_qty} {line.product_uom_id.name}"
						if sqft_lines:
							sqft_uom = sqft_lines[0]
							quantity = actual_qty * sqft_uom.ratio
							quantity = self._round_uom(quantity, sqft_uom.rounding)
							quantity = round(quantity, 2)
							if float(quantity).is_integer():
								quantity = int(quantity)
							uom_reference = f"{quantity} {sqft_uom.name}"


					elif line.product_uom_id.uom_type == 'bigger':
						ref_uom = categ_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
						if ref_uom:
							ref_uom = ref_uom[0]
							if actual_qty == 1.0:
								reference_qty = actual_qty * line.product_uom_id.ratio
								reference_qty = self._round_uom(reference_qty, ref_uom.rounding)
								reference_qty = round(reference_qty, 2)
							else:
								reference_qty = line.product_uom_id._compute_quantity(actual_qty, ref_uom)
								reference_qty = self._round_uom(reference_qty, ref_uom.rounding)
								reference_qty = round(reference_qty, 2)
							if float(reference_qty).is_integer():
								reference_qty = int(reference_qty)
							uom_reference = f"{reference_qty} {ref_uom.name}"

					else:
						box_lines = categ_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
						if box_lines:
							box_uom = box_lines[0]
							sqft_per_box = line.product_uom_id.ratio
							box_quantity = Decimal(actual_qty) / Decimal(sqft_per_box)
							box_quantity = box_quantity.quantize(Decimal('0.01'), rounding=ROUND_DOWN)
							box_quantity_rounded = ceil(box_quantity)

							expected_qty = self._round_uom(
								box_quantity_rounded * sqft_per_box,
								line.product_uom_id.rounding
							)
							expected_qty = round(expected_qty, 2)

							if round(line.quantity, 2) != expected_qty:
								if not self.env.context.get('skip_qty_update'):
									if line.id:
										if line.original_quantity_so == 0:
											line.with_context(skip_qty_update=True, check_move_validity=False).write({'quantity': expected_qty})
										else:
											line.with_context(skip_qty_update=True, check_move_validity=False).write({'original_quantity_so': expected_qty})
									else:
										if line.original_quantity_so == 0:
											line.update({'quantity': expected_qty})
										else:
											line.update({'original_quantity_so': expected_qty})

							box_display = int(box_quantity_rounded) if float(box_quantity_rounded).is_integer() else round(box_quantity_rounded, 2)
							uom_reference = f"{box_display} {box_uom.name}"

				else:
					uom_reference = ''
			else:
				uom_reference = ''

			line.uom_reference = uom_reference
	
	@api.depends('product_id')
	def _compute_name(self):
		term_by_move = (self.move_id.line_ids | self).filtered(
			lambda l: l.display_type == 'payment_term'
		).sorted(
			lambda l: l.date_maturity if l.date_maturity else date.max
		).grouped('move_id')

		for line in self.filtered(lambda l: not l.move_id.inalterable_hash):

			if line.display_type == 'payment_term':
				term_lines = term_by_move.get(line.move_id, self.env['account.move.line'])
				n_terms = len(line.move_id.invoice_payment_term_id.line_ids)
				name = line.move_id.payment_reference or ''
				if n_terms > 1:
					index = term_lines._ids.index(line.id) if line in term_lines else len(term_lines)
					name = _('%s installment #%s', name, index+1).lstrip()
				line.name = name
				continue

			if not line.product_id or line.display_type in ('line_section', 'line_note'):
				continue

			product = (
				line.product_id.with_context(lang=line.partner_id.lang)
				if line.partner_id.lang
				else line.product_id
			)

			values = []

			if line.journal_id.type == 'sale':
				if product.description_sale and product.description_sale.strip():
					desc = product.description_sale.strip()
				elif product.description and re.sub(r'<.*?>', '', product.description).strip():
					desc = product.description.strip()
				else:
					desc = product.name.strip()

			elif line.journal_id.type == 'purchase':
				if product.description_purchase and product.description_purchase.strip():
					desc = product.description_purchase.strip()
				elif product.description and re.sub(r'<.*?>', '', product.description).strip():
					desc = product.description.strip()
				else:
					desc = product.name.strip()
			desc_clean = re.sub(r'<.*?>', '', desc).strip()

			line.name = desc_clean

	@api.onchange('move_id')
	def _onchange_set_analytic_distribution_from_department(self):
		for line in self:
			move = line.move_id
			if (
				move
				and move.move_type == 'entry'
				and move.department_id
				and not line.analytic_distribution
			):
				line.analytic_distribution = {
					move.department_id.id: 100.0
				}

	@api.depends('sale_line_ids')
	def _compute_optional_from_popover(self):
		for line in self:
			if line.sale_line_ids:
				val_from_so = any(sol.optional_from_popover for sol in line.sale_line_ids)
				line.optional_from_popover = val_from_so
			else:
				line.optional_from_popover = line.optional_from_popover