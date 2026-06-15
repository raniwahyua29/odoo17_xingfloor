from odoo import api, fields, models, tools, _
from collections import defaultdict
from odoo.exceptions import UserError, ValidationError, AccessError
from itertools import groupby
from datetime import datetime, timedelta
from odoo.fields import Command
from dateutil.relativedelta import relativedelta
from markupsafe import Markup
from math import ceil, isclose
from odoo.tools.float_utils import float_compare, float_is_zero, float_round
from odoo.tools.misc import clean_context, OrderedSet, groupby, formatLang
from odoo.tools import float_is_zero, format_date, float_round, float_compare, is_html_empty
from json import loads
from odoo.osv import expression
from odoo.exceptions import ValidationError
from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN
from odoo.addons.sale.models.sale_order import SaleOrder as SaleOrderCore
from odoo.osv.expression import AND
from lxml import etree
import xmlrpc.client
import math
import pytz
import json
import ssl
import re
import ast
import logging
SALE_ORDER_STATE = [
	('draft', "Quotation"),
	('sent', "Quotation Sent"),
	('sale', "Sales Order"),
	('done', "Completed"),
	('cancel', "Cancelled"),
]

INVOICE_STATUS = [
	('upselling', 'Upselling Opportunity'),
	('invoiced', 'Fully Invoiced'),
	('to invoice', 'To Invoice'),
	('no', 'Nothing to Invoice')
]


class SaleOrder(models.Model):
	_inherit = 'sale.order'
	_order = 'id desc, date_order desc'

	jobsite_address = fields.Text('Jobsite Address', tracking=True)
	is_soft_reserve_readonly = fields.Boolean(compute='_compute_is_soft_reserve_readonly')

	@api.depends('state', 'reserve_state')
	def _compute_is_soft_reserve_readonly(self):
		is_admin = self.env.user.has_group('xingfloor_custom.xf_group_admin')
		for order in self:
			order.is_soft_reserve_readonly = (
				(order.state == 'sale' or order.reserve_state == 'reserve')
				and not is_admin
			)
	
	def _get_default_company(self):
		company = self.env['res.company'].sudo().search([('is_contractor','=',True)], limit=1)
		return company
	
	def _get_default_contractor(self):
		contractor_id = self.env['xf.contractor'].sudo().search([('is_default','=', True)], limit=1)
		return contractor_id

	xf_contractor_id = fields.Many2one('xf.contractor', string="Contractor", default=_get_default_contractor, tracking=True, compute="_compute_installer_ids", store=True)
	contractor_id = fields.Many2one('res.company', string="Contractor (Company)", default=_get_default_company, tracking=True)
	survey_id = fields.Many2one('xf.site.survey', string="Survey")
	survey_state = fields.Selection(
		[
			("posted", "Posted"),
			("ongoing", "On Going"),
			("completed", "Completed"),
			("cancelled", "Cancel")
		])
	survey_date = fields.Datetime('Site Survey Start Date', tracking=True)
	survey_date_to = fields.Datetime('Site Survey End Date', tracking=True)
	delivery_date = fields.Datetime('Actual Delivery Date', tracking=True)
	delivery_date_to = fields.Datetime('Delivery Date To', tracking=True)
	is_same_as_installation_date = fields.Boolean("Same as Installation Date", help="Would make the Delivery Date same as Installation Date")
	is_delivery_red = fields.Boolean('Is Delivery Date Red', compute="_compute_is_delivery_red")
	installation_date = fields.Datetime('Installation Date', tracking=True)
	installation_date_to = fields.Datetime('Installation Date To', tracking=True)
	cement_date = fields.Datetime('Cement Date', tracking=True)
	leveling_date = fields.Datetime('Leveling Date', tracking=True)
	leveling_date_to = fields.Datetime('Leveling Date To', tracking=True)
	clear_rubbish_date = fields.Datetime('Clear Rubbish Date', tracking=True)
	clear_rubbish_date_to = fields.Datetime('Clear Rubbish Date To', tracking=True)
	is_installation_red = fields.Boolean('Is Installation Date Red', compute="_compute_is_installation_red")
	surveyor_domain = fields.Many2many('res.users', compute="_compute_surveyor_domain", string="Available Surveyor")
	driver_domain = fields.Many2many('res.users', compute="_compute_driver_domain", string="Available Driver")
	installer_domain = fields.Many2many('res.users', compute="_compute_installer_domain", string="Available Installer")
	state = fields.Selection(
		selection=SALE_ORDER_STATE,
		string="Status",
		readonly=True, copy=True, index=True,
		tracking=3,
		default='draft')
	previous_state = fields.Selection(
		selection=SALE_ORDER_STATE,
		string="Previous Status",
		readonly=True, copy=True, index=True,
		tracking=3)

	def _get_default_surveyor(self):
		surveyor_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_surveyor_user_id'))

		if surveyor_id:
			return self.env['res.users'].sudo().browse(surveyor_id)
		
	helper_ids = fields.Many2many(
		"res.users",
		"sale_order_helper_rel",
		"order_id",
		"user_id",
		string="Helpers",
		default=lambda self: self._get_default_helpers(),
		tracking=True
	)
	surveyor_id = fields.Many2one('res.users', 'Surveyor', tracking=True, default=lambda self: self._get_default_surveyor())
	driver_id = fields.Many2one("res.users", string="Driver", tracking=True, default=lambda self: self._get_default_driver(), track_visibility='onchange')
	driver_ids = fields.Many2many('res.users', string="Drivers", tracking=True)
	installer_ids = fields.Many2many(
		"res.users",
		"installer_res_users_rel",
		"sale_id",
		"user_id",
		string="Installer", tracking=True,
		compute='_compute_installer_ids',
		store=True
	)
	area_ids = fields.One2many('xf.site.survey.area', 'sale_id', string='Area', related="survey_id.area_ids")
	is_floor_uneven = fields.Boolean(tracking=True)
	padlock_no = fields.Char(string="Lock No.", tracking=True)
	house_type = fields.Selection(
		string='House Type', related="survey_id.house_type")
	
	dismantle_vinyl = fields.Boolean(string='Dismantle Vinyl', related="survey_id.dismantle_vinyl")
	protection_sheet = fields.Boolean(string='Protection Sheet', related="survey_id.protection_sheet")
	bring_patty = fields.Boolean(string='Bring Patty', related="survey_id.bring_patty")
	bring_hand_cutter = fields.Boolean(string='Bring Hand Cutter', related="survey_id.bring_hand_cutter")
	dismantle_skirting = fields.Boolean(string='Dismantle Skirting', related="survey_id.dismantle_skirting")
	shifting_furniture = fields.Boolean(string='Shifting Furniture', related="survey_id.shifting_furniture")
	clear_rubbish = fields.Boolean(string='Clear Rubbish', related="survey_id.clear_rubbish")
	floor_uneven = fields.Boolean(string='Floor Uneven')
	leveling = fields.Boolean(string='Leveling', related="survey_id.leveling")

	code_pvc_l = fields.Boolean(string='Code + PVC (L)')
	code_pvc_t = fields.Boolean(string='Code + PVC (T)')
	code_pvc_d = fields.Boolean(string='Code + PVC (D)')

	code_pvc_l_ = fields.Char(related="survey_id.code_pvc_l", string="L")
	code_pvc_t_ = fields.Char(related="survey_id.code_pvc_t", string="T")
	code_pvc_d_ = fields.Char(related="survey_id.code_pvc_d", string="D")

	alum_1 = fields.Char(string='Code + Alum 1', related="survey_id.alum_1")
	alum_2 = fields.Char(string='Code + Alum 2', related="survey_id.alum_2")
	edging = fields.Char(string='Edging', related="survey_id.edging")
	trim_door = fields.Char(string='Trim Door', related="survey_id.trim_door")
	metal_door = fields.Selection(string="Metal Door", related="survey_id.metal_door")

	po_confirmation_date = fields.Datetime('PO Confirmation Date', compute="_purchase_expected_date", store=True)

	is_topup_partial = fields.Boolean(default=False, tracking=True)
	exchange_order_id = fields.Many2one('sale.order', 'Exchange Order', tracking=True)
	exchange_order_ids = fields.One2many('sale.order', 'exchange_order_id', tracking=True, string="Exchange Orders")
	exchange_order_count = fields.Integer('Exchange Order Count', tracking=True, compute="_compute_exchange_order_ids", store=True)
	xf_topup_product_partial_ids = fields.One2many('xf.top.up.product.partial','sale_id')
	payment_state = fields.Boolean(
		string="Payment State",
		compute="_compute_payment_state",
		store=True
	)
	linked_purchase_order_ids = fields.Many2many('purchase.order')
	supply_type_ids = fields.Many2many('xf.supply.type', 'sale_line_team_rel', 'sale_line_id','team_id', related="team_id.supply_type_ids")
	is_touch_up_order = fields.Boolean('Is Touch Up Order')
	touch_up_count = fields.Integer('Touch Up Count', compute="_compute_touch_up_count", store=True)
	touch_up_ids = fields.One2many('sale.order', 'sale_id')
	other_count = fields.Integer('Other Order', compute="_compute_other_count", store=True)
	other_ids = fields.One2many('sale.order', 'sale_id')
	is_other_order = fields.Boolean('Is Other Order')
	touch_up_reason = fields.Text('Touch Up Reason')
	is_repair_order = fields.Boolean('Is Repair Order')
	repair_count = fields.Integer('Repair Count', compute="_compute_repair_count", store=True)
	repair_ids = fields.One2many('sale.order', 'sale_id')
	repair_reason = fields.Text('Reason')
	sale_id = fields.Many2one('sale.order', 'Sale Order')

	is_topup_order = fields.Boolean('Is Add On Order')
	is_warranty_order = fields.Boolean('Is Warranty Order')
	top_up_ids = fields.One2many('sale.order','topup_sale_id')
	top_up_count = fields.Integer('Add On Count', compute="_compute_top_up_count", store=True)
	topup_sale_id = fields.Many2one('sale.order', 'Sale Order Ref (Add On)')
	topup_type = fields.Selection([
		('broken', 'Broken'),
		('addons', 'Addons'),
	], string='Add On Type')
	topup_reason = fields.Text('Add On Reason')
	show_reschedule_button = fields.Boolean('Show Reschedule Button', compute='_compute_show_reschedule_button')
	partner_id = fields.Many2one(
		comodel_name='res.partner',
		string="Customer",
		required=True, change_default=True, index=True,
		tracking=1,
		check_company=True, copy=True,
		# domain=lambda self: self._get_partner_domain(),
	)
	partner_shipping_id = fields.Many2one(
		comodel_name='res.partner',
		string="Delivery Address",
		compute='_compute_partner_shipping_id',
		store=True, readonly=False, required=True, precompute=True,
		check_company=True,
		index='btree_not_null', copy=True,
		domain=lambda self: self._get_partner_shipping_domain())
	partner_invoice_id = fields.Many2one(
		comodel_name='res.partner',
		string="Invoice Address",
		compute='_compute_partner_invoice_id',
		store=True, readonly=False, required=True, precompute=True,
		check_company=True,
		index='btree_not_null', copy=True,
		domain=lambda self: self._get_partner_invoice_domain())
	is_rebate = fields.Boolean('Is Rebate', tracking=True)
	rebate_type = fields.Selection([
		('indoor', 'Indoor'),
		('outdoor', 'Outdoor'),
	], string="Rebate Type", related="user_id.xf_user_crm_type")
	rebate_percentage = fields.Float('Rebate Percentage', tracking=True)
	rebate_amount = fields.Monetary('Rebate Amount', tracking=True, compute="_compute_rebate_amount", store=True)
	tax_totals = fields.Binary(compute='_compute_tax_totals', exportable=False, copy=True)
	is_touch_up_user = fields.Boolean('Is Touch Up User')
	deducted_margin = fields.Monetary('Deducted Margin', compute="_compute_deducted_margin", store=True)
	team_id = fields.Many2one(
		comodel_name='crm.team',
		string="Sales Team",
		compute='_compute_team_id',
		store=True, readonly=False, precompute=True, ondelete="set null",
		change_default=True, check_company=True,  # Unrequired company
		tracking=True,
		copy=True,
		domain=lambda self: self._get_domain_sales_team())
	is_sponsor = fields.Boolean('Is Sponsor Team ID', compute="_compute_is_sponsor", store=True)
	journal_id = fields.Many2one(
		'account.journal', string="Invoicing Journal",
		compute="_compute_journal_id", store=True, readonly=False, precompute=True,
		domain=[('type', '=', 'sale')], check_company=True,
		help="If set, the SO will invoice in this journal; "
			"otherwise the sales journal with the lowest sequence is used.",
		copy=True, tracking=True)
	installation_delivery_state = fields.Selection([
		('notconfirmed', 'Not Confirmed'),
		('ongoing', 'On Going'),
		('completed', 'Completed')
	], string="Task Status", compute="_compute_installation_delivery_state", store=True)
	is_credit_limit_approved = fields.Boolean('Approve Credit Limit')
	floor_plan_image_ids = fields.One2many('xf.image.gallery', 'sale_order_id', string='Floor Plan Images')
	amount_untaxed = fields.Monetary(string="Untaxed Amount", store=True, compute='_compute_amounts', tracking=5)
	amount_tax = fields.Monetary(string="Taxes", store=True, compute='_compute_amounts')
	amount_total = fields.Monetary(string="Total", store=True, compute='_compute_amounts', tracking=4)
	total_balance = fields.Monetary(string='Total Balance', store=True, compute="_compute_amounts")
	total_balance_gst = fields.Monetary(string='Total Balance GST', store=True, compute="_compute_amounts")
	total_cn = fields.Monetary(string='Total Credit Note',store=True, compute="_compute_amounts")
	total_dn = fields.Monetary(string='Total Debit Note',store=True, compute="_compute_amounts")
	net_sales = fields.Monetary(string='Net Sales',store=True, compute="_compute_amounts")
	net_gst = fields.Monetary(string='Net GST',store=True, compute="_compute_amounts")
	rounding_adjustment_amount = fields.Monetary(string="Adjustment", store=True, default=0.0,)
	est_delivery_date = fields.Datetime('Est Delivery Date')
	is_est_delivery_red = fields.Boolean('Is Est Delivery Date Red', compute="_compute_is_est_delivery_red")
	is_partner_have_child = fields.Boolean('Is Partner Have Child', compute="_compute_is_partner_have_child", store=True)
	referral_fee = fields.Float('Referral Fee', tracking=True)
	attention = fields.Char('Attention', tracking=True)
	phone_attention = fields.Char('Phone Attention', related="partner_id.phone", tracking=True)
	partners = fields.Many2many('res.partner', store=True)
	partners_domain = fields.Many2many('res.partner', compute="_compute_partners")
	xf_instruction_ids = fields.One2many('xf.instruction', 'sale_id')
	platform_ids = fields.One2many('xf.site.survey.platform', 'sale_id', string='Areas')
	led_concept = fields.Selection([
		("yes", "Yes"),
		("no", "No"),
	], string="LED Concept", tracking=True)
	estimate_total_plywood_needed = fields.Char(string="Estimate Total Plywood Needed (mm²)", tracking=True)
	delivery_address = fields.Char(tracking=True)
	is_address_same = fields.Boolean("Same as Jobsite Address", help="Would make the Delivery Address same as Jobsite Address", tracking=True)
	bypass_paid_invoice = fields.Boolean("Bypass Invoice must be fully paid", tracking=True)
	is_immediate_payment = fields.Boolean('Is Payment Term Immediate', compute="_compute_is_immediate_payment")
	laying_direction = fields.Char(string='Laying Direction', tracking=True)
	referrer_id = fields.Many2one('res.partner', 'Referrer', domain=lambda self: self._get_domain_referral(), tracking=True, compute="_compute_referral", store=True)
	screeding_date = fields.Datetime('Screeding Date', tracking=True)
	screeding_date_to = fields.Datetime('Screeding Date To', tracking=True)
	main_term_condition = fields.Html(
		string="Main Term and Condition", 
		compute="_compute_main_term_condition", 
		store=True, readonly=False, precompute=True)
	dismantle_date = fields.Datetime('Dismantle Date', tracking=True)
	dismantle_date_to = fields.Datetime('Dismantle Date To', tracking=True)
	reason_reject = fields.Text(string="Rejection Reason", tracking=True)
	so_state = fields.Selection([
		('draft', 'Draft'),
		('waiting_admin_approval', 'Waiting For Admin Approval'),
		('waiting_boss_approval', 'Waiting For Boss Approval'),
		('approve', 'Approve'),
		('reject', 'Reject'),
		('done', 'Done'),
	], default='draft', readonly=True, tracking=True)
	quotation_number = fields.Char('Quotation Number', tracking=True, store=True)
	trip_count = fields.Integer('Trip Count', compute="_compute_trip_ids", store=True)
	trip_ids = fields.One2many('stock.picking', 'sale_id', tracking=True)
	delivery_orders = fields.Many2many(
		'stock.picking',
		string='Deliveries',
		compute='_compute_delivery_orders',
		store=False,
	)

	user_id = fields.Many2one(
		comodel_name='res.users',
		string="Salesperson",
		compute='_compute_user_id',
		store=True, readonly=False, precompute=True, index=True,
		tracking=2,
		copy=True,
		domain=lambda self: self._get_domain_salesperson())
	reserve_state = fields.Selection(
		[
			("draft", "Draft"),
			("reserve", "Reserved"),
			("done", "Done"),
			("cancel", "Cancel"),
		], default='draft', tracking=True)
	
	active = fields.Boolean(default=True, tracking=True)
	is_lh_order = fields.Boolean('LH Order', tracking=True)
	lh_invoice_count = fields.Integer('Invoice Count (LH)', compute="_compute_lh_invoice_count", store=True)
	topup_tasks_count = fields.Integer('Top Up Task Count', compute="_compute_topup_tasks_count", store=True)
	is_reserve_order = fields.Boolean('Is Reserve Order', tracking=True)
	bypass_stock = fields.Boolean('Bypass Stock', tracking=True)
	bypass_reason = fields.Text('Bypass Reason', tracking=True)
	is_self_collect = fields.Boolean('Is Self Collect', tracking=True)
	is_main_so_number = fields.Boolean( string="Is Main SO Number", compute="_compute_is_main_so_number", store=False)
	other_user_ids = fields.Many2many('res.users', 'sale_salesperson_user_rel','salesperson_id','user_id', string="Main Salespersons", compute="_compute_other_salespersons", store=True, tracking=True)
	invoice_status = fields.Selection(
		selection=INVOICE_STATUS,
		string="Invoice Status",
		compute='_compute_invoice_status',
		store=True,
		copy=True,
		tracking=True)
	is_need_picking = fields.Boolean('Need Picking')
	warranty_ids = fields.One2many('sale.order','sale_warranty_id')
	sale_warranty_id = fields.Many2one('sale.order')
	warranty_count = fields.Integer('Warranty Count', compute="_compute_warranty_ids", store=True)
	delivery_note = fields.Char('')
	leveling_note = fields.Char('')
	screeding_note = fields.Char('')
	dismantle_note = fields.Char('')
	clear_rubbish_note = fields.Char('')
	installation_note = fields.Char('')
	survey_note = fields.Char('')
	locked = fields.Boolean(default=False, copy=False, help="Locked orders cannot be modified.", store=True, tracking=True)
	percentage_downpayment = fields.Float(
		string="Downpayment %",
		help="The percentage of amount to be invoiced in advance.")
	fixed_amount = fields.Monetary(
		string="Fixed Amount",
		help="The fixed amount to be invoiced in advance.")
	advance_payment_method = fields.Selection(
		selection=[
			('delivered', "Regular invoice"),
			('percentage', "Down payment (percentage)"),
			('fixed', "Down payment (fixed amount)"),
		],
		string="Type",
		default=False,
		help="A standard invoice is issued with all the order lines ready for invoicing,"
			"according to their invoicing policy (based on ordered or delivered quantity).")
	is_continue_next_time = fields.Boolean('Continue Next Time?', compute="_compute_is_continue_next_time", store=True)
	all_invoice_ids = fields.One2many(
		'account.move',
		'sale_id',
		string='All Invoices (including DN/CN)',
		domain=[('move_type', 'in', ['out_invoice', 'out_refund'])]
	)
	out_of_stock = fields.Boolean('Out Of Stock')
	is_bring_together = fields.Boolean('Bring Together', tracking=True, compute="_compute_is_bring_together", store=True)
	has_floor_plan = fields.Boolean(compute='_compute_has_floor_plan')
	has_internal_note = fields.Boolean(compute='_compute_has_internal_note')
	comment = fields.Text('Comment')
	planning_ids = fields.One2many('planning.slot','sale_id')
	planning_count = fields.Integer('Planning Count', compute="_compute_planning_count", store=True)
	is_partial_invoice = fields.Boolean(
		string='Partial Invoiced', 
		compute='_compute_is_partial_invoice', 
		store=True
	)
	is_to_invoice_overdue = fields.Boolean(
		string='To Invoice Overdue',
		compute='_compute_to_invoice_overdue',
		store=True
	)
	show_notes_red_dot = fields.Boolean(
		compute='_compute_show_notes_red_dot',
		store=False
	)
	is_booking_locked = fields.Boolean(string="Booking Locked", default=False, copy=False)
	missing_types = fields.Boolean('Missing Types', compute="_compute_missing_types", store=True)

	@api.depends('planning_ids')
	def _compute_missing_types(self):
		for rec in self:
			Planning = self.env['planning.slot'].sudo()
			have_schedules = Planning.search([('sale_id', '=', rec.id)])
			schedule_data = [
				('Delivery Date',      rec.delivery_date,      rec.delivery_date_to,      'delivery'),
				('Screeding Date',     rec.screeding_date,     rec.screeding_date_to,     'screeding'),
				('Leveling Date',      rec.leveling_date,      rec.leveling_date_to,      'leveling'),
				('Dismantle Date',     rec.dismantle_date,     rec.dismantle_date_to,     'dismantle'),
				('Installation Date',  rec.installation_date,  rec.installation_date_to,  'installation'),
				('Clear Rubbish Date', rec.clear_rubbish_date, rec.clear_rubbish_date_to, 'clear'),
			]
			existing_types = set(have_schedules.mapped('date_type'))
			filled_types   = {s[3] for s in schedule_data if s[1] or s[2]}
			missing_types  = filled_types - existing_types
			rec.missing_types = True if missing_types else False


	@api.depends('invoice_status', 'state', 'date_order')
	def _compute_to_invoice_overdue(self):
		
		if self.env.context.get('install_mode'):
			return
		
		config = self.env['xf.to.invoice.overdue'].search([
			('company_id', '=', self.env.company.id),
			('is_overdue_active', '=', True),
		], limit=1)

		if not config:
			for order in self:
				order.is_to_invoice_overdue = False
			return

		overdue_days = config.overdue_days

		for order in self:
			if (
				order.state == 'sale' and
				order.invoice_status == 'to invoice' and
				order.date_order
			):
				delta = (date.today() - order.date_order.date()).days
				order.is_to_invoice_overdue = delta >= overdue_days
			else:
				order.is_to_invoice_overdue = False

	@api.depends('amount_total', 'amount_to_invoice', 'invoice_status')
	def _compute_is_partial_invoice(self):
		for order in self:
			if order.invoice_status == 'to invoice' and 0 < order.amount_to_invoice < order.amount_total:
				order.is_partial_invoice = True
			else:
				order.is_partial_invoice = False

	has_soft_reservation = fields.Boolean(compute='_compute_has_soft_reservation', search='_search_has_soft_reservation')

	def _compute_has_soft_reservation(self):
		for order in self:
			reservations = self.env['xf.soft.reservation'].sudo().search_count([('order_id', '=', order.id)])
			order.has_soft_reservation = bool(reservations)

	def _search_has_soft_reservation(self, operator, value):
		reservations = self.env['xf.soft.reservation'].sudo().search([])
		order_ids = reservations.mapped('order_id.id')
		if (operator == '=' and value) or (operator == '!=' and not value):
			return [('id', 'in', order_ids)]
		else:
			return [('id', 'not in', order_ids)]
	
	@api.onchange('user_id')
	def onchange_update_salesperson(self):
		for rec in self:
			for plan in rec.planning_ids:
				plan._origin.write({'salesperson_id': rec.user_id.id})


	@api.depends('planning_ids')
	def _compute_planning_count(self):
		for order in self:
			planning_ids = order.planning_ids.filtered(lambda x: x.sale_id.id == order.id)
			order.planning_count = len(planning_ids)

	def action_mark_as_enough(self):
		self.ensure_one()
		self.out_of_stock = False
		for line in self.order_line:
			self.env.cr.execute("""
				UPDATE sale_order_line
				SET out_of_stock = %s 
				WHERE id = %s
			""", (False, line.id))
		message = f"This sales order is remark as enough stock"
		self.message_post(body=message)
		return {'type': 'ir.actions.client', 'tag': 'reload'}

	@api.onchange('survey_date')
	def onchange_survey_date(self):
		if self.survey_date and not self.survey_id:
			raise ValidationError("Please add survey first!")


	@api.depends('tasks_ids','tasks_ids.is_continue_next_time')
	def _compute_is_continue_next_time(self):
		for sale in self:
			if sale.tasks_ids:
				continue_tasks = sale.tasks_ids.filtered(lambda x: x.is_continue_next_time)
				if continue_tasks:
					sale.is_continue_next_time = True
				else:
					sale.is_continue_next_time = False
			else:
				sale.is_continue_next_time = False


	def get_downpayment_amount(self, fixed_amount, percentage_downpayment, subtotal, advance_payment_method):
		if advance_payment_method == 'percentage':
			return subtotal * percentage_downpayment / 100
		return fixed_amount



	@api.depends('livinghut_reference')
	def _compute_lh_invoice_count(self):
		for order in self:
			if order.livinghut_reference:
				if ',' in order.livinghut_reference:
					split_ref = order.livinghut_reference.split(',')
					count = len(split_ref)
					order.lh_invoice_count = count
				else:
					count = 1
					order.lh_invoice_count = count
			else:
				order.lh_invoice_count = 0

	def action_create_warranty_order(self):
		self.ensure_one()
		warranty = self.copy({'is_warranty_order': True, 'sale_warranty_id': self.id})
		for line in warranty.order_line:
			line.with_context(skip_tax_validation=True).write({'price_unit': 0})
		return


	def action_view_warranty_order(self):
		return {
			'name': 'Warranty Orders',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'domain': [('sale_warranty_id', '=', self.id)]
		}


	@api.depends('warranty_ids')
	def _compute_warranty_ids(self):
		for order in self:
			if order.warranty_ids:
				order.warranty_count = len(order.warranty_ids)
			else:
				order.warranty_count = 0

	def action_complete(self):
		self = self.with_context(skip_tax_validation=True)
		self.ensure_one()
		self.env.cr.execute("""
			UPDATE sale_order
			SET previous_state = %s 
			WHERE id = %s
		""", (self.state, self.id))
		self.env.cr.execute("""
			UPDATE sale_order
			SET state = %s 
			WHERE id = %s
		""", ('done', self.id))
		return

	def action_uncomplete(self):
		self.ensure_one()
		self.env.cr.execute("""
			UPDATE sale_order
			SET state = %s 
			WHERE id = %s
		""", (self.previous_state, self.id))
		self.env.cr.execute("""
			UPDATE sale_order
			SET previous_state = %s 
			WHERE id = %s
		""", (False, self.id))
		return


	@api.depends('user_id')
	def _compute_other_salespersons(self):
		for order in self:
			if order.user_id and order.other_user_ids:
				order.other_user_ids = order.user_id + order.other_user_ids
			elif order.user_id:
				order.other_user_ids = order.user_id
			else:
				order.other_user_ids = False

	@api.depends('name')
	def _compute_is_main_so_number(self):
		for rec in self:
			rec.is_main_so_number = bool(re.match(r"^SO-\d{6,}$", rec.name or ""))

	def action_open_quotations(self):
		# custom_domain = [('is_touch_up_order','=',False), ('is_repair_order','=',False), ('is_topup_order','=',False), ('is_other_order', '=', False), ('state','in',['draft','sent','cancel']), ('is_sponsor', '=', False), ('is_exchange_order', '=', False), ('is_reserve_order', '=', False), ('is_warranty_order', '=', False),]
		custom_domain = [('state','not in',['sale','done']),('active','in',[True, False])]
		reserve_domain = [('is_reserve_order','=',True),('state','not in',['done']),('active','in',[True, False])]
		custom_sales = self.env['sale.order'].sudo().search(custom_domain)
		custom_reserve = self.env['sale.order'].sudo().search(reserve_domain)
		ids = custom_sales + custom_reserve
		domain = [('id','in',ids.ids)]
		return {
			"name": "All Quotation",
			"type": "ir.actions.act_window",
			"view_mode": "tree,form",
			"domain": domain,
			"res_model": "sale.order",
			"context": {'search_default_my_quotation': 1, 'form_view_ref': 'xingfloor_custom.xf_view_order_form', 'tree_view_ref': 'sale.view_quotation_tree_with_onboarding'},
			"views": [
				[
					self.env.ref(
						"sale.view_quotation_tree_with_onboarding"
					).id,
					"list",
				],
				[
					self.env.ref(
						"xingfloor_custom.xf_view_order_form"
					).id,
					"form",
				],
			],
			"search_view_id": [self.env.ref("sale.sale_order_view_search_inherit_quotation").id],
			"target": "current",
		}

	def action_unreserve_order(self):
		self.ensure_one()
		self.action_cancel()
		self.action_draft()
		for pick in self.picking_ids:
			pick.action_cancel()
			pick.sudo().unlink()
		for task in self.tasks_ids:
			task.sudo().unlink()
		self.with_context(skip_tax_validation=True).write({'reserve_state': 'draft','is_reserve_order': False})
		return True


	def action_reserve_order(self):
		self.ensure_one()
		if not self.jobsite_address:
			raise ValidationError("Please fill in the jobsite address first!")
		self.with_context(skip_tax_validation=True).write({'reserve_state': 'reserve','is_reserve_order': True})
		self.action_confirm()
		return self._validation_soft_reservation(self)
		# return {
		# 	'type': 'ir.actions.act_window',
		# 	'res_model': 'sale.order',
		# 	'view_mode': 'form',
		# 	'res_id': self.id,  # reload this record
		# 	'view_id': self.env.ref('xingfloor_custom.xf_view_reserve_order_form1').id,
		# 	'context': dict(self.env.context, form_view_ref='xingfloor_custom.xf_view_reserve_order_form1'),
		# 	'target': 'current',
		# 	'replace_previous_action': True
		# }


	def action_confirm_reserve_order(self):
		self.ensure_one()
		self.write({'reserve_state': 'done', 'is_reserve_order': False})
		
		self.write({'state': 'draft'})
		
		for pick in self.picking_ids:
			pick.action_cancel()
			pick.sudo().unlink()
			
		self.action_confirm()
		
		if self.procurement_group_id:
			self.procurement_group_id.sudo().write({'name': self.name})
			
		return True
		# return {
		# 	'name': 'Sales Order',
		# 	'type': 'ir.actions.act_window',
		# 	'view_mode': 'tree,form',
		# 	'res_model': 'sale.order',
		# 	'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
		# 	'domain': [('id', '=', self.id)]
		# }
		
	@api.onchange('is_lh_order')
	def _onchange_is_lh_order(self):
		if self.is_lh_order:
			for line in self.order_line:
				line.tax_id = [(5, 0, 0)]

	@api.depends('topup_sale_id','is_topup_order','order_line.material_id')
	def _compute_topup_tasks_count(self):
		for order in self:
			if order.topup_sale_id and order.is_topup_order and order.order_line:
				materials = order.order_line.filtered(lambda x: x.material_id)
				task_ids = []
				for line in materials:
					task_ids.append(line.material_id.project_task_id.id)
				tasks = self.env['project.task'].sudo().search([('id','in',task_ids)])
				order.topup_tasks_count = len(tasks)
			else:
				order.topup_tasks_count = 0
	# @api.model
	# def _get_view(self, view_id=None, view_type='form', **options):
	# 	arch, view = super()._get_view(view_id, view_type, **options)
	# 	if view_type == "form":
	# 		# arch_tree = etree.fromstring(arch)
	# 		if (
	# 			self.env.user.has_group("xingfloor_custom.xf_group_salesperson_1")
	# 			or self.env.user.has_group("xingfloor_custom.xf_group_salesperson_2")
	# 		):
	# 			for node in arch.xpath("//form//field[not(ancestor::tree)]"):
	# 				node.set("readonly", "state == 'sale' and is_reserve_order == false")
	# 			for node in arch.xpath("//field[@name='order_line']"):
	# 				node.set("readonly", "state == 'sale'")

		# return arch, view

	def action_add_floor_plan(self):
		wiz = self.env['xf.add.floor.plan.wizard'].create({'sale_id': self.id})
		return {
			'type': 'ir.actions.act_window',
			'name': 'Add Floor Plan',
			'res_model': 'xf.add.floor.plan.wizard',
			'view_mode': 'form',
			'target': 'new',
			'res_id': wiz.id,
		}

	def _get_domain_salesperson(self):
		domain = [('xf_user_type_ids.type', '=', 'salesperson')]
		user = self.env.user
		user_type = user.xf_user_type_ids.mapped('type')
		if 'assistant' in user_type and user.supervisor_ids:
			spv_ids = user.supervisor_ids.ids
			ids = spv_ids + [user.id]
			domain = [('id','in',ids)]
		return domain

	def _get_trips(self, order):
		pickings = order.mapped('picking_ids')
		pickings = pickings.filtered(lambda x: x.state == 'done' and x.picking_type_code == 'outgoing')
		if order.exchange_order_ids:
			exchange_trip = order.exchange_order_ids.mapped('picking_ids')
			exchange_trip = exchange_trip.filtered(lambda x: x.state == 'done' and x.picking_type_code == 'outgoing')
			pickings += exchange_trip
		if order.repair_ids:
			repair_trip = order.repair_ids.mapped('picking_ids')
			repair_trip = repair_trip.filtered(lambda x: x.state == 'done' and x.picking_type_code == 'outgoing' and x.sale_id == order.id)
			pickings += repair_trip
		if order.other_ids:
			other_trip = order.other_ids.mapped('picking_ids')
			other_trip = other_trip.filtered(lambda x: x.state == 'done' and x.picking_type_code == 'outgoing' and x.sale_id == order.id)
			pickings += other_trip
		if order.touch_up_ids:
			touchup_trip = order.touch_up_ids.mapped('picking_ids')
			touchup_trip = touchup_trip.filtered(lambda x: x.state == 'done' and x.picking_type_code == 'outgoing')
			pickings += touchup_trip
		if order.top_up_ids:
			topup_trip = order.top_up_ids.mapped('picking_ids')
			topup_trip = topup_trip.filtered(lambda x: x.state == 'done' and x.picking_type_code == 'outgoing')
			pickings += topup_trip
		return pickings

	@api.depends(
		'exchange_order_ids.picking_ids.state',
		'repair_ids.picking_ids.state',
		'other_ids.picking_ids.state',
		'touch_up_ids.picking_ids.state',
		'top_up_ids.picking_ids.state',
		'picking_ids.state')
	def _compute_trip_ids(self):
		for order in self:
			pickings = self._get_trips(order)
			pickings = pickings.filtered(lambda x: x.state == 'done' and x.picking_type_code == 'outgoing')
			if pickings:
				order.trip_count = len(pickings)
			else:
				order.trip_count = 0

	def action_view_trip(self):
		pickings = self._get_trips(self)
		return {
			'name': 'Delivery Orders',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'stock.picking',
			'domain': [('id', 'in', pickings.ids), ('state','=','done')]
		}




	def _default_is_salesperson(self):
		current_user = self.env.user
		user_types = current_user.xf_user_type_ids.mapped('type')
		return 'salesperson' in user_types and 'admin' not in user_types

	def _default_is_accountant(self):
		is_accountant = self.env.user.has_group("account.group_account_manager")
		return is_accountant
	
	is_salesperson = fields.Boolean(default=_default_is_salesperson, compute='_compute_is_salesperson', store=False)
	is_accountant = fields.Boolean(default=_default_is_salesperson, compute='_compute_is_accountant', store=False)
	is_lumpsum = fields.Boolean("Lump Sum Order")
	
	
	def action_self_collect(self):
		lines = []
		for line in self.order_line:
			if line.product_id.detailed_type != 'service' and line.product_id:
				values = {
					'product_id': line.product_id.id,
					'product_uom_qty': line.product_uom_qty,
					'self_collect_qty': line.self_collect_qty if line.self_collect_qty > 0 else line.product_uom_qty,
					'product_uom': line.product_uom.id,
					'sale_line_id': line.id,
					'is_self_collect': line.is_self_collect
				}
				lines.append((0,0,values))
		selfcollect_wiz = self.env['xf.self.collect.wizard'].create({
			'sale_id': self.id,
			'xf_self_collect_line_wiz_ids': lines
		})

		return {
			'type': 'ir.actions.act_window',
			'name': 'Self Collect',
			'res_model': 'xf.self.collect.wizard',
			'view_mode': 'form',
			'target': 'new',
			'res_id': selfcollect_wiz.id,
		}

	@api.onchange('partner_id')
	def _onchange_partner_id_check_lock(self):
		if not self.partner_id:
			return

		if self.partner_id.is_company:
			partners_to_check = self.partner_id.child_ids | self.partner_id
			if self.partner_id.bypass_50days:
				return
		else:
			partners_to_check = self.partner_id
			if self.partner_id.parent_id and self.partner_id.parent_id.bypass_50days:
				return
		partners_to_check = partners_to_check.filtered(lambda p: not p.bypass_50days)

		if not partners_to_check:
			return

		overdue_invoices = self.env['account.move'].search([
			('partner_id', 'in', partners_to_check.ids),
			('move_type', '=', 'out_invoice'),
			('state', '=', 'posted'),
			('payment_state', 'in', ['not_paid', 'partial']),
			('invoice_date_due', '!=', False),
		])

		overdue_invoices = overdue_invoices.filtered(
			lambda i: (date.today() - i.invoice_date_due).days >= 50
		)

		if overdue_invoices:
			invoice_names = ', '.join(overdue_invoices.mapped('name'))
			raise ValidationError(
				f"⚠️ Partner '{self.partner_id.name}' cannot be selected because "
				f"they or their related contacts have unpaid invoice(s) overdue by more than 50 days.\n"
				f"Overdue Invoice(s): {invoice_names}"
			)

	@api.depends('user_id','user_id.partner_id','user_id.partner_id.commission_plan_id')
	def _compute_referral(self):
		for sale in self:
			if sale.user_id and sale.user_id.partner_id and sale.user_id.partner_id.commission_plan_id:
				sale.referrer_id = sale.user_id.partner_id
			else:
				sale.referrer_id = False

	@api.depends('partner_id')
	def _compute_main_term_condition(self):
		for order in self:
			order = order.with_company(order.company_id)
			if order.terms_type == 'html' and order.company_id.invoice_main_terms_html:
				order.main_term_condition = _('Main Terms & Conditions (HTML): %s', order.company_id.invoice_main_terms_html)
			elif not is_html_empty(order.company_id.invoice_main_terms_html):
				order.main_term_condition = order.with_context(lang=order.partner_id.lang).company_id.invoice_main_terms_html
			else:
				order.main_term_condition = False

	@api.depends_context('uid')
	@api.depends('create_uid', 'write_uid')
	def _compute_is_salesperson(self):
		current_user = self.env.user
		user_types = current_user.xf_user_type_ids.mapped('type')
		is_sales = 'salesperson' in user_types and 'admin' not in user_types
		
		for rec in self:
			rec.is_salesperson = is_sales

	@api.depends_context('uid')
	@api.depends('create_uid', 'write_uid')
	def _compute_is_accountant(self):
		is_accountant = self.env.user.has_group("account.group_account_manager")
		for rec in self:
			rec.is_accountant = is_accountant

	def _get_domain_referral(self):
		domain = [('grade_id', '!=', False)]
		salespersons = self.env['res.users'].sudo().search([])
		partners = []
		for user in salespersons:
			user_type = user.xf_user_type_ids.mapped('type')
			if user_type and 'salesperson' in user_type:
				partners.append(user.partner_id.id)

		if partners:
			domain = [('grade_id', '!=', False),('id','in',partners)]
		return domain

	@api.depends('payment_term_id')
	def _compute_is_immediate_payment(self):
		for record in self:
			default_immediate_payment = int(record.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_immediate_payment_term_id'))
			current_payment_term = record.payment_term_id.id
			if default_immediate_payment == current_payment_term:
				record.is_immediate_payment = True
			else:
				record.is_immediate_payment = False

	@api.onchange('is_same_as_installation_date', 'delivery_date', 'installation_date')
	def _onchange_is_same_as_installation_date(self):
		if self.is_same_as_installation_date and self.installation_date != self.delivery_date:
			# self.delivery_date = self.installation_date
			self.installation_date = self.delivery_date
			self.installation_date_to = self.delivery_date

	@api.onchange('is_address_same', 'jobsite_address', 'delivery_address')
	def _onchange_is_address_same(self):
		if self.is_address_same and self.delivery_address != self.jobsite_address:
			self.delivery_address = self.jobsite_address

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

	@api.depends('partner_id')
	def _compute_note(self):
		super()._compute_note()

		default_user = self.env['res.users'].sudo().search(
			[('default_sale_tnc', '!=', False), ('active', '=', True)],
			limit=1
		)

		for order in self:
			if not default_user:
				continue

			if order.company_id and order.company_id.id == 4:
				tnc = default_user.default_sale_tnc_lh
			else:
				tnc = default_user.default_sale_tnc

			if not tnc:
				continue

			if not order.note:
				order.note = tnc.note

			if not order.main_term_condition:
				order.with_context(skip_tax_validation=True).main_term_condition = tnc.main_term_condition

	def action_search_more_partner(self):
		# Ambil setting dari parameter
		param = self.env['ir.config_parameter'].sudo()
		raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
		restrict_to_own = raw_value.lower() in ['true', '1']

		childs = self.env['res.partner'].sudo().search([])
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
				'sale_id': self.id,
			}
			xf_select_partnerline_wiz_ids.append((0, 0, values))

		wiz = self.env['xf.select.partner.wizard'].sudo().create({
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


	@api.depends('order_line.price_subtotal', 'order_line.price_tax', 'order_line.price_total', 'order_line.product_uom_qty', 'order_line.product_uom_qty_alias')
	def _compute_amounts(self):
		"""Compute the total amounts of the SO."""
		for order in self:
			order = order.with_company(order.company_id)
			order_lines = order.order_line.filtered(lambda x: not x.display_type)

			if order.company_id.tax_calculation_rounding_method == 'round_globally':
				tax_results = order.env['account.tax']._compute_taxes([
					line._convert_to_tax_base_line_dict()
					for line in order_lines
				])
				totals = tax_results['totals']
				amount_untaxed = totals.get(order.currency_id, {}).get('amount_untaxed', 0.0)
				amount_tax = totals.get(order.currency_id, {}).get('amount_tax', 0.0)
			else:
				amount_untaxed = sum(order_lines.mapped('price_subtotal'))
				amount_tax = sum(order_lines.mapped('price_tax'))

			#custom calculation
			amount_total = amount_untaxed + amount_tax
			if self.env.context.get('lumpsump'):
				decimal_part, _ = math.modf(amount_total)
				decimal_part = round(decimal_part, 2)
				if decimal_part == 0:
					pass
				elif decimal_part >= 0.5:
					amount_untaxed += (1 - decimal_part)
				else:
					amount_untaxed -= decimal_part

			order.amount_untaxed = amount_untaxed
			order.amount_tax = amount_tax
			order.amount_total = order.amount_untaxed + order.amount_tax

	def _compute_floor_plan_image_ids(self):
		for order in self:
			order.floor_plan_image_ids = order.survey_id.floor_plan_image_ids
	
	@api.depends('delivery_date')
	def _compute_is_delivery_red(self):
		for order in self:
			order.is_delivery_red = False
			if order.delivery_date:
				default_max_delivery = int(order.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries'))
				schedule_config = order.env['xf.schedule.configuration'].sudo().search([('date', '=', order.delivery_date)], limit=1)
				max_delivery_limit = schedule_config.do_number_of_task if schedule_config else default_max_delivery
				start_of_day = datetime.combine(order.delivery_date, datetime.min.time())
				end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
				sale_orders = order.env['sale.order'].sudo().search_count([
					('delivery_date', '>=', start_of_day),
					('delivery_date', '<=', end_of_day),
					('state', '!=', 'cancel'),
				])
				if sale_orders > max_delivery_limit:
					order.is_delivery_red = True
					
	# @api.depends('est_delivery_date')
	# def _compute_is_est_delivery_red(self):
	# 	for order in self:
	# 		order.is_est_delivery_red = False
	# 		if order.est_delivery_date:
	# 			default_max_delivery = int(order.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries'))
	# 			schedule_config = order.env['xf.schedule.configuration'].sudo().search([('date', '=', order.est_delivery_date)], limit=1)
	# 			max_delivery_limit = schedule_config.do_number_of_task if schedule_config else default_max_delivery
	# 			start_of_day = datetime.combine(order.est_delivery_date, datetime.min.time())
	# 			end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
	# 			sale_orders = order.env['sale.order'].sudo().search_count([
	# 				('delivery_date', '>=', start_of_day),
	# 				('delivery_date', '<=', end_of_day),
	# 				('state', '!=', 'cancel'),
	# 			])
	# 			if sale_orders > max_delivery_limit:
	# 				order.is_est_delivery_red = True

	@api.depends('installation_date')
	def _compute_is_installation_red(self):
		for order in self:
			order.is_installation_red = False
			if order.installation_date:
				default_max_installation = int(order.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_installations'))
				schedule_config = order.env['xf.schedule.configuration'].sudo().search([('date', '=', order.installation_date)], limit=1)
				max_installation_limit = schedule_config.do_number_of_task if schedule_config else default_max_installation
				start_of_day = datetime.combine(order.installation_date, datetime.min.time())
				end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
				sale_orders = order.env['sale.order'].sudo().search_count([
					('installation_date', '>=', start_of_day),
					('installation_date', '<=', end_of_day),
					('state', '!=', 'cancel'),
				])
				if sale_orders > max_installation_limit:
					order.is_installation_red = True
					
	@api.depends(
		'delivery_status', 'tasks_ids', 'tasks_ids.state',
		'touch_up_ids', 'touch_up_ids.tasks_ids', 'touch_up_ids.tasks_ids.state', 'touch_up_ids.delivery_status',
		'exchange_order_ids', 'exchange_order_ids.tasks_ids', 'exchange_order_ids.tasks_ids.state', 'exchange_order_ids.delivery_status',
		'repair_ids', 'repair_ids.tasks_ids', 'repair_ids.tasks_ids.state', 'repair_ids.delivery_status',
		'top_up_ids', 'top_up_ids.tasks_ids', 'top_up_ids.tasks_ids.state', 'top_up_ids.delivery_status',
	)
	def _compute_installation_delivery_state(self):
		for order in self:
			is_tasks_done = all(task.state == '1_done' for task in order.tasks_ids)
			related_orders = order.touch_up_ids + order.exchange_order_ids + order.repair_ids + order.top_up_ids
			are_related_orders_completed = all(rel_order.delivery_status == 'full' and all(task.state == '1_done' for task in rel_order.tasks_ids) for rel_order in related_orders)

			if order.delivery_status == 'full' and is_tasks_done and are_related_orders_completed:
				order.installation_delivery_state = 'completed'
			elif not order.delivery_status:
				order.installation_delivery_state = 'notconfirmed'
			else:
				order.installation_delivery_state = 'ongoing'
			
	@api.depends('team_id', 'team_id.is_sponsor')
	def _compute_is_sponsor(self):
		for order in self:
			order.is_sponsor = True if order.team_id.is_sponsor else False

	@api.depends('is_topup_order','is_touch_up_order','is_repair_order','exchange_order_id','exchange_order_ids','team_id','team_id.is_sponsor')
	def _compute_journal_id(self):
		self.journal_id = False
		journal_id = False
		# journal_id = self.env['account.journal'].sudo().search([('company_id','=',self.env.company.id),('type','=','sale'),('code','=','INV')], limit=1) or False
		company = self.env.company
		for order in self:
			if order.exchange_order_id or order.exchange_order_ids or order.is_exchange_order:
				# journal_id = company.xf_exchange_journal_id
				journal_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_exchange_journal_id'))
			elif order.is_touch_up_order:
				# journal_id = company.xf_touchup_journal_id
				journal_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_journal_id'))
			elif order.is_repair_order:
				# journal_id = company.xf_repair_journal_id
				journal_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_journal_id'))
			elif order.is_topup_order:
				# journal_id = company.xf_topup_journal_id
				journal_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_topup_journal_id'))
			elif order.is_sponsor:
				# journal_id = company.xf_sponsor_journal_id
				journal_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sponsor_journal_id'))
			else:
				journal_id = False
				
			if journal_id > 0:
				order.journal_id = journal_id
			else:
				order.journal_id = False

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

	@api.depends('partner_id', 'user_id')
	def _compute_team_id(self):
		cached_teams = {}
		for order in self:
			default_team_id = self.env.context.get('default_team_id', False) or order.partner_id.team_id.id or order.team_id.id
			user_id = order.user_id.id
			company_id = order.company_id.id
			key = (default_team_id, user_id, company_id)
			if key not in cached_teams:
				cached_teams[key] = self.env['crm.team'].with_context(
					default_team_id=default_team_id,
				)._get_default_team_id(
					user_id=user_id,
					domain=self.env['crm.team']._check_company_domain(company_id),
				)

			#Xingfloor modification
			if order.is_sponsor:
				default_sponsor_team_id = self.env['crm.team'].search([('company_id','=',self.env.company.id),('is_sponsor','=',True)], limit=1)
				if default_sponsor_team_id:
					cached_teams[key] = default_sponsor_team_id
			if not order.is_sponsor:
				team = self.env['crm.team'].sudo().search([('is_default','=',True)],limit=1)
				if team:
					cached_teams[key] = team.id
			order.team_id = cached_teams[key]

	@api.depends('order_line.margin', 'amount_untaxed','is_rebate','rebate_amount')
	def _compute_deducted_margin(self):
		#This function is copied from default and add some condition to compute deducted margin
		if not all(self._ids):
			for order in self:
				margin = sum(order.order_line.mapped('margin'))
				deducted_margin = margin
				if order.is_rebate and order.rebate_amount != 0:
					deducted_margin = margin - order.rebate_amount
				order.deducted_margin = deducted_margin
		else:
			grouped_order_lines_data = self.env['sale.order.line']._read_group(
				[
					('order_id', 'in', self.ids),
				], ['order_id'], ['margin:sum'])
			mapped_data = {order.id: margin for order, margin in grouped_order_lines_data}
			for order in self:
				margin = mapped_data.get(order.id, 0.0)
				deducted_margin = margin
				if order.is_rebate and order.rebate_amount != 0:
					deducted_margin = margin - order.rebate_amount
				order.deducted_margin = deducted_margin

	@api.depends_context('lang')
	@api.depends('order_line.tax_id', 'order_line.price_unit', 'amount_total', 'amount_untaxed', 'currency_id')
	def _compute_tax_totals(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		for order in self:
			if user_type and 'touch_up' in user_type:
				tax_totals = {
					'amount_total': 0.0,
					'amount_untaxed': 0.0,
					'groups_by_subtotal': {},
					'subtotals': [],
					'subtotals_order': [],
					'display_tax_base': False,
				}
				order.tax_totals = tax_totals
			else:
				super(SaleOrder, self)._compute_tax_totals()
				if 'amount_total' in order.tax_totals:
					order.tax_totals['amount_untaxed'] = order.amount_untaxed
					order.tax_totals['formatted_amount_untaxed'] = formatLang(self.env, order.tax_totals['amount_untaxed'],
															  currency_obj=order.currency_id or order.company_id.currency_id),
				else:
					pass

			if order.tax_totals:
				groups = order.tax_totals.get('groups_by_subtotal', {})
				for subtotal, items in groups.items():
					for item in items:
						# Example: change TAX 9% → Tax
						if item.get('tax_group_name') and 'TAX' in item.get('tax_group_name'):
							tax_group_name = item.get('tax_group_name')
							tax_group_name = tax_group_name.replace('TAX','GST')
							item['tax_group_name'] = tax_group_name

				# reassign modified dict
				order.tax_totals['groups_by_subtotal'] = groups


	@api.model
	def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
		context = self.env.context
		user = self.env.user
		user_type = self.env.user.xf_user_type_ids.mapped('type')
	
		if 'touch_up' in user_type:
			fields_to_fetch = ['name','create_date','partner_id','user_id','activity_ids','company_id']
		else:
			fields_to_fetch = list(specification.keys())

		records = self.search_fetch(domain, fields_to_fetch, offset=offset, limit=limit, order=order)
		values_records = records.web_read({field: specification.get(field) for field in fields_to_fetch})
		if records and len(records) == 1:
			if user_type and 'touch_up' in user_type:
				self.env.cr.execute("""
					UPDATE sale_order
					SET is_touch_up_user = %s 
					WHERE id = %s
				""", (True, records.id))
				# records.is_touch_up_user = True
			else:
				self.env.cr.execute("""
					UPDATE sale_order
					SET is_touch_up_user = %s 
					WHERE id = %s
				""", (False, records.id))
				# records.is_touch_up_user = False

		return self._format_web_search_read_results(domain, values_records, offset, limit, count_limit)

	@api.model
	def read(self, fields=None, load='_classic_read'):
		self = self.with_context(read_orders=True)
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if user_type and 'touch_up' in user_type and fields:
			fields = [field for field in fields if field not in ['amount_untaxed','rebate_amount','margin']]

		records = super(SaleOrder, self).read(fields, load)
		return records

	# @api.depends('partner_id',)
	# def _compute_rebate_percentage(self):
	# 	for sale in self:
	# 		if sale.partner_id:
	# 			sale.rebate_percentage = sale.partner_id.rebate_percentage

	@api.onchange('partner_id', 'is_rebate')
	def onchange_partner_rebate(self):
		for sale in self:
			if sale.partner_id and sale.partner_id.rebate_percentage > 0:
				sale.is_rebate = True
				sale.rebate_percentage = sale.partner_id.rebate_percentage
			else:
				sale.is_rebate = False
				sale.rebate_percentage = 0.0

	# @api.onchange('rebate_percentage')
	# def onchange_check_rebate_permission(self):
	# 	for sale in self:
	# 		if sale.rebate_percentage and not self.env.user.has_group("xingfloor_custom.xf_group_cost_view_so_line"):
	# 			raise ValidationError("Sorry, you are not allowed to edit rebate percentage")


			# return {'domain': {'partner_id': self._get_partner_domain()}}

	@api.depends('amount_untaxed','is_rebate','rebate_percentage')
	def _compute_rebate_amount(self):
		for sale in self:
			if sale.is_rebate and sale.rebate_percentage > 0 and sale.amount_untaxed:
				rebate_amount = sale.rebate_percentage * sale.amount_untaxed
				sale.rebate_amount = rebate_amount
			else:
				sale.rebate_amount = 0
	
	def _get_default_installer(self):
		installer_ids = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_installer_user_id'))
		if installer_ids:
			return self.env['res.users'].sudo().browse(installer_ids)
		return False
	
	def _get_default_driver(self):
		driver_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_driver_user_id'))  # Get the default driver id from config
		if driver_id:
			return self.env['res.users'].sudo().browse(driver_id)  # Return the user record for the default driver
		return False
	
	def _get_default_helpers(self):
		param_value = self.env['ir.config_parameter'].sudo().get_param(
			'xingfloor_custom.xf_get_default_helper_user_ids', ''
		)
		if param_value:
			user_ids = [int(uid) for uid in param_value.split(',') if uid.strip().isdigit()]
			return [(6, 0, user_ids)]
		return False

	@api.depends('team_id', 'partner_id')
	def _compute_partners(self):
		for sale in self:
			if not sale.team_id:
				sale.partners = self.env['res.partner']
				continue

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
					partners = self.env['res.partner'].browse(partner_ids)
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
					partners = self.env['res.partner'].browse(partner_ids)
				else:
					# Admin user → ambil semua parent & individual tanpa filter salesperson
					partners = self.env['res.partner'].sudo().search([
						'|',
						('parent_id', '=', False),
						('company_type', '=', 'company'),
						('approval_state', 'in', ['approved', False]),
					])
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
					partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.ids + supervisor_contacts))
					partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
				elif user_type and 'salesperson' in user_type:
					# Filter ketika user salesperson tapi restrict off, gabungan dari kode kamu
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

			sale.partners_domain = partners





	@api.model
	def _get_partner_domain(self):

		user_type = []
		user = self.env.user
		for type in user.xf_user_type_ids:
			user_type.append(type.type)

		# user_type = self.env.user.xf_user_type_ids.mapped('type')
		domain = [('parent_id', '=', False)]
		if user_type and 'salesperson' in user_type:
			partner = self.env['res.partner']

			child_ids = self.env['res.partner'].sudo().search([
				('has_salesperson', '=', True),
				('salesperson_ids', 'in', [self.env.user.id])
			])
			parent_ids = child_ids.mapped('parent_id.id')
			parents = self.env['res.partner'].sudo().search([
				('salesperson_ids', '=', False),
				('company_type', '=', 'person')
			])
			partner_list = list(set(parent_ids + parents.ids + child_ids.ids))
			domain = [('id', 'in', partner_list)]
		
		return domain


	@api.model
	def _get_partner_invoice_domain(self):
		domain = [('type','=','invoice')]
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if user_type and 'admin' in user_type:
			domain = [('type','=','invoice')]
		elif user_type and 'salesperson' in user_type:
			domain = [
				'|', '|',
				('salesperson_ids', 'in', [self.env.user.id]),
				('company_type', '=', 'company'),
				('salesperson_ids', '=', False),
				('type','=','invoice')
			]
		return domain

	@api.model
	def _get_partner_shipping_domain(self):
		domain = [('type','=','delivery')]
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if user_type and 'admin' in user_type:
			domain = [('type','=','delivery')]
		elif 'salesperson' in user_type:
			domain = [
				'|', '|',
				('salesperson_ids', 'in', [self.env.user.id]),
				('company_type', '=', 'company'),
				('salesperson_ids', '=', False),
				('type','=','delivery')
			]
		return domain
		
	@api.depends('state', 'is_booking_locked')
	def _compute_show_reschedule_button(self):
		for record in self:
			if not record.is_booking_locked and record.state in ['cancel', 'draft']:
				record.show_reschedule_button = False
				continue

			user_roles = self.env.user.xf_user_type_ids.mapped('type')

			if record.state == 'draft':
				pre_roles = self.env.company.xf_pre_confirm_user_type_ids.mapped('type')
				record.show_reschedule_button = any(role in pre_roles for role in user_roles)
			
			elif record.state in ['sale', 'done']:
				post_roles = self.env.company.xf_post_confirm_user_type_ids.mapped('type')
				record.show_reschedule_button = any(role in post_roles for role in user_roles)
			
			else:
				record.show_reschedule_button = False
	
	is_exchange_order = fields.Boolean('Is Exchange Order', tracking=True)
	exchange_reason = fields.Text('Exchange Order Reason', tracking=True)
	exchange_order_ids = fields.One2many('sale.order','exchange_sale_id')
	exchange_order_count = fields.Integer('Exchange Order Count', compute="_compute_exchange_order_count", store=True)
	exchange_sale_id = fields.Many2one('sale.order', 'Sale Order Ref (Exchange Order)')

	move_line_check = fields.Boolean('Stock Move Line Check')
	livinghut_reference = fields.Char('Living Hut ID')
	livinghut_synced = fields.Boolean('Synced to LH')
	# has_salesperson = fields.Boolean('This contact has a salesperson', compute="_compute_partner_has_salesperson", store=True)

	# @api.depends('partner_id','partner_id.has_salesperson','partner_invoice_id','partner_invoice_id.has_salesperson','partner_shipping_id','partner_shipping_id.has_salesperson')
	# def _compute_partner_has_salesperson(self):
	# 	for order in self:
	# 		if (order.partner_id and order.partner_id.has_salesperson) or (order.partner_invoice_id and order.partner_invoice_id.has_salesperson) or (order.partner_shipping_id and order.partner_shipping_id.has_salesperson):
	# 			order.has_salesperson = True
	# 		else:
	# 			order.has_salesperson = False

	def action_update_lh_invoices(self):
		lh_orders = self.filtered(lambda x: x.livinghut_reference)
		if not lh_orders:
			raise ValidationError("Sorry, the transaction don't have Living Hut ID. Please check with your administrator.")

		context = dict(self._context or {})
		for record in lh_orders:
			if record.order_line:
				company = record.company_id
				base_url = company.xf_url_data
				db_name = company.xf_database_name
				username = company.xf_username_key
				password = company.xf_password_key
				analytic_account_id = record.order_line[0].analytic_account_id
				dest_company_id = analytic_account_id.dest_company_id
				dest_company_id = dest_company_id.sudo()

				if not base_url or not db_name or not username or not password:
					return {'status': 500, 'message': f'<br/><strong>{record.name}</strong> : Please configure your company Server URL!'}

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
						'account.move', 'search_read', [[['id', '=', int(record.livinghut_reference)]]], {'fields': ['id', 'name','state','line_ids'], 'limit': 1})
					if syncMove:
						nameMove = syncMove[0]['name']
						if syncMove[0]['state'] == 'posted':
							posted_before = True
							_ = models.execute_kw(db_name, uid, password, 'account.move', 'button_draft', [[syncMove[0]['id']]])
							# _ = models.execute_kw(db_name, uid, password, 'account.move', 'button_cancel', [[syncMove[0]['id']]])

						# _ = models.execute_kw(db_name, uid, password, 'account.move', 'unlink', [syncMove[0]['id']], {})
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
						for line in record.order_line:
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

							vals = {
								'product_id' : syncProduct[0]['id'] if product else False,
								'name': line.name,
								'quantity': line.product_uom_qty,
								'price_unit': line.price_unit,
								'company_id': dest_company_id.id,
								'installation_group_id': line.installation_group_id.id,
								'supply_install_id': line.supply_install_id.id,
								'area': line.area,
								'tax_ids': False,
								'move_id': syncMove[0]['id'],
								'partner_id': syncPartner[0]['id'] if syncPartner != False else False,
							}
							invoice_line.append((0,0,vals))

						today = fields.Date.today()
						_ = models.execute_kw(
							db_name, uid, password,
							'account.move', 'write',
							[[syncMove[0]['id']], {
								'invoice_date': today,
								'invoice_date_due': today,
								'company_id' : dest_company_id.id,
								'partner_id': syncPartner[0]['id'] if syncPartner != False else False,
								'move_type': 'out_invoice',
								'issync_from_xingfloor': True,
								'xingfloor_reference': record.id,
								'journal_id': dest_company_id.xf_receivable_journal_id.id if dest_company_id.xf_receivable_journal_id else False,
								'invoice_line_ids': False,
								'ref': record.name,
								'date': today,
								'invoice_payment_term_id': record.payment_term_id.id,
								'attention': record.attention,
								'phone_attention': record.phone_attention,
								'jobsite_address': record.jobsite_address,
								'delivery_address': record.delivery_address,
								'is_floor_uneven': record.is_floor_uneven,
							}]
						)
						_ = models.execute_kw(
							db_name, uid, password,
							'account.move', 'write',
							[[syncMove[0]['id']], {
								'invoice_line_ids': invoice_line,
							}]
						)

						syncMove = models.execute_kw(db_name, uid, password,
							'account.move', 'search_read', [[['id', '=', int(record.livinghut_reference)]]], {'fields': ['id', 'name','state','line_ids'], 'limit': 1})
						line_ids = syncMove[0]['line_ids']
						xf_inv_source_account_id = dest_company_id.xf_inv_source_account_id
						xf_xtf_receivable_acc_id = dest_company_id.xf_xtf_receivable_acc_id
						if xf_inv_source_account_id and xf_xtf_receivable_acc_id:
							syncLines = models.execute_kw(db_name, uid, password,
									'account.move.line', 'search_read', [[['id', 'in', line_ids]]], {'fields': ['id','account_id']})
							

							if syncLines:
								xf_inv_source_account_id = xf_inv_source_account_id.sudo()
								xf_xtf_receivable_acc_id = xf_xtf_receivable_acc_id.sudo()
								for aml in syncLines:
									if aml['account_id'][0] == xf_inv_source_account_id.id:
										models.execute_kw(
											db_name, uid, password,
											'account.move.line', 'write',
											[[aml['id']], {
												'account_id': xf_xtf_receivable_acc_id.id
											}]
										)

							syncInvoiceID = int(syncMove[0]['id'])
							record.sudo().write({
								'livinghut_synced' : True,
								'livinghut_reference' : syncInvoiceID
							})

							if posted_before:
								models.execute_kw(db_name, uid, password, 'account.move', 'action_post', [syncMove[0]['id']], {})

							today = datetime.now() + relativedelta(hours=7)
							today = today.strftime("%d-%m-%Y %H:%M:%S")
							body = f"The invoice has been updated to {dest_company_id.name} : {base_url} (ID: {syncMove[0]['id']}) on {today}"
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
						if syncMove[0]['name'] != nameMove:
							_ = models.execute_kw(
								db_name, uid, password,
								'account.move', 'write',
								[[syncMove[0]['id']], {
									'name': nameMove,
								}]
							)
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

	def action_view_lh_invoices(self):
		self.ensure_one()
		analytic_account_id = self.order_line[0].analytic_account_id
		dest_company_id = analytic_account_id.dest_company_id
		dest_company_id.sudo()
		invoice_ids = []

		if self.livinghut_reference:
			if ',' in self.livinghut_reference:
				invoice_ids = [int(x.strip()) for x in self.livinghut_reference.split(',') if x.strip()]
			else:
				invoice_ids.append(int(self.livinghut_reference))


		if not invoice_ids:
			raise UserError("No related invoices found for this order.")

		context = {'allowed_company_ids': [dest_company_id.id], 'invoice_ids': invoice_ids, 'domain': invoice_ids}

		invoices = self.env['account.move'].sudo().search([('id','in',invoice_ids),('company_id','=',dest_company_id.id)])
		action = self.env.ref('account.action_move_out_invoice_type').id
		action_id = self.env['ir.actions.actions'].browse(action)
		menu_id = self.env.ref('account.menu_action_move_out_invoice_type').id
		base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
		# action_id['domain'] = [('id','in',invoice_ids)]
		if not base_url:
			raise ValidationError("Base URL not found!")
		if base_url.endswith('/'):
			base_url = base_url[:-1]
		if len(invoice_ids) == 1:
			invoice_id = invoice_ids[0]
			url_form_link = f"{base_url}/web?#action={action_id.id}&model=account.move&view_type=form&cids={dest_company_id.id}&menu_id={menu_id}&id={invoice_id}"
			return {
				'name': 'Invoices',
				'res_model': 'ir.actions.act_url',
				'type': 'ir.actions.act_url',
				'url': url_form_link,
				'context': context,
				'target': 'new',
			}
		else:
			ids_str = ",".join(map(str, invoice_ids))
			url_list_link = f"{base_url}/web?#action={action_id.id}&model=account.move&view_type=list&cids={dest_company_id.id}&menu_id={menu_id}&invoice_ids={invoice_ids}"

			return {
				'name': 'Invoices',
				'res_model': 'ir.actions.act_url',
				'type': 'ir.actions.act_url',
				'url': url_list_link,
				'context': context,
				'domain': [('id','in',invoice_ids)],
				'target': 'new',
			}



	def create_lh_invoices(self):
		lh_orders = self.filtered(lambda x: x.is_lh_order)
		if not lh_orders:
			raise ValidationError("Sorry, the transaction is not LH Order.")

		# synced_bills = self.filtered(lambda x: x.livinghut_reference)
		# if synced_bills:
		# 	raise ValidationError("Sorry, the transaction has been sync to living hut. Please use update button.")

		context = dict(self._context or {})
		for record in lh_orders:
			down_payment_section_added = False
			if record.order_line:
				company = record.company_id
				base_url = company.xf_url_data
				db_name = company.xf_database_name
				username = company.xf_username_key
				password = company.xf_password_key
				analytic_account_id = record.order_line[0].analytic_account_id
				dest_company_id = analytic_account_id.dest_company_id

				if not base_url or not db_name or not username or not password:
					return {'status': 500, 'message': f'<br/><strong>{record.name}</strong> : Please configure your company Server URL!'}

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
					for line in record.order_line:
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
						if not line.display_type:
							syncProduct = line.product_id
							syncProduct = models.execute_kw(db_name, uid, password,
							'product.product', 'search_read', [[['id', '=', syncProduct.id]]], {'fields': ['id', 'name'], 'limit': 1})

						if not syncProduct and not line.display_type:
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

						syncSection = line.name
						display_type = 'product'
						if line.display_type == 'line_section':
							display_type = 'line_section'
						elif line.display_type == 'line_note':
							display_type = 'line_note'
						else:
							display_type = 'product'
						
						if context.get('lh_downpayment'):
							if not line.is_downpayment:
								invoice_line.append({
									'product_id' : syncProduct[0]['id'] if syncProduct else False,
									'name': line.name,
									'quantity': 0,
									'item_qty': line.product_uom_qty,
									'item_price_unit': line.price_unit,
									'price_unit': line.price_unit,
									'company_id': dest_company_id.id if dest_company_id else False,
									'installation_group_id': line.installation_group_id.id if line.installation_group_id else False,
									'supply_install_id': line.supply_install_id.id,
									'area': line.area,
									'tax_ids': False,
									'display_type': display_type,
									'optional_from_popover': bool(line.optional_from_popover),
									'xingfloor_so_line_id': line.id,
								})
							else:
								invoice_line.append({
									'product_id' : syncProduct[0]['id'] if syncProduct else False,
									'name': line.name,
									'quantity': 1,
									'price_unit': line.price_unit,
									'company_id': dest_company_id.id if dest_company_id else False,
									'installation_group_id': line.installation_group_id.id if line.installation_group_id else False,
									'supply_install_id': line.supply_install_id.id,
									'area': line.area,
									'tax_ids': False,
									'display_type': display_type,
									'is_downpayment': line.is_downpayment,
									'optional_from_popover': bool(line.optional_from_popover),
									'xingfloor_so_line_id': line.id,
								})
						elif context.get('lh_fully_downpayment'):
							if not line.is_downpayment:
								invoice_line.append({
									'product_id' : syncProduct[0]['id'] if syncProduct else False,
									'name': line.name,
									'quantity': line.product_uom_qty,
									'item_qty': line.product_uom_qty,
									'item_price_unit': line.price_unit,
									'price_unit': line.price_unit,
									'company_id': dest_company_id.id if dest_company_id else False,
									'installation_group_id': line.installation_group_id.id if line.installation_group_id else False,
									'supply_install_id': line.supply_install_id.id,
									'area': line.area,
									'tax_ids': False,
									'display_type': display_type,
									'optional_from_popover': bool(line.optional_from_popover),
									'xingfloor_so_line_id': line.id,
								})
								line.write({'qty_invoiced': line.product_uom_qty,'qty_to_invoice': 0})
							else:
								invoice_line.append({
									'product_id' : syncProduct[0]['id'] if syncProduct else False,
									'name': line.name,
									'quantity': -1,
									'price_unit': line.price_unit,
									'company_id': dest_company_id.id if dest_company_id else False,
									'installation_group_id': line.installation_group_id.id if line.installation_group_id else False,
									'supply_install_id': line.supply_install_id.id,
									'area': line.area,
									'tax_ids': False,
									'display_type': display_type,
									'is_downpayment': line.is_downpayment,
									'optional_from_popover': bool(line.optional_from_popover),
									'xingfloor_so_line_id': line.id,
								})
						else:
							invoice_line.append({
								'product_id' : syncProduct[0]['id'] if syncProduct else False,
								'name': line.name,
								'quantity': line.product_uom_qty,
								'price_unit': line.price_unit,
								'company_id': dest_company_id.id if dest_company_id else False,
								'installation_group_id': line.installation_group_id.id if line.installation_group_id else False,
								'supply_install_id': line.supply_install_id.id,
								'area': line.area,
								'tax_ids': False,
								'display_type': display_type,
								'optional_from_popover': bool(line.optional_from_popover),
								'xingfloor_so_line_id': line.id,
							})
							line.write({'qty_invoiced': line.product_uom_qty,'qty_to_invoice': 0})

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
						})

					today = fields.Date.today()
					amount = 0
					fixed_amount = 0
					advance_payment_method = 'delivered'
					if context.get('advance_payment_method'):
						advance_payment_method = context.get('advance_payment_method')
					if context.get('amount'):
						amount = context.get('amount')
					if context.get('fixed_amount'):
						fixed_amount = context.get('fixed_amount')

					syncRecord = models.execute_kw(db_name, uid, password, 'account.move', 'create', [{
						'invoice_date': today,
						'invoice_date_due': today,
						'company_id' : dest_company_id.id,
						'partner_id': syncPartner[0]['id'] if syncPartner != False else False,
						'move_type': 'out_invoice',
						'issync_from_xingfloor': True,
						'xingfloor_reference': record.id,
						'journal_id': dest_company_id.xf_receivable_journal_id.id if dest_company_id.xf_receivable_journal_id else False,
						'invoice_line_ids': [(0, 0, line) for line in invoice_line],
						'ref': record.name,
						'date': today,
						'invoice_payment_term_id': record.payment_term_id.id,
						'attention': record.attention,
						'phone_attention': record.phone_attention,
						'jobsite_address': record.jobsite_address,
						'delivery_address': record.delivery_address,
						'is_floor_uneven': record.is_floor_uneven,
						'invoice_user_id': record.user_id.id,
						'advance_payment_method': advance_payment_method,
						'percentage_downpayment': amount,
						'fixed_amount': fixed_amount,
						'narration': record.internal_note_display,
					}])

					syncRecord = models.execute_kw(db_name, uid, password,
							'account.move', 'search_read', [[['id', '=', syncRecord]]], {'fields': ['id','journal_id','line_ids'], 'limit': 1})

					line_ids = syncRecord[0]['line_ids']
					xf_inv_source_account_id = dest_company_id.xf_inv_source_account_id
					xf_xtf_receivable_acc_id = dest_company_id.xf_xtf_receivable_acc_id
					if xf_inv_source_account_id and xf_xtf_receivable_acc_id:
						syncLines = models.execute_kw(db_name, uid, password,
								'account.move.line', 'search_read', [[['id', 'in', line_ids]]], {'fields': ['id','account_id']})
						
						if syncLines:
							xf_inv_source_account_id = xf_inv_source_account_id.sudo()
							xf_xtf_receivable_acc_id = xf_xtf_receivable_acc_id.sudo()
							for aml in syncLines:
								if aml['account_id']:
									if aml['account_id'][0] == xf_inv_source_account_id.id:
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
					if record.livinghut_reference:
						syncInvoiceID = f"{record.livinghut_reference},{int(syncRecord[0]['id'])}"
					record.sudo().with_context(is_sync=True).write({
						'livinghut_synced' : True,
						'livinghut_reference' : syncInvoiceID,
						'lh_invoice_count': record.lh_invoice_count + 1
					})
					today = datetime.now() + relativedelta(hours=7)
					today = today.strftime("%d-%m-%Y %H:%M:%S")
					body = f"The invoice has been synchronized to {dest_company_id.name} : {base_url} (ID: {syncRecord[0]['id']}) on {today}"
					record.sudo().with_context(is_sync=True).message_post(body=body)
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
						'res_name': record.name
					})
					return {'status': 500, 'message': f"<br/><strong>{record.name}</strong> : {msg}"}


	def action_view_exchange_sale_order(self):
		return {
			'name': 'Sales Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
			'domain': [('id', '=', self.exchange_sale_id.id)]
		}

	def action_view_touchup_sale_order(self):
		return {
			'name': 'Sales Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
			'domain': [('id', '=', self.sale_id.id)]
		}

	def action_view_topup_sale_order(self):
		return {
			'name': 'Sales Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
			'domain': [('id', '=', self.topup_sale_id.id)]
		}
	
	def action_view_repair_sale_order(self):
		return {
			'name': 'Sales Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
			'domain': [('id', '=', self.sale_id.id)]
		}

	@api.depends('exchange_order_ids')
	def _compute_exchange_order_count(self):
		for order in self:
			exchange_order_ids = order.exchange_order_ids.filtered(lambda x: x.exchange_sale_id.id == order.id and x.is_exchange_order == True)
			order.exchange_order_count = len(exchange_order_ids)

	def action_view_exchange_orders(self):
		return {
			'name': 'Exchange Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
			'domain': [('exchange_sale_id', '=', self.id),('is_exchange_order','=', True)]
		}

	def action_create_exchange_order(self):
		self.ensure_one()
  
		exchange_order = self.copy({
			'is_exchange_order': True,
			'exchange_sale_id': self.id,
			'survey_date': False,
			'delivery_date': False,
			'installation_date': False,
			'surveyor_id': False,
			'driver_id': False,
			'installer_ids': False,
		})
  
		return {
			'name': 'Exchange Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'domain': [('id', '=', exchange_order.id)]
		}

	@api.depends('top_up_ids')
	def _compute_top_up_count(self):
		for order in self:
			top_up_ids = order.top_up_ids.filtered(lambda x: x.topup_sale_id.id == order.id and x.is_topup_order == True)
			topup_ids = order.top_up_ids.filtered(lambda x: x.sale_id.id == order.id and x.is_topup_order == True)
			order.top_up_count = len(top_up_ids) + len(topup_ids)

	def action_view_topup_order(self):
		return {
			'name': 'Add On Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
			'domain': ['|', ('sale_id', '=', self.id), ('topup_sale_id', '=', self.id), ('is_topup_order','=', True)]
		}

	def action_view_task_from_topup_order(self):
		self.ensure_one()
		if not self.order_line:
			return {'type': 'ir.actions.act_window_close'}

		list_view_id = self.env.ref('project.view_task_tree2').id
		form_view_id = self.env.ref('project.view_task_form2').id
		kanban_view_id = self.env.ref('project.view_task_kanban_inherit_view_default_project').id

		action = self.env["ir.actions.actions"]._for_xml_id("project.action_view_task")
		if self.tasks_count > 1:  # cross project kanban task
			for idx, (view_id, view_type) in enumerate(action['views']):
				if view_type == 'kanban':
					action['views'][idx] = (kanban_view_id, 'kanban')
				elif view_type == 'tree':
					action['views'][idx] = (list_view_id, 'tree')
				elif view_type == 'form':
					action['views'][idx] = (form_view_id, 'form')
		else:  # 1 or 0 tasks -> form view
			action['views'] = [(form_view_id, 'form')]
			action['res_id'] = self.topup_sale_id.tasks_ids.id
		# set default project
		default_line = next((sol for sol in self.topup_sale_id.order_line if sol.product_id.detailed_type == 'service'), self.env['sale.order.line'])
		default_project_id = default_line.project_id.id or self.topup_sale_id.project_id.id or self.topup_sale_id.project_ids[:1].id or self.topup_sale_id.tasks_ids.project_id[:1].id

		action['context'] = {
			'default_sale_order_id': self.topup_sale_id.id,
			'default_sale_line_id': default_line.id,
			'default_partner_id': self.topup_sale_id.partner_id.id,
			'default_project_id': default_project_id,
			'default_user_ids': [self.env.uid],
		}
		action['domain'] = AND([ast.literal_eval(action['domain']), [('id', 'in', self.topup_sale_id.tasks_ids.ids)]])
		return action


	@api.depends('touch_up_ids')
	def _compute_touch_up_count(self):
		for order in self:
			touch_up_ids = order.touch_up_ids.filtered(lambda x: x.sale_id.id == order.id and x.is_touch_up_order == True)
			order.touch_up_count = len(touch_up_ids)

	@api.depends('repair_ids')
	def _compute_repair_count(self):
		for order in self:
			repair_ids = order.repair_ids.filtered(lambda x: x.sale_id.id == order.id and x.is_repair_order == True)
			order.repair_count = len(repair_ids)
   
	@api.depends('other_ids')
	def _compute_other_count(self):
		for order in self:
			other_ids = order.other_ids.filtered(lambda x: x.sale_id.id == order.id and x.is_other_order == True)
			order.other_count = len(other_ids)

	def action_view_touchup_order(self):
		return {
			'name': 'Touch Up Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form', 'open_touch_up': True, 'tree_view_ref': 'xingfloor_custom.xf_view_order_tree'},
			'domain': [('sale_id', '=', self.id),('is_touch_up_order','=', True)]
		}

	def action_view_repair_order(self):
		return {
			'name': 'Repair Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
			'domain': [('sale_id', '=', self.id),('is_repair_order','=', True)]
		}
  
	def action_view_other_order(self):
		return {
			'name': 'Other Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'context': {'form_view_ref': 'xingfloor_custom.xf_view_order_form'},
			'domain': [('sale_id', '=', self.id),('is_other_order','=', True)]
		}
  
	def action_other_order(self):
		xf_rubbish_task_product_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rubbish_task_product_id'))
		xf_rubbish_task_amount = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rubbish_task_amount')
  
		if not xf_rubbish_task_product_id:
			raise ValidationError(_("Product Labour not found. Please check the configuration first!"))

		product_id = self.env['product.product'].sudo().browse(xf_rubbish_task_product_id)
		supply_type_ids = self.team_id.mapped('supply_type_ids')
		pricelist = product_id.pricelist_item_ids.filtered(lambda x: x.supply_type_id.id in supply_type_ids.ids)[:1]
		supply_install_id = self.env['xf.supply.and.installation.type'].sudo().search([('supply_type_id', '=', pricelist.supply_type_id.id), ('installation_type_id', '=', pricelist.installation_type_id.id)], limit=1)

		other_order = self.env['sale.order'].create({
			# 'name': name,
			'partner_id': self.partner_id.id,
			'sale_id': self.id,
			'is_other_order': True,
			'partner_invoice_id': self.partner_invoice_id.id,
			'partner_shipping_id': self.partner_shipping_id.id,
			'jobsite_address': self.jobsite_address,
			'date_order': datetime.now(),
			'company_id' : self.env.company.id,
			'validity_date': datetime.now(),
			'survey_id': self.survey_id.id,
			'delivery_address': self.jobsite_address,
			'is_address_same': True
		})
  
		new_order_line = self.env['sale.order.line'].create({
			'order_id': other_order.id,
			'product_id': product_id.id,
			'name': product_id.name,
			'product_uom_qty': 1,
			'price_unit': xf_rubbish_task_amount,
			'supply_install_id': supply_install_id.id,
			'supply_type_id': pricelist.supply_type_id.id,
			'installation_type_id': pricelist.installation_type_id.id,
		})
  
		return
  
	def action_touch_up(self):
		self.ensure_one()
		touch_up_order = False
		xf_touchup_product_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_product_id'))
		if not xf_touchup_product_id:
			raise ValidationError("Please define default touch up product first!, Please contact your administrator.")

		price_unit = 0
		default_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_amount'))
		if default_amount:
			price_unit = default_amount
			xf_touch_up_range = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touch_up_range'))
			if not self.installation_date:
				raise ValidationError("Please fill in the installation date first!")
			if xf_touch_up_range > 0:
				installation_date = self.installation_date
				due_date = installation_date + relativedelta(days=xf_touch_up_range)
				formatted_due_date = due_date.strftime('%d-%m-%Y')
				today = datetime.now()
				formatted_today = today.strftime('%d-%m-%Y')
				if formatted_today <= formatted_due_date:
					price_unit = 0

		xf_touchup_order_line_ids = []
		for line in self.order_line:
			if line.product_id.type == 'product':
				values = {
					'product_id': line.product_id.id,
					'quantity': line.product_uom_qty,
					'price_unit': line.price_unit,
					'area': line.area,
					'product_uom': line.product_uom.id,
					'supply_type_id': line.supply_type_id.id,
					'installation_type_id': line.installation_type_id.id,
					'supply_install_id': line.supply_install_id.id,
					'installation_group_id': line.installation_group_id.id,
				}
				xf_touchup_order_line_ids.append((0,0,values))

		wiz = self.env['xf.touch.up.order.wizard'].create({
			'sale_id': self.id, 
			'touchup_product_id': xf_touchup_product_id, 
			'touchup_amount': price_unit, 
			'xf_touchup_order_line_ids': xf_touchup_order_line_ids
		})
		return {
			'type': 'ir.actions.act_window',
			'name': 'Touch Up',
			'res_model': 'xf.touch.up.order.wizard',
			'view_mode': 'form',
			'res_id': wiz.id,
			'target': 'new',
		}
	
	def action_repair(self):
		self.ensure_one()
		xf_repair_product_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_product_id'))
		if not xf_repair_product_id:
			raise ValidationError("Please define default repair product first!, Please contact your administrator.")

		price_unit = 0
		default_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_amount'))
		if default_amount:
			price_unit = default_amount

		xf_repair_order_line_ids = []
		for line in self.order_line:
			if line.product_id.type == 'product':
				values = {
					'product_id': line.product_id.id,
					'quantity': line.product_uom_qty,
					'price_unit': line.price_unit,
					'area': line.area,
					'product_uom': line.product_uom.id,
					'supply_type_id': line.supply_type_id.id,
					'installation_type_id': line.installation_type_id.id,
					'installation_group_id': line.installation_group_id.id,
					'supply_install_id': line.supply_install_id.id,
				}
				xf_repair_order_line_ids.append((0,0,values))

		wiz = self.env['xf.repair.order.wizard'].create({
			'sale_id': self.id, 
			'repair_product_id': xf_repair_product_id, 
			'repair_amount': price_unit, 
			'xf_repair_order_line_ids': xf_repair_order_line_ids
		})
		return {
			'type': 'ir.actions.act_window',
			'name': 'Repair',
			'res_model': 'xf.repair.order.wizard',
			'view_mode': 'form',
			'res_id': wiz.id,
			'target': 'new',
		}
				
	def action_request_postpone(self):

		deliveries = self.picking_ids.filtered(
			lambda p: p.picking_type_id.code == 'outgoing' and p.state != 'cancel'
		)
		task = self.env['project.task'].search([('sale_order_id', '=', self.id)], limit=1)


		wizard_vals = {
			'task_id': task.id if task else False,
			'available_picking_ids': [(6, 0, deliveries.ids)],
		}
		

		if len(deliveries) == 1:
			wizard_vals['picking_ids'] = [(6, 0, deliveries.ids)]


		wizard = self.env['xf.request.postpone.from.sale.wizard'].create(wizard_vals)
		
		return {
			'type': 'ir.actions.act_window',
			'name': 'Request Postpone',
			'res_model': 'xf.request.postpone.from.sale.wizard',
			'view_mode': 'form',
			'target': 'new',
			'res_id': wizard.id,
			'context': self.env.context,
		}

	
	
	def add_delivery_fee(self):
		default_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_fee_product_id'))
		max_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_fee'))
		default_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_amount'))
		if not default_product:
			raise ValidationError("Please set default delivery fee product on your settings.")
		if not max_amount:
			raise ValidationError("Please set maximum amount for delivery fee")

		if self.amount_total > max_amount:
			raise ValidationError("Sorry, this sales order is reach the maximum delivery fee. This sales order can't charge the delivery fee.")

		delivery_fee_wiz = self.env['xf.add.delivery.fee.wizard'].create({'sale_id': self.id, 'product_id': default_product, 'amount': default_amount})
		return {
			'type': 'ir.actions.act_window',
			'name': 'Add Delivery Fee',
			'res_model': 'xf.add.delivery.fee.wizard',
			'view_mode': 'form',
			'target': 'new',
			'res_id': delivery_fee_wiz.id,
		}
	
	def action_lumpsump(self):
		self.ensure_one()
		xf_lumpsump_line_ids = []
		for line in self.order_line:
			values = {
				'supply_type_id': line.supply_type_id.id,
				'installation_type_id': line.installation_type_id.id,
				'product_id': line.product_id.id,
				'quantity': line.product_uom_qty,
				'price_unit': line.price_unit,
				'product_uom': line.product_uom.id,
				'sale_order_line': line.id,

			}
			xf_lumpsump_line_ids.append((0,0, values))


		wiz = self.env['xf.lumpsump.wizard'].create({
			'sale_id': self.id,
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

	def action_view_purchase_orders(self, read=True):
		ins = self.env['stock.move'].search([])
		ins_per_product = defaultdict(list)
		for in_ in ins:
			ins_per_product[in_.product_id.id].append({
				'qty': in_.product_qty,
				'move': in_,
				'move_dests': in_._rollup_move_dests()
			})

		lines = []
		for sol in self.order_line:
			for in_ in ins_per_product[sol.product_id.id]:
				product_rounding = sol.product_id.uom_id.rounding
				if float_is_zero(in_['qty'], precision_rounding=product_rounding):
					continue
				lines.append(self._prepare_report_line(in_['qty'], move_in=in_['move'], read=read))

		purchase_list = []
		sale_list = []
		if lines:
			for so in lines:
				document_sale_name = so.get('document_in', {}).get('_name') if isinstance(so.get('document_in'), dict) else None
				document_sale_id = so.get('document_in', {}).get('id') if isinstance(so.get('document_in'), dict) else None
				if document_sale_name and document_sale_name == 'sale.order':
					sale_list.append(document_sale_id)

			for line in lines:
				if line and line.get('document_in'):
					# Assuming 'data' is the dictionary that contains this structure:
					document_in_name = line.get('document_in', {}).get('_name')
					document_in_id = line.get('document_in', {}).get('id')

					if document_in_name == 'purchase.order' and sale_list and self.id in sale_list:
						purchase_list.append(document_in_id)

		return {
			'name': 'Purchase Order',
			'type': 'ir.actions.act_window',
			'view_mode': 'tree,form',
			'res_model': 'purchase.order',
			'domain': [('id', 'in', purchase_list)]
		}


	def _prepare_report_line(self, quantity, move_out=None, move_in=None, replenishment_filled=True, product=False, reserved_move=False, in_transit=False, read=True):
		product = product or (move_out.product_id if move_out else move_in.product_id)
		is_late = False
		if move_out and move_in and move_out.date and move_in.date:
			is_late = move_out.date < move_in.date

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

	# @api.onchange('delivery_date')
	# def _onchange_actual_delivery_date(self):
	# 	if self.delivery_date:
	# 		self.est_delivery_date = self.delivery_date

	# @api.onchange("delivery_date")
	# def _onchange_delivery_date(self):
	# 	if self.delivery_date and not self.installation_date:
	# 		self.installation_date = self.delivery_date + timedelta(days=3)
	# 		self.installation_date_to = self.delivery_date + timedelta(days=3)
	
	# @api.onchange("installation_date")
	# def _onchange_installation_date(self):
	# 	if self.installation_date and not self.delivery_date:
	# 		self.delivery_date = self.installation_date - timedelta(days=3)


	@api.onchange("partner_id")
	def _onchange_partner_id(self):
		if self.partner_id:
			if self.partner_id.job_position_id.is_home_owner:
				self.jobsite_address = self.partner_id.street

			self.attention = self.partner_id.name
		else:
			self.jobsite_address = '-'


	# @api.constrains("survey_date")
	# def _check_survey_dates(self):
	# 	for record in self:
	# 		if record.survey_date and record.survey_date.date() < fields.Date.today():
	# 			raise ValidationError("Survey date cannot be in the past.")

	# @api.onchange('delivery_date', 'driver_id')
	# def onchange_cek_numoftask(self):
	# 	#Disini untuk cek brp banyak task yg sudah dibuat
	# 	if self.delivery_date and self.driver_id:
	# 		date_obj = self.delivery_date
	# 		start_of_day = datetime.combine(date_obj, datetime.min.time())
	# 		end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
	# 		date_name = start_of_day.strftime('%d %b %Y')

	# 		congfig_line = self.env['xf.schedule.configuration.line'].search([
	# 			('driver_id','=',self.driver_id.id),
	# 			('xf_schedule_config_id.date','>=',start_of_day),
	# 			('xf_schedule_config_id.date','<=',end_of_day)
	# 		], limit=1)
	# 		if congfig_line:
	# 			sale_orders = self.env['sale.order'].sudo().search([
	# 				('delivery_date','>=',start_of_day),
	# 				('delivery_date','<=',end_of_day),
	# 				('driver_id','=',congfig_line.driver_id.id),
	# 				('state','!=','cancel'),
	# 			])
				
	# 			if sale_orders and congfig_line and len(sale_orders) >= congfig_line.driver_number_of_task:
	# 				self.delivery_date = False
	# 				raise ValidationError("Sorry, delivery date at "+ str(date_name) +" is full. Please select the other date to proceed.")
	# 			else:
	# 				pass
	# 		else:
	# 			pass
	
	@api.depends('invoice_ids', 'invoice_ids.payment_state', 'invoice_ids.move_type')
	def _compute_payment_state(self):
		for order in self:
			invoices = order.invoice_ids.filtered(lambda inv: inv.move_type == 'out_invoice' and inv.payment_state != 'reversed')
			if invoices:
				order.payment_state = all(inv.payment_state == 'paid' for inv in invoices)
			else:
				order.payment_state = False
	
	# @api.onchange('installation_date','installer_ids')
	# def onchange_cek_installer_numoftask(self):
	# 	if self.installer_ids and self.installation_date:
	# 		date_obj = self.installation_date + relativedelta(hours=7)
	# 		start_of_day = datetime.combine(date_obj, datetime.min.time())
	# 		end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
	# 		install_date_name = start_of_day.strftime('%d %b %Y')

	# 		congfig = self.env['xf.schedule.configuration'].search([
	# 			('date','>=',start_of_day),
	# 			('date','<=',end_of_day),
	# 		], limit=1)
	# 		congfig_lines = congfig.xf_schedule_config_line_ids.filtered(lambda x: x.installer_id.id in self.installer_ids.ids)
	# 		is_full = False
	# 		for line in congfig_lines:
	# 			sale_orders = self.env['sale.order'].sudo().search([
	# 				('installation_date','>=',start_of_day),
	# 				('installation_date','<=',end_of_day),
	# 				('state','!=','cancel')
	# 			])
	# 			sale_list = []
	# 			if sale_orders:
	# 				for sale in sale_orders:
	# 					if line.installer_id.id in sale.installer_ids.ids:
	# 						sale_list.append(sale.id)
	# 			if sale_list and line and len(sale_list) >= line.installer_number_of_task:
	# 				is_full = True
	# 				break

	# 		if is_full:
	# 			raise ValidationError("Sorry, installation date at "+ str(install_date_name) +" is full. Please select the other date to proceed.")
	# 		else:
	# 			pass

	# @api.depends('order_line.purchase_line_id')
	# def _compute_linked_purchase_orders(self):
	# 	for so in self:
	# 		po_ids = so.order_line.mapped('purchase_line_id.order_id')
	# 		so.linked_purchase_order_ids = [(6, 0, po_ids.ids)]

	def action_view_linked_purchase_orders(self):
		self.ensure_one()
		action = self.env.ref('purchase.purchase_form_action').read()[0]
		action['domain'] = [('id', 'in', self.linked_purchase_order_ids.ids)]
		return action


	def _create_invoices(self, grouped=False, final=False, date=None):
		""" Create invoice(s) for the given Sales Order(s).

		:param bool grouped: if True, invoices are grouped by SO id.
			If False, invoices are grouped by keys returned by :meth:`_get_invoice_grouping_keys`
		:param bool final: if True, refunds will be generated if necessary
		:param date: unused parameter
		:returns: created invoices
		:rtype: `account.move` recordset
		:raises: UserError if one of the orders has no invoiceable lines.
		"""
		if not self.env['account.move'].check_access_rights('create', False):
			try:
				self.check_access_rights('write')
				self.check_access_rule('write')
			except AccessError:
				return self.env['account.move']

		# 1) Create invoices.
		invoice_vals_list = []
		invoice_item_sequence = 0 # Incremental sequencing to keep the lines order on the invoice.
		for order in self:
			if order.partner_id and order.partner_id.is_company and not order.partner_id.parent_id and not order.is_subscription:
				raise ValidationError(
					_("You cannot select a company directly. Please select an individual contact (child) under the company '%s'.") 
					% (order.partner_id.name)
				)	
			
			if order.is_topup_partial:
				order.is_topup_partial = False

			order = order.with_company(order.company_id).with_context(lang=order.partner_invoice_id.lang)

			invoice_vals = order._prepare_invoice()
			invoiceable_lines = order._get_invoiceable_lines(final)

			if not any(not line.display_type for line in invoiceable_lines):
				continue

			invoice_line_vals = []
			down_payment_section_added = False
			for line in invoiceable_lines:
				# if line.installation_type_id and line.used_qty == 0:
				# 	continue
				if not down_payment_section_added and line.is_downpayment:
					# Create a dedicated section for the down payments
					# (put at the end of the invoiceable_lines)
					invoice_line_vals.append(
						Command.create(
							order._prepare_down_payment_section_line(sequence=invoice_item_sequence)
						),
					)
					down_payment_section_added = True
					invoice_item_sequence += 1
				invoice_line_vals.append(
					Command.create(
						line.with_context(is_downpayment=line.is_downpayment)._prepare_invoice_line(sequence=invoice_item_sequence)
					),
				)
				invoice_item_sequence += 1

				print('SECTION: ', line.name, '==============')
				print('PRICE: ', line.price_unit, '==============')

			invoice_vals['invoice_line_ids'] += invoice_line_vals
			invoice_vals['is_lumpsum'] = order.is_lumpsum
			invoice_vals['is_floor_uneven'] = order.is_floor_uneven
			invoice_vals['is_lh_order'] = order.is_lh_order
			invoice_vals['date_order'] = order.date_order
			invoice_vals['padlock_no'] = order.padlock_no
			invoice_vals['laying_direction'] = order.laying_direction
			invoice_vals['referrer_id'] = order.referrer_id.id
			invoice_vals['advance_payment_method'] = 'delivered'
			invoice_vals_list.append(invoice_vals)

		if not invoice_vals_list and self._context.get('raise_if_nothing_to_invoice', True):
			raise UserError(self._nothing_to_invoice_error_message())

		# 2) Manage 'grouped' parameter: group by (partner_id, currency_id).
		if not grouped:
			new_invoice_vals_list = []
			invoice_grouping_keys = self._get_invoice_grouping_keys()
			invoice_vals_list = sorted(
				invoice_vals_list,
				key=lambda x: tuple(x.get(grouping_key) for grouping_key in invoice_grouping_keys)  # Convert list to tuple
			)
			for _grouping_keys, invoices in groupby(invoice_vals_list, key=lambda x: tuple(x.get(grouping_key) for grouping_key in invoice_grouping_keys)):  # Convert list to tuple
				origins = set()
				payment_refs = set()
				refs = set()
				ref_invoice_vals = None
				for invoice_vals in invoices:
					if not ref_invoice_vals:
						ref_invoice_vals = invoice_vals
					else:
						ref_invoice_vals['invoice_line_ids'] += invoice_vals['invoice_line_ids']
					origins.add(invoice_vals['invoice_origin'])
					payment_refs.add(invoice_vals['payment_reference'])
					refs.add(invoice_vals['ref'])
				ref_invoice_vals.update({
					'ref': ', '.join(refs)[:2000],
					'invoice_origin': ', '.join(origins),
					'payment_reference': len(payment_refs) == 1 and payment_refs.pop() or False,
				})
				new_invoice_vals_list.append(ref_invoice_vals)
			invoice_vals_list = new_invoice_vals_list

		# 3) Create invoices.

		# As part of the invoice creation, we make sure the sequence of multiple SO do not interfere
		# in a single invoice. Example:
		# SO 1:
		# - Section A (sequence: 10)
		# - Product A (sequence: 11)
		# SO 2:
		# - Section B (sequence: 10)
		# - Product B (sequence: 11)
		#
		# If SO 1 & 2 are grouped in the same invoice, the result will be:
		# - Section A (sequence: 10)
		# - Section B (sequence: 10)
		# - Product A (sequence: 11)
		# - Product B (sequence: 11)
		#
		# Resequencing should be safe, however we resequence only if there are less invoices than
		# orders, meaning a grouping might have been done. This could also mean that only a part
		# of the selected SO are invoiceable, but resequencing in this case shouldn't be an issue.
		if len(invoice_vals_list) < len(self):
			SaleOrderLine = self.env['sale.order.line']
			for invoice in invoice_vals_list:
				sequence = 1
				for line in invoice['invoice_line_ids']:
					line[2]['sequence'] = SaleOrderLine._get_invoice_line_sequence(new=sequence, old=line[2]['sequence'])
					sequence += 1

		# Manage the creation of invoices in sudo because a salesperson must be able to generate an invoice from a
		# sale order without "billing" access rights. However, he should not be able to create an invoice from scratch.
		moves = self.env['account.move'].sudo().with_context(
			default_move_type='out_invoice',
			 is_first_creation=True	 
		).create(invoice_vals_list)

		# 4) Some moves might actually be refunds: convert them if the total amount is negative
		# We do this after the moves have been created since we need taxes, etc. to know if the total
		# is actually negative or not
		if final:
			moves.sudo().filtered(lambda m: m.amount_total < 0).action_switch_move_type()
		for move in moves:
			if final:
				# Downpayment might have been determined by a fixed amount set by the user.
				# This amount is tax included. This can lead to rounding issues.
				# E.g. a user wants a 100€ DP on a product with 21% tax.
				# 100 / 1.21 = 82.64, 82.64 * 1,21 = 99.99
				# This is already corrected by adding/removing the missing cents on the DP invoice,
				# but must also be accounted for on the final invoice.

				delta_amount = 0
				for order_line in self.order_line:
					if not order_line.is_downpayment:
						continue
					inv_amt = order_amt = 0
					for invoice_line in order_line.invoice_lines:
						sign = 1 if invoice_line.move_id.is_inbound() else -1
						if invoice_line.move_id == move:
							inv_amt += invoice_line.price_total * sign
						elif invoice_line.move_id.state != 'cancel':  # filter out canceled dp lines
							order_amt += invoice_line.price_total * sign
					if inv_amt and order_amt:
						# if not inv_amt, this order line is not related to current move
						# if no order_amt, dp order line was not invoiced
						delta_amount += inv_amt + order_amt

				if not move.currency_id.is_zero(delta_amount):
					receivable_line = move.line_ids.filtered(
						lambda aml: aml.account_id.account_type == 'asset_receivable')[:1]
					product_lines = move.line_ids.filtered(
						lambda aml: aml.display_type == 'product' and aml.is_downpayment)
					tax_lines = move.line_ids.filtered(
						lambda aml: aml.tax_line_id.amount_type not in (False, 'fixed'))
					if tax_lines and product_lines and receivable_line:
						line_commands = [Command.update(receivable_line.id, {
							'amount_currency': receivable_line.amount_currency + delta_amount,
						})]
						delta_sign = 1 if delta_amount > 0 else -1
						for lines, attr, sign in (
							(product_lines, 'price_total', -1 if move.is_inbound() else 1),
							(tax_lines, 'amount_currency', 1),
						):
							remaining = delta_amount
							lines_len = len(lines)
							for line in lines:
								if move.currency_id.compare_amounts(remaining, 0) != delta_sign:
									break
								amt = delta_sign * max(
									move.currency_id.rounding,
									abs(move.currency_id.round(remaining / lines_len)),
								)
								remaining -= amt
								line_commands.append(Command.update(line.id, {attr: line[attr] + amt * sign}))
						move.line_ids = line_commands	

			move.message_post_with_source(
				'mail.message_origin_link',
				render_values={'self': move, 'origin': move.line_ids.sale_line_ids.order_id},
				subtype_xmlid='mail.mt_note',
			)
		return moves

	def _prepare_down_payment_section_line(self, **optional_values):
		""" Prepare the values to create a new down payment section.

		:param dict optional_values: any parameter that should be added to the returned down payment section
		:return: `account.move.line` creation values
		:rtype: dict
		"""
		self.ensure_one()
		context = {'lang': self.partner_id.lang}
		down_payments_section_line = {
			'display_type': 'line_section',
			'name': _("Downpayment"),
			'product_id': False,
			'product_uom_id': False,
			'quantity': 0,
			'discount': 0,
			'price_unit': 0,
			'account_id': False,
			**optional_values
		}
		del context
		return down_payments_section_line

	
	@api.depends('exchange_order_ids')
	def _compute_exchange_order_ids(self):
		for order in self:
			exchange_order_ids = list(filter(lambda x: (x.exchange_order_id.id == order.id), order.exchange_order_ids))
			order.exchange_order_count = len(exchange_order_ids)

	def action_view_exchange_order(self, order=False):
		return {
			'type': 'ir.actions.act_window',
			'name': 'Exchange Orders',
			'view_mode': 'tree,form',
			'res_model': 'sale.order',
			'domain': [('exchange_order_id', '=', self.id)]
		}

	def action_open_top_up_product(self):
		return {
			'type': 'ir.actions.act_window',
			'name': 'Add On Product',
			'res_model': 'xf.top.up.product.wizard',
			'view_mode': 'form',
			'target': 'new',
		}

	def action_open_send_instruction(self):		
		return {
			'type': 'ir.actions.act_window',
			'name': "Send Instruction",
			'res_model': 'xf.send.instruction.wizard',
			'view_mode': 'form',
			'target': 'new',
		}
		
	def action_open_send_instruction_survey_view(self):		
		return {
			'type': 'ir.actions.act_window',
			'name': "Instruction for Surveyor",
			'res_model': 'xf.send.instruction.survey.wizard',
			'view_mode': 'form',
			'target': 'new',
		}
	
	@api.depends('survey_date')
	def _compute_surveyor_domain(self):
		for rec in self:
			head_surveyor = self.env.ref("xingfloor_custom.xf_group_head_surveyor")
			available_users = self.env['res.users'].with_context(surveyor=True).sudo().get_available_users(['surveyor', 'salesperson'] ,rec.survey_date)
			if head_surveyor:
				available_users = head_surveyor.mapped('users')
			uid = self.env.user

			default_surveyor_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_surveyor_user_id')
			default_surveyor_id = int(default_surveyor_id) if default_surveyor_id else False
			if not isinstance(available_users, models.BaseModel):
				available_users = self.env['res.users'].browse(available_users)

			if default_surveyor_id:
				default_user = self.env['res.users'].browse(default_surveyor_id)
				users = (available_users + uid) | default_user
				rec.surveyor_domain = users
			else:
				users = available_users + uid
				rec.surveyor_domain = users

	@api.depends('delivery_date')
	def _compute_driver_domain(self):
		for rec in self:
			rec.driver_domain = self.env['res.users'].sudo().get_available_users('driver', rec.delivery_date)
	
	@api.depends('installation_date')
	def _compute_installer_domain(self):
		for rec in self:
			rec.installer_domain = self.env['res.users'].sudo().get_available_users('installer', rec.installation_date)
	
	def check_employee_leave(self, users, date_time, date_time_to=False):
		date_time_to = date_time_to or date_time

		if users:
			for user in users:
				leave_id = self.env['hr.leave'].search([
						("employee_id.user_id", "=", user.id),
						("state", "=", "validate"),
						"|",
						"&",
						("date_from", "<=", date_time_to),
						("date_from", ">=", date_time),
						"&",
						("date_to", ">=", date_time),
						("date_to", "<=", date_time_to),
					],
					limit=1)
				if leave_id:
					date_from = leave_id.date_from.strftime('%d-%m-%Y')
					date_to = leave_id.date_to.strftime('%d-%m-%Y')
					message = f"The {leave_id.employee_id.user_id.name} is on leave {'on ' + date_from if (date_from == date_to) else ' from ' + date_from + ' to ' + date_to}."
					raise ValidationError(message)
		else:
			pass

	@api.depends('order_line')
	def _purchase_expected_date(self, read=True):
		expected_date = False
		for order in self:
			xf_use_installationdate_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_use_installationdate_validation')
			if order.order_line and xf_use_installationdate_validation:
				ins = self.env['stock.move'].search([])
				ins_per_product = defaultdict(list)
				for in_ in ins:
					ins_per_product[in_.product_id.id].append({
						'qty': in_.product_qty,
						'move': in_,
						'move_dests': in_._rollup_move_dests()
					})

				lines = []
				order_lines = order.order_line.filtered(lambda x: x.product_id.product_tmpl_id.type != 'service')
				for sol in order_lines:
					for in_ in ins_per_product[sol.product_id.id]:
						product_rounding = sol.product_id.uom_id.rounding
						if float_is_zero(in_['qty'], precision_rounding=product_rounding):
							continue
						lines.append(self._prepare_report_line(in_['qty'], move_in=in_['move'], read=read))

				purchase_list = []
				sale_list = []
				if lines:
					for so in lines:
						document_sale_name = so.get('document_in', {}).get('_name') if isinstance(so.get('document_in'), dict) else None
						document_sale_id = so.get('document_in', {}).get('id') if isinstance(so.get('document_in'), dict) else None
						if document_sale_name and document_sale_name == 'sale.order':
							sale_list.append(document_sale_id)

					for line in lines:
						if line and line.get('document_in'):
							# Assuming 'data' is the dictionary that contains this structure:
							document_in_name = line.get('document_in', {}).get('_name')
							document_in_id = line.get('document_in', {}).get('id')
							if document_in_name == 'purchase.order' and sale_list and self.id in sale_list:
								purchase_list.append(document_in_id)

				purchase_order = self.env['purchase.order'].search([('id','in',purchase_list)], order='date_planned desc', limit=1)
				if purchase_order:
					expected_date = purchase_order.date_planned
			order.po_confirmation_date = expected_date
		# return expected_date


	@api.model
	def default_get(self, fields):
		self = self.with_context(skip_tax_validation=True)
		res = super(SaleOrder, self).default_get(fields)
		survey = self.env['xf.site.survey'].browse(self.survey_id.id)

		if survey:
			for record in self:
				# record.is_floor_uneven = survey.is_floor_uneven
				# record.house_type = survey.house_type
				# record.dismantle_vinyl = survey.dismantle_vinyl
				# record.dismantle_skirting = survey.dismantle_skirting
				# record.protection_sheet = survey.protection_sheet
				# record.shifting_furniture = survey.shifting_furniture
				# record.clear_rubbish = survey.clear_rubbish
				# record.leveling = survey.leveling
				# record.padlock_no = survey.padlock_no
				record.surveyor_id = survey.surveyor_id.id
				record.survey_date = survey.survey_date
				# record.code_pvc_l_ = survey.code_pvc_l
				# record.code_pvc_t_ = survey.code_pvc_t
				# record.code_pvc_d_ = survey.code_pvc_d
				# record.alum_1 = survey.alum_1
				# record.alum_2 = survey.alum_2
				# record.trim_door = survey.trim_door
				# record.survey_state = survey.state
				# record.metal_door = survey.metal_door
				# record.area_ids = [(6, 0, survey.area_ids.ids)]
		return res

	def action_add_survey(self):
		return {
			'type': 'ir.actions.act_window',
			'name': 'Add Survey',
			'res_model': 'xf.add.survey.wizard',
			'view_mode': 'form',
			'target': 'new',
		}



	#OLD SCHEME	
	# def action_self_collect(self):
	# 	default_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_fee_product_id'))
	# 	if not default_product:
	# 		raise ValidationError("Delivery product not define!")

	# 	xf_self_collect_line_wiz_ids = []
	# 	moves = []
	# 	if self.picking_ids:
	# 		for pick in self.picking_ids:
	# 			if pick.state not in ['cancel','done']:
	# 				for move in pick.move_ids_without_package:
	# 					if move.product_id.id != default_product:
	# 						moves.append(move.id)

	# 						if not move.is_self_collect:
	# 							lines = {
	# 								'picking_id': move.picking_id.id,
	# 								'product_id': move.product_id.id,
	# 								'product_uom_qty': move.product_uom_qty,
	# 								'quantity': 0,
	# 								'product_uom': move.product_uom.id,
	# 								'description_picking': move.description_picking,
	# 								'is_self_collect': move.is_self_collect,
	# 								'move_id': move.id,
	# 								'display_assign_serial': move.display_assign_serial,
	# 								'sale_line_id': move.sale_line_id.id,
	# 								'location_id': move.location_id.id,
	# 								'move_line_ids': move.move_line_ids.ids,
	# 							}
	# 							xf_self_collect_line_wiz_ids.append((0,0,lines))

	# 	move_ids = self.env['stock.move'].search([('id','in',moves)])
	# 	selfcollect_wiz = self.env['xf.self.collect.wizard'].create({'sale_id': self.id, 'xf_self_collect_line_wiz_ids': xf_self_collect_line_wiz_ids, 'move_ids': moves})

	# 	return {
	# 		'type': 'ir.actions.act_window',
	# 		'name': 'Self Collect',
	# 		'res_model': 'xf.self.collect.wizard',
	# 		'view_mode': 'form',
	# 		'target': 'new',
	# 		'res_id': selfcollect_wiz.id,
	# 	}
	
	@api.model
	def create(self, vals):
		seq_date = fields.Datetime.context_timestamp(self, datetime.now())

		sale_id = vals.get('sale_id')
		today_date = datetime.now()
		month = today_date.strftime('%m')
  
		if vals.get('team_id'):
			team = self.env['crm.team'].browse(vals['team_id'])
			if team and team.name and team.name.strip().lower() == 'sponsor':
				vals['is_sponsor'] = True
   
		sale_id = self.env['sale.order'].browse(sale_id)

		def _generate_sub_order_code(type, code):
			records = self.env['sale.order'].search([
				(f'is_{type}_order', '=', True),
				('name', 'like', f"{sale_id.name}-{code}-")
			])
   
			def extract_number(name):
				try:
					return int(name.split('-')[-1])
				except Exception:
					return 0

			current = max(records, key=lambda r: extract_number(r.name), default=None)
			next_number = 1
   
			if current:
				try:
					last = int(current.name.split('-')[-1])
					next_number = last + 1
				except Exception:
					pass
			return f"{sale_id.name}-{code}-{str(next_number)}"

		is_quotation = False
		sequence = None

		if not vals.get('sale_id') and not any(vals.get(k) for k in [
		'is_touch_up_order', 'is_topup_order', 'is_repair_order', 'is_sponsor', 'is_other_order', 'is_exchange_order', 'is_warranty_order'
		]) and not self.env.context.get('default_is_sponsor'):
			is_quotation = True
			sequence = self.env['ir.sequence'].sudo().search([
				('code', '=', 'xf.sale.quo.seq'),
				('company_id', '=', self.env.company.id)
			], limit=1)
			# if self.env.context.get('default_is_reserve_order') == True:
			# 	sequence = self.env['ir.sequence'].sudo().search([
			# 		('code', '=', 'xf.reserve.code.seq'),
			# 		('company_id', '=', self.env.company.id)
			# 	], limit=1)
			# else:

		elif vals.get('is_touch_up_order') and sale_id:
			vals['name'] = _generate_sub_order_code('touch_up', 'T')
		elif vals.get('is_topup_order') and sale_id:
			vals['name'] = _generate_sub_order_code('topup', 'A')
		elif vals.get('is_other_order') and sale_id:
			vals['name'] = _generate_sub_order_code('other', 'OR')
		elif vals.get('is_repair_order') and sale_id:
			vals['name'] = _generate_sub_order_code('repair', 'R')
		elif vals.get('is_exchange_order') and sale_id:
			vals['name'] = _generate_sub_order_code('exchange', 'EO')
		elif vals.get('is_warranty_order'):
			sequence = self.env['ir.sequence'].sudo().search([
				('code', '=', 'xf.warranty.order.draft'),
				('company_id', '=', self.env.company.id)
			], limit=1)

		elif not sale_id:
			if vals.get('is_topup_order'):
				sequence = self.env['ir.sequence'].sudo().search([
					('code', '=', 'xf.top.up.order'), ('company_id', '=', self.env.company.id)
				], limit=1)
			elif vals.get('is_touch_up_order'):
				sequence = self.env['ir.sequence'].sudo().search([
					('code', '=', 'xf.touch.up.order'), ('company_id', '=', self.env.company.id)
				], limit=1)
			elif vals.get('is_repair_order'):
				sequence = self.env['ir.sequence'].sudo().search([
					('code', '=', 'xf.repair.order'), ('company_id', '=', self.env.company.id)
				], limit=1)
			elif vals.get('is_exchange_order'):
				sequence = self.env['ir.sequence'].sudo().search([
					('code', '=', 'xf.exchange.order'), ('company_id', '=', self.env.company.id)
				], limit=1)
			elif vals.get('is_other_order'):
				sequence = self.env['ir.sequence'].sudo().search([
					('code', '=', 'xf.other.order'), ('company_id', '=', self.env.company.id)
				], limit=1)
			elif vals.get('is_sponsor') or self.env.context.get('default_is_sponsor'):
				sequence = self.env['ir.sequence'].sudo().search([
					('code', '=', 'xf.sponsor.order'), ('company_id', '=', self.env.company.id)
				], limit=1)
		else:
			is_quotation = True
			sequence = self.env['ir.sequence'].sudo().search([
				('code', '=', 'xf.sale.quo.seq'),
				('company_id', '=', self.env.company.id)
			], limit=1)

		if sequence:
			quo_number = self.env['ir.sequence'].next_by_code(sequence.code) or _('New')
			vals['name'] = quo_number
		# else:
		# 	raise ValidationError("Quotation sequence not found. Please check with your administrator.")

			# prefix = sequence.prefix
			# if is_quotation:
			# 	prefix += seq_date.strftime('%Y')
			# 	# if sequence.code == 'xf.sale.quo.seq' or sequence.code == 'xf.reserve.code.seq':
			# 	# 	prefix += seq_date.strftime('%y')
			# 	# else:
			# padding = sequence.padding
			# number = sequence.number_next_actual
			# max_loop = 5
			# max_num = 0
			# while True:
			# 	max_num += 1
			# 	next_number = f"{prefix}{str(number).zfill(padding)}"
			# 	if not self.env['sale.order'].search([('name', '=', next_number)]):
			# 		vals['name'] = next_number
			# 		sequence.number_next_actual = number + sequence.number_increment
			# 		break
			# 	number += 1
			# 	if max_num > max_loop:
			# 		raise ValidationError("Sequence number for picking/delivery is not found. Please check with your administrator.")
	
		# if vals.get('partner_id'):
		# 	partner_id = self.env['res.partner'].search([('id', '=', vals.get('partner_id'))], limit=1)
		# 	if partner_id and partner_id.street and not vals.get('survey_id') and not vals.get('jobsite_address'):
		# 		vals['jobsite_address'] = partner_id.street

		res = super(SaleOrder, self).create(vals)
		if res:
			if not self.env.user.has_group("xingfloor_custom.xf_group_cost_view_so_line") and res.is_rebate and res.rebate_percentage != res.partner_id.rebate_percentage:
				raise ValidationError("Sorry, you are not allowed to edit rebate percentage")	

		if vals.get('surveyor_id') and (vals.get('survey_date')):
			self.check_employee_leave(res.surveyor_id, res.survey_date)
		if vals.get('driver_id') and vals.get('delivery_date'):
			self.check_employee_leave(res.driver_id, res.delivery_date)
		if vals.get('installer_ids') and vals.get('installation_date'):
			self.check_employee_leave(res.installer_ids, res.installation_date)

		if vals.get('order_line'):
			less_pricelist_items = []
			is_less_pricelist = False
			for line_vals in vals['order_line']:
				if len(line_vals) >= 3 and isinstance(line_vals[2], dict):
					sol_vals = line_vals[2]  # Extract the dictionary of values
					
					if sol_vals and sol_vals.get('is_less_pricelist'):
						is_less_pricelist = True
					
					if sol_vals and sol_vals.get('is_less_pricelist'):
						is_less_pricelist = True

					if sol_vals and sol_vals.get('is_less_pricelist'):
						is_less_pricelist = True
						price_item = self.env['product.pricelist.item'].sudo().search([
							('product_tmpl_id', '=', sol_vals['product_template_id']),
							('supply_type_id', '=', sol_vals.get('supply_type_id'))
						], limit=1)
						pricelist_price_unit = price_item.fixed_price if price_item else 0

						# Check if the value has decimal part
						if pricelist_price_unit == int(pricelist_price_unit):
							pricelist_price_unit = int(pricelist_price_unit)  # Return as integer if no decimal
						else:
							pricelist_price_unit = float(pricelist_price_unit)  # Keep as float if decimal exists

						price_unit = sol_vals.get('price_unit', 0)
						currency_id = res.currency_id.symbol if res.currency_id else res.company_id.currency_id.symbol
									
						# Add the product details to the list
						less_pricelist_items.append(
							f"{sol_vals['name']} : {currency_id}{pricelist_price_unit} -> {currency_id}{price_unit}."
							)
							

			if res:
				xf_base_price_supply_install_repair = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_base_price_supply_install_repair'))
				have_repair_less_pricelist = res.order_line.filtered(lambda x: x.supply_type_id.supply_type == 'repair' and x.price_unit < xf_base_price_supply_install_repair)
				if have_repair_less_pricelist and not is_less_pricelist:
					for repair_line in have_repair_less_pricelist:
						repair_line.is_less_pricelist = True
						is_less_pricelist = True
						price_item = self.env['product.pricelist.item'].sudo().search([
							('product_tmpl_id', '=', repair_line.product_template_id.id),
							('supply_type_id', '=', repair_line.supply_type_id.id)
						], limit=1)
						pricelist_price_unit = price_item.fixed_price if price_item else 0

						# Check if the value has decimal part
						if pricelist_price_unit == int(pricelist_price_unit):
							pricelist_price_unit = int(pricelist_price_unit)  # Return as integer if no decimal
						else:
							pricelist_price_unit = float(pricelist_price_unit)  # Keep as float if decimal exists

						price_unit = repair_line.price_unit
						currency_id = res.currency_id.symbol if res.currency_id else res.company_id.currency_id.symbol
									
						# Add the product details to the list
						less_pricelist_items.append(
							f"{sol_vals['name']} : {currency_id}{pricelist_price_unit} -> {currency_id}{price_unit}."
							)

			# If there are any less pricelist items, create a single note
			xf_activate_less_pricelist_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_less_pricelist_validation')
			if is_less_pricelist and xf_activate_less_pricelist_validation != False:
				res.action_lock()
				users = False
				group = self.env.ref('xingfloor_custom.xf_pricelist_approver_group')
				if group and group.users:
					# Prepare the activity note
					summary = "Less Pricelist"
					note = ''
					if less_pricelist_items:
						note = (
							"This Order has product unit price less than the product pricelist.<br>" +
							"<br>".join(less_pricelist_items)
						)
					else:
						note = (
							"This Order has product unit price less than the product pricelist.<br>"
						)

					# Schedule activity only once for the first user in the group
					user = group.sudo().users[0]
					res.sudo().activity_schedule(
						summary=summary,
						note=note,
						user_id=user.id,
						sale_id=res.id,
						is_less_pricelist=True
					)
					# Send Firebase notification
					user.firebase_fcm_send(title=summary, body=note)
		else:
			pass

		if not res.topup_sale_id:
			self.assign_installation_and_supply(res)
		return res

	def assign_installation_and_supply(self, sale_order):
		for order in sale_order:
			install_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id'))
			supply_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_supply_product_tmpl_id'))
			if not supply_product:
				raise UserError("Supply product not define. Please check your configuration.")
			if not install_product:
				raise UserError("Install product not define. Please check your configuration.")

			if order.order_line:
				supply_install_lines = order.order_line.filtered(lambda x:x.product_id.product_tmpl_id.id == supply_product or x.product_template_id.id == install_product)
				
				supply_install = any(
					sale_line.supply_type_id and sale_line.supply_type_id.supply_type in ['supply_install_a', 'supply_install_b'] or sale_line.supply_type_id.is_install
					for sale_line in order.order_line
				)

				line_vals = []
				if supply_install == True and not supply_install_lines:
					check_install = order.order_line.filtered(lambda x:x.product_id.product_tmpl_id.id == install_product)
					check_supply = order.order_line.filtered(lambda x:x.product_id.product_tmpl_id.id == supply_product)

					if check_install:
						pass
					elif check_supply:
						product = self.env['product.product'].search([('product_tmpl_id','=',install_product)],limit=1)
						if product:
							values = {
								'name': product.name,
								'product_id': product.id,
								'product_template_id': install_product,
								'product_uom_qty': 1,
								'order_id': order.id
							}
							if self.env.context.get('updating_work_order'):
								self.env['sale.order.line'].create(values)
							else:
								line_vals.append((0,0,values))
						else:
							raise UserError("Product supply not found!")
					else:
						install_product_id = self.env['product.product'].search([('product_tmpl_id','=',install_product)],limit=1)
						if install_product_id:
							values = {
								'name': install_product_id.name,
								'product_id': install_product_id.id,
								'product_template_id': install_product,
								'product_uom_qty': 1,
								'order_id': order.id
							}
							if self.env.context.get('updating_work_order'):
								self.env['sale.order.line'].create(values)
							else:
								line_vals.append((0,0,values))
						else:
							raise UserError("Product supply not found!")

					if line_vals and not self.env.context.get('updating_work_order'):
						order.update({'order_line': [(4, line.id) for line in order.order_line] + line_vals})
						
				else:
					pass
				
	
	@api.depends('order_line.invoice_lines')
	def _get_invoiced(self):
		# The invoice_ids are obtained thanks to the invoice lines of the SO
		# lines, and we also search for possible refunds created directly from
		# existing invoices. This is necessary since such a refund is not
		# directly linked to the SO.
		
		for order in self:
			invoices = self.env['account.move'].search([('move_type', 'in', ('out_invoice', 'out_refund')), ('sale_id', '=', order.id)])
			order.invoice_ids = invoices
			order.invoice_count = len(invoices)
	
	@api.depends('state', 'order_line.invoice_status')
	def _compute_invoice_status(self):
		lines_domain = [('is_downpayment', '=', False), ('display_type', '=', False)]

		draft_orders = self.filtered(lambda so: so.state == 'draft')
		confirmed_orders = self.filtered(lambda so: so.state == 'sale')
		other_orders = self - draft_orders - confirmed_orders
		other_orders.invoice_status = 'no'

		for order in draft_orders:
			line_statuses = order.order_line.filtered(lambda l: not l.display_type).mapped('invoice_status')
			if line_statuses and all(status == 'invoiced' for status in line_statuses):
				order.invoice_status = 'invoiced'
			else:
				order.invoice_status = 'to invoice'

		for order in confirmed_orders:
			order_lines = order.order_line.filtered_domain(lines_domain)
			line_invoice_status = order_lines.mapped('invoice_status')
			
			if not line_invoice_status:
				line_invoice_status = order.order_line.filtered(lambda l: not l.display_type).mapped('invoice_status')

			if any(status == 'to invoice' for status in line_invoice_status):
				if any(status == 'no' for status in line_invoice_status):
					invoiceable_lines = order.order_line.filtered_domain(lines_domain + [('invoice_status', '=', 'to invoice')])
					special_lines = invoiceable_lines.filtered(lambda sol: not sol._can_be_invoiced_alone())
					if invoiceable_lines == special_lines:
						order.invoice_status = 'no'
					else:
						order.invoice_status = 'to invoice'
				else:
					order.invoice_status = 'to invoice'
			elif line_invoice_status and all(status == 'invoiced' for status in line_invoice_status):
				order.invoice_status = 'invoiced'
			elif line_invoice_status and all(status in ('invoiced', 'upselling') for status in line_invoice_status):
				order.invoice_status = 'upselling'
			else:
				order.invoice_status = 'no'

	@api.depends('picking_ids')
	def _compute_picking_ids(self):
		for order in self:
			picking_ids = order.picking_ids.ids

			tasks = self.env['project.task'].sudo().search([('sale_order_id', '=', order.id)])
			
			if tasks:
				task_pickings = self.env['stock.picking'].sudo().search([
					('task_id', 'in', tasks.ids),
					('id', 'not in', picking_ids)
				])
				picking_ids += task_pickings.ids

			order.delivery_count = len(picking_ids)

	def action_view_delivery(self):
		self.ensure_one()
		
		pickings = self.picking_ids

		tasks = self.env['project.task'].search([('sale_order_id', '=', self.id)])
		
		if tasks:
			task_pickings = self.env['stock.picking'].search([
				('task_id', 'in', tasks.ids)
			])
			pickings |= task_pickings

		return self._get_action_view_picking(pickings)

	def _get_action_view_picking(self, pickings):
		action = super(SaleOrder, self)._get_action_view_picking(pickings)
		if len(pickings) == 1:
			action['views'] = [
				(self.env.ref('stock.vpicktree').id, 'tree'),
				(self.env.ref('stock.view_picking_form').id, 'form'),
			]
			action['domain'] = [('id', 'in', pickings.ids)]
			if 'res_id' in action:
				del action['res_id']
		return action


	def action_reschedule(self):
		return {
			"type": "ir.actions.act_window",
			"name": 'Reschedule',
			"res_model": "xf.reschedule.reason.wizard",
			"view_mode": "form",
			"target": "new",
			"context": {
				"id": self.id,
				"_name": self._name,
			},
		}

	def action_reassign(self):
		return {
			"type": "ir.actions.act_window",
			"name": 'Reassign',
			"res_model": "xf.reassign.wizard",
			"view_mode": "form",
			"target": "new",
			"context": {
				"id": self.id,
				"_name": self._name,
			},
		}
	
	def action_view_helper_list(self):
		return {
			"type": "ir.actions.act_window",
			'name': 'Helper Orders',
			"res_model": "xf.sales.order.helper.wizard",
			"view_mode": "form",
			"target": "new",
		}

	def action_reschedule_so_date(self):
		self.ensure_one()
		return {
			"type": "ir.actions.act_window",
			'name': 'Reschedule Schedule Date',
			"res_model": "xf.so.reschedule.date.wizard",
			"view_mode": "form",
			"target": "new",
			"context": {
				'default_sale_order_id': self.id,
				'date_type': self._context.get('date_type'),
			}
		}	
	
	def action_view_delivery_list(self):
		return {
			"type": "ir.actions.act_window",
			'name': 'Delivery Orders',
			"res_model": "xf.sales.order.delivery.wizard",
			"view_mode": "form",
			"target": "new",
		}
  
	def action_view_installation_list_data(self):
		return {
			"type": "ir.actions.act_window",
			'name': 'Installation',
			"res_model": "xf.sales.order.installation.wizard",
			"view_mode": "form",
			"context": {'form_view_ref': 'xingfloor_custom.view_sales_order_installation_list_wizard_form'},
			"target": "new",
		}
  
	def action_view_installation_list(self):
		return {
			"type": "ir.actions.act_window",
			'name': 'Installation',
			"res_model": "xf.sales.order.installation.wizard",
			"view_mode": "form",
			"context": {'form_view_ref': 'xingfloor_custom.view_sales_order_installation_list_wizard_form'},
			"target": "new",
		}

	@api.onchange('order_line')
	def _onchange_order_line(self):
		sorted_lines = self.order_line.sorted('sequence')
		
		if sorted_lines:
			for i, line in enumerate(sorted_lines):
				if i > 0 and line.sequence != sorted_lines[i-1].sequence and line.optional_from_popover:
					moved_line = line
					upper_line = sorted_lines[i-1]
					moved_line.supply_install_id = upper_line.supply_install_id.id if upper_line.supply_install_id else False
					moved_line.supply_type_id = upper_line.supply_type_id.id if upper_line.supply_type_id else False
					moved_line.installation_type_id = upper_line.installation_type_id.id if upper_line.installation_type_id else False

	@api.model
	def write(self, vals):
		skip_balance = self.env.context.get('from_update_balance') or self.env.context.get('skip_so_balance_update')
		pre_lines_by_order = {o.id: set(o.order_line.ids) for o in self}
		pre_mats_by_line = {}
		materials_model = False
		new_product_ids = []
		if 'order_line' in vals:
			for cmd in vals['order_line']:
				if cmd[0] == 0:
					line_dict = cmd[2]
					if isinstance(line_dict, dict) and line_dict.get('product_id'):
						new_product_ids.append(line_dict['product_id'])

		"""
		- Update jobsite address in site survey
		- Site Survey also able to update Sale Order jobsite address
		"""
		if self.survey_id and 'jobsite_address' in vals and not self.env.context.get('skip_site_survey_update'):
			self.env['xf.site.survey'].search([('id', '=', self.survey_id.id)]).with_context(skip_so_update=True).write({
				'jobsite_address': vals['jobsite_address']
			})

		for order in self:
			install_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id'))
			if not order.topup_sale_id and order:
				sales = self.env['sale.order'].browse(order.id)
				if sales:
					supply_install_lines = sales.order_line.filtered(lambda x: x.product_id.product_tmpl_id.id == install_product)
					if not supply_install_lines:
						self.with_context(updating_work_order=True).assign_installation_and_supply(sales)
			if vals.get('is_self_collect') == True and not order.is_self_collect:
				old_jobsite = order.jobsite_address
				old_delivery = order.delivery_address
				new_jobsite_delivery = "Self Collect"

				vals['jobsite_address'] = "Self Collect"
				vals['delivery_address'] = "Self Collect"

				message = f"Jobsite Address change from {old_jobsite} -> {new_jobsite_delivery}"
				message2 = f"Delivery Address change from {old_delivery} -> {new_jobsite_delivery}"
				order.message_post(body=message)
				order.message_post(body=message2)

				for sol in order.order_line:
					if sol.product_id.detailed_type != 'service':
						sol.self_collect_qty = sol.product_uom_qty

				if order.planning_ids:
					delivery_plns = order.planning_ids.filtered(lambda p: p.date_type == 'delivery')
					if delivery_plns:
						delivery_plns.sudo().unlink()
			if vals.get('is_self_collect') == False and order.is_self_collect:
				if order.partner_id and order.partner_id.job_position_id.is_home_owner:
					vals['jobsite_address'] = order.partner_id.street
				else:
					old_jobsite = order.jobsite_address
					old_delivery = order.delivery_address
					new_jobsite_delivery = "-"

					vals['jobsite_address'] = '-'
					vals['delivery_address'] = '-'

					message = f"Jobsite Address change from {old_jobsite} -> {new_jobsite_delivery}"
					message2 = f"Delivery Address change from {old_delivery} -> {new_jobsite_delivery}"
					order.message_post(body=message)
					order.message_post(body=message2)

				for sol in order.order_line:
					if sol.product_id.detailed_type != 'service':
						sol.self_collect_qty = 0

			tasks = order.tasks_ids
			if not tasks:
				continue
			for line in order.order_line:
				mats = tasks.mapped('xingfloor_project_task_materials_ids').filtered(
					lambda m: m.sale_line_id and m.sale_line_id.id == line.id
				)
				if mats:
					pre_mats_by_line[line.id] = mats.ids
					if not materials_model:
						materials_model = mats._name

			if (not order.installation_date or not order.installation_date_to) and (vals.get('installation_date') or vals.get('installation_date_to')) and order.state == 'sale':
				for task in order.tasks_ids:
					if vals.get('installation_date'):
						self.env.cr.execute("""
							UPDATE project_task
							SET installation_date = %s
							WHERE id = %s
						""", (vals.get('installation_date'), task.id))
						# task.with_context(update_new_installation_date=True).write({'installation_date': vals.get('installation_date')})
					if vals.get('installation_date_to'):
						self.env.cr.execute("""
							UPDATE project_task
							SET installation_date_to = %s
							WHERE id = %s
						""", (vals.get('installation_date_to'), task.id))

						
		if not vals.get('partner_id') and (vals.get('rebate_percentage') or vals.get('is_rebate')) and not self.env.user.has_group("xingfloor_custom.xf_group_cost_view_so_line"):
			raise ValidationError("Sorry, you are not allowed to edit rebate percentage")

		res = super(SaleOrder, self).write(vals)
		
		for order in self:
			if not self.env.context.get('skip_tax_validation') and not order.is_lh_order:
				for line in order.order_line:
					if line.company_id.id == 1:
						if line.display_type or not line.product_id:
							continue
						if line.product_id.id in new_product_ids:
							continue
						if not line.sudo().with_context(active_test=False).tax_id:
							raise ValidationError(_("Each sales order line must have at least one tax configured."))
					
			if vals.get('padlock_no') and order.survey_id:
				order.survey_id.padlock_no = vals["padlock_no"]

			before_ids = pre_lines_by_order.get(order.id, set())
			after_ids = set(order.order_line.ids)
			deleted_ids = before_ids - after_ids
			if deleted_ids:
				mat_ids_to_unlink = []
				for lid in deleted_ids:
					if lid in pre_mats_by_line:
						mat_ids_to_unlink.extend(pre_mats_by_line[lid])

				if mat_ids_to_unlink and materials_model:
					mats_rec = self.env[materials_model].sudo().browse(mat_ids_to_unlink)
					if mats_rec:
						try:
							mats_rec.unlink()
						except Exception as e:
							pass

			if vals.get('rebate_percentage') and vals.get('rebate_percentage') != order.partner_id.rebate_percentage and not self.env.user.has_group("account.group_account_manager"):
				raise ValidationError("Sorry, you are not allowed to change the rebate amount or rebate percentage")

			# Handle updates to the order lines for pricelist checking
			if vals.get('order_line') and vals['order_line']:
				less_pricelist_items = []
				is_less_pricelist = False

				for line in order.order_line:
					if line.is_less_pricelist and line.product_template_id and line.supply_type_id:
						is_less_pricelist = True
						price_item = self.env['product.pricelist.item'].sudo().search([
							('product_tmpl_id', '=', line.product_template_id.id),
							('supply_type_id', '=', line.supply_type_id.id)
						], limit=1)
						pricelist_price_unit = price_item.fixed_price if price_item else 0

						# Handle pricing format (integer or float)
						if pricelist_price_unit == int(pricelist_price_unit):
							pricelist_price_unit = int(pricelist_price_unit)  # Integer if no decimal
						else:
							pricelist_price_unit = float(pricelist_price_unit)  # Keep float if decimal exists
							
						price_unit = line.price_unit
						currency_id = order.currency_id.symbol if order.currency_id else order.company_id.currency_id.symbol
								
						# Add the product details to the list
						less_pricelist_items.append(
							f"{line.name} : {currency_id}{pricelist_price_unit} -> {currency_id}{price_unit}."
						)
				# If there are any less pricelist items, create a single note
				xf_activate_less_pricelist_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_less_pricelist_validation')
				if is_less_pricelist and xf_activate_less_pricelist_validation != False:
					order.action_lock()
					group = self.env.ref('xingfloor_custom.xf_pricelist_approver_group')
					if group and group.users:
						# Prepare the activity note
						summary = "Less Pricelist"
						note = ''
						if less_pricelist_items:
							note = (
								"This Order has product unit price less than the product pricelist.<br>" +
								"<br>".join(less_pricelist_items)
							)
						else:
							note = (
								"This Order has product unit price less than the product pricelist.<br>"
							)
						# Schedule activity only once for the first user in the group
						user = group.sudo().users[0]
						order.sudo().activity_schedule(
							summary=summary,
							note=note,
							user_id=user.id,
							sale_id=order.id,
							is_less_pricelist=True
						)
						# Send Firebase notification
						user.firebase_fcm_send(title=summary, body=note)
						order.locked = True
						
				xf_activate_credit_limit_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_credit_limit_validation')
				if (self.partner_id.credit + self.amount_total) > self.partner_id.credit_limit and xf_activate_credit_limit_validation != False:
					summary = "Credit Limit"
					note = f"{self.partner_id.name} has reached it's credit limit of : {self.partner_id.credit_limit} Total amount due (including sales orders and this document): {self.partner_id.credit + self.amount_total}"
					order.action_lock()
					group = self.env.ref('xingfloor_custom.xf_credit_limit_approver_group')
					user = group.sudo().users[0]
					self.sudo().activity_schedule(
						'mail.mail_activity_data_todo',
						summary=summary,
						note=note,
						user_id=user.id,
						sale_id=self.id,
						is_credit_limit=True,
					)
					user.firebase_fcm_send(title=summary, body=note)
					order.locked = True


			if vals.get('jobsite_address'):
				if order.invoice_ids:
					for inv in order.invoice_ids:
						inv.jobsite_address = vals.get('jobsite_address')
				if order.picking_ids:
					for pick in order.picking_ids:
						pick.jobsite_address = vals.get('jobsite_address')
				if order.tasks_ids:
					for task in order.tasks_ids:
						task.jobsite_address = vals.get('jobsite_address')
			elif not order.jobsite_address:
				if order.invoice_ids:
					for inv in order.invoice_ids:
						inv.jobsite_address = order.partner_shipping_id.contact_address_complete
				if order.picking_ids:
					for pick in order.picking_ids:
						pick.jobsite_address = order.partner_shipping_id.contact_address_complete
				if order.tasks_ids:
					for task in order.tasks_ids:
						task.jobsite_address = order.partner_shipping_id.contact_address_complete
			else:
				pass

			if vals.get('delivery_address'):
				if order.invoice_ids:
					for inv in order.invoice_ids:
						inv.delivery_address = vals.get('delivery_address')

				if order.picking_ids:
					for pick in order.picking_ids:
						pick.delivery_address = vals.get('delivery_address')

				if order.tasks_ids:
					for task in order.tasks_ids:
						task.delivery_address = vals.get('delivery_address')

			elif not order.delivery_address:
				if order.invoice_ids:
					for inv in order.invoice_ids:
						inv.delivery_address = order.partner_shipping_id.contact_address_complete

				if order.picking_ids:
					for pick in order.picking_ids:
						pick.delivery_address = order.partner_shipping_id.contact_address_complete

				if order.tasks_ids:
					for task in order.tasks_ids:
						task.delivery_address = order.partner_shipping_id.contact_address_complete
			else:
				pass

			if vals.get('xf_contractor_id'):
				if order.picking_ids:
					for pick in order.picking_ids:
						pick.xf_contractor_id = vals.get('xf_contractor_id')
				
				if order.tasks_ids:
					for task in order.tasks_ids:
						task.xf_contractor_id = vals.get('xf_contractor_id')

				if order.survey_id:
					order.survey_id.xf_contractor_id = vals.get('xf_contractor_id')
			else:
				pass

			if vals.get('attention'):
				if order.survey_id:
					order.survey_id.attention = vals.get('attention')

			if vals.get('user_id'):
				if order.survey_id:
					order.survey_id.salesperson_id = vals.get('user_id')
				if order.tasks_ids:
					for task in order.tasks_ids:
						task.salesperson_id = vals.get('user_id')
						if task.project_task_type == 'installation' and task.is_approved == 'to_approve':
							old_approve = self.env['mail.activity'].sudo().search([
								('res_id', '=', task.id),
								('res_model', '=', 'project.task'),
								('activity_type_id', '=', self.env.ref('xingfloor_custom.xf_mail_activity_installation_approve').id)
							])
							old_approve.unlink()

							note = f"The floor is uneven. Need approval from Salesperson - {task.salesperson_id.name}"
							task.activity_schedule(
								'xingfloor_custom.xf_mail_activity_installation_approve',
								note=note,
								user_id=task.salesperson_id.id,
							)
							task.salesperson_id.firebase_fcm_send(body=note)

				soft_reservations = self.env['xf.soft.reservation'].sudo().search([('order_id', '=', order.id)])
				if soft_reservations:
					soft_reservations.sudo().write({'salesperson_id': vals.get('user_id')})

			if (vals.get('survey_date')) and 'skip_notif' not in self.env.context:
				self.check_employee_leave(self.surveyor_id, self.survey_date)
				if order.survey_id:
					order.survey_id.write({ 'survey_date': vals.get('survey_date', order.survey_date) })
			else:
				pass
			
			if vals.get('surveyor_id'):
				if order.survey_id and order.survey_id.surveyor_id.id != vals.get('surveyor_id'):
					order.survey_id.surveyor_id = vals.get('surveyor_id')
			else:
				pass

			if vals.get('referral_fee'):
				if order.invoice_ids:
					for invoice in order.invoice_ids:
						invoice.referral_fee = vals.get('referral_fee')
				else:
					pass
				
			for line in order.order_line:
				install_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id'))
				if line.product_id.product_tmpl_id.id == install_product:
					last_line = order.order_line.sorted(lambda line: not line.is_downpayment and line.sequence)[-1] if order.order_line else None
					if last_line and last_line.id != line.id:
						new_sequence = last_line.sequence + 1
						line.sequence = new_sequence
			if vals.get('attention') and order.survey_id:
				order.survey_id.attention = order.attention

			if vals.get('order_line') and vals['order_line']:
				has_self_collect_qty = any(
					isinstance(line, list) and
					len(line) >= 3 and
					isinstance(line[2], dict) and
					'self_collect_qty' in line[2]
					for line in vals.get('order_line', [])
				)
				if has_self_collect_qty == True:
					grouped_data = defaultdict(float)
					for line in order.order_line:
						sol_self_collect = line.self_collect_qty
						product_id = line.product_id.id

						remaining_qty = line.self_collect_qty - line.qty_delivered
						if remaining_qty > 0:
							base_qty = line.product_uom._compute_quantity(remaining_qty, line.product_id.uom_id)
							grouped_data[product_id] += base_qty

					has_internal = any(x.picking_type_code == 'internal' for x in order.picking_ids)
					target_code = 'internal' if has_internal else 'outgoing'
					for pick in order.picking_ids.filtered(lambda x: x.picking_type_code == target_code and x.state not in ['done', 'cancel']):
						for move in pick.move_ids_without_package:
							product_id = move.product_id.id
							if product_id in grouped_data:
								if grouped_data[product_id] > 0:
									converted_qty = move.product_id.uom_id._compute_quantity(grouped_data[product_id], move.product_uom)
									move.write({'self_collect_qty': converted_qty, 'prepared_qty': converted_qty, 'quantity': converted_qty})
								else:
									move.write({'self_collect_qty': 0, 'prepared_qty': move.product_uom_qty, 'quantity': move.product_uom_qty})
							else:
								move.write({'self_collect_qty': 0, 'prepared_qty': move.product_uom_qty, 'quantity': move.product_uom_qty})

			if order.planning_ids and not self.env.context.get('read_orders') and not self.env.context.get('skip_planning_onchange_sale'):
				for plan in order.planning_ids:
					plan._origin.sudo().onchange_sale()

			# context = self.env.context

			# if 'is_floor_uneven' in vals and not context.get('skip_site_survey_update_floor_uneven'):
			# 	if order.survey_id:
			# 		order.survey_id.with_context(skip_sale_order_update_floor_uneven=True).write({
			# 			'is_floor_uneven': vals.get('is_floor_uneven')
			# 		})
			# if not order.topup_sale_id:
			# 	self.assign_installation_and_supply(order)

			# if vals.get('state') == 'sale':
			# 	self._confirmation_soft_reservation(order)
				
			
		return res

	def _confirmation_soft_reservation(self, lines_data):
		for data in lines_data:
			line = self.env['sale.order.line'].sudo().browse(data['line'])
			if line:
				sequence = data['sequence']
				existing_reservation = self.env['xf.soft.reservation'].sudo().search([('sale_line_id', '=', line.id)], limit=1)
				if not sequence:
					if existing_reservation:
						sequence = existing_reservation.sequence
					else:
						current_priority = self.env['xf.soft.reservation'].sudo().search([
							('product_id', '=', line.product_id.id)
						], order='sequence desc', limit=1)
						sequence = (current_priority.sequence + 1) if current_priority else 1

				status = data['status']
				if self.env.context.get('confirm_lend') and self.env.context.get('best_seq_dict'):
					best_seq_dict = self.env.context.get('best_seq_dict')
					seq = best_seq_dict.get(line.product_id.id)
					if seq is not None:
						sequence = seq
					status = 'reserved'
				if self.env.context.get('status'):
					status = self.env.context.get('status')
					
				total_req = data['reserve_qty']
				eff_qty = max(0, data['effective_qty'])
				
				if self.env.context.get('wait_shipment'):
					if eff_qty > 0 and eff_qty < total_req:
						final_reserve = eff_qty
						final_queue = total_req - eff_qty
					elif eff_qty >= total_req:
						final_reserve = total_req
						final_queue = 0
					else:
						final_reserve = 0
						final_queue = total_req
				elif self.env.context.get('confirm_lend'):
					current_reserve = existing_reservation.reserve_qty if existing_reservation else 0
					lend_dict = self.env.context.get('lend_qty_dict', {})
					lend_qty = lend_dict.get(line.product_id.id)
					if lend_qty is not None:
						new_eff = current_reserve + lend_qty
					else:
						new_eff = current_reserve
						
					if new_eff < total_req:
						final_reserve = new_eff
						final_queue = total_req - new_eff
						status = 'partial' if new_eff > 0 else 'waiting'
					else:
						final_reserve = total_req
						final_queue = 0
				else:
					final_reserve = total_req
					final_queue = 0
					
				eta_date = False
				po_details = False
				if final_queue > 0:
					incoming_pos = self.env['purchase.order.line'].sudo().search([
						('product_id', '=', line.product_id.id),
						('state', 'in', ['purchase', 'done'])
					], order='date_planned asc')
					incoming_po = incoming_pos.filtered(lambda p: p.qty_received < p.product_qty)
					
					prior_queued = self.env['xf.soft.reservation'].sudo().search([
						('product_id', '=', line.product_id.id),
						('queue_qty', '>', 0),
						('sequence', '<', sequence)
					])
					prior_queue_qty = sum(prior_queued.mapped('queue_qty'))
					total_incoming = sum(p.product_qty - p.qty_received for p in incoming_po)
					available_for_this = total_incoming - prior_queue_qty
					
					if incoming_po and available_for_this > 0:
						first_po = incoming_po[0]
						eta_date = first_po.date_planned or first_po.order_id.date_planned
						if available_for_this >= final_queue:
							po_details = f"Covered by PO {first_po.order_id.name}"
						else:
							po_details = f"Partially covered by PO {first_po.order_id.name}"
					else:
						po_details = "Need to do adjustment or Purchase Order"
					
				res_vals = {
					'sequence': sequence,
					'product_id': line.product_id.id,
					'uom_id': line.product_id.uom_id.id,
					'order_id': line.order_id.id,
					'salesperson_id': line.order_id.user_id.id,
					'reserve_date': line.reserve_date,
					'queue_qty': final_queue,
					'reserve_qty': final_reserve,
					'effective_qty': data['effective_qty'],
					'jobsite_address': line.order_id.jobsite_address,
					'partner_id': line.order_id.partner_id.id,
					'name': line.order_id.name,
					'delivery_date': line.order_id.delivery_date,
					'status': status,
					'sale_line_id': line.id,
					'eta_date': eta_date,
					'po_details': po_details,
				}
				
				if existing_reservation:
					existing_reservation.write(res_vals)
					self.env['xf.soft.reservation.history'].sudo().create({
						'reservation_id': existing_reservation.id,
						'action_type': 'updated',
						'description': 'Quantities updated',
						'user_id': self.env.user.id
					})
				else:
					new_res = self.env['xf.soft.reservation'].sudo().create(res_vals)
					
					desc = "Created from Confirm Sale"
					if line.order_id.is_reserve_order:
						desc = "Created from Reserve Order"
					elif line.order_id.so_state == 'waiting_admin_approval':
						desc = "Created from Submit to Admin"

					# Handle borrowed logging if context passed
					if self.env.context.get('borrowed_from_order'):
						desc = f"Stock borrowed from {self.env.context.get('borrowed_from_order')}"

					self.env['xf.soft.reservation.history'].sudo().create({
						'reservation_id': new_res.id,
						'action_type': 'created',
						'description': desc,
						'user_id': self.env.user.id
					})

		if self.env.context.get('proceed_planning'):
			return self.action_confirm_planning()


	def _validation_soft_reservation(self, order):
		valid_lines = order.order_line.filtered(lambda l: l.product_id and l.product_id.detailed_type == 'product' and l.reserve_date)
		
		lines_data = []
		partial_shortages = {}
		product_used_qty = {}
		
		force_status = self.env.context.get('soft_reservation_status')
		lent_product_id = self.env.context.get('lent_product_id')
		lent_sequence = self.env.context.get('lent_sequence')
		for line in valid_lines:
			base_qty = line.original_quantity if line.original_quantity > 0 else line.product_uom_qty
			reserve_qty = line.product_uom._compute_quantity(base_qty, line.product_id.uom_id)
			reservations = self.env['xf.soft.reservation'].sudo().search([
				('product_id', '=', line.product_id.id),
				('status', 'in', ['reserved', 'waiting', 'partial'])
			])
			total_reserved = sum(reservations.mapped('reserve_qty'))
			
			already_used = product_used_qty.get(line.product_id.id, 0.0)
			effective_qty = line.product_id.qty_available - total_reserved - already_used
			
			line.write({
				'xf_soft_reserve_qty': reserve_qty,
				'effective_qty': effective_qty
			})
			
			status = force_status or 'reserved'
			seq = False
			
			if not force_status and effective_qty < reserve_qty:
				if line.product_id.id == lent_product_id:
					status = 'reserved'
					seq = lent_sequence
				else:
					status = 'waiting'
					shortage = reserve_qty - max(0, effective_qty)
					partial_shortages[line.id] = shortage
					
			product_used_qty[line.product_id.id] = already_used + reserve_qty
					
			lines_data.append({
				'line': line.id,
				'reserve_qty': reserve_qty,
				'effective_qty': effective_qty,
				'status': status,
				'sequence': seq
			})
			
		partial_enough_lines = order.order_line.filtered(lambda x: x.id in partial_shortages)
		if partial_enough_lines:
			wiz_lines = []

			for partial in partial_enough_lines:
				xf_at_risk_qty = partial_shortages[partial.id]

				lend_confirmation_ids = []
				reservations = self.env['xf.soft.reservation'].sudo().search([
					('product_id', '=', partial.product_id.id),
					('status', 'in', ['reserved', 'partial'])
				])

				for rv in reservations:
					sale_ref = self.env['sale.order'].sudo().search([('name','=',rv.name)], limit=1)
					confirm_vals = {
						'product_id': rv.product_id.id,
						'reserve_qty': rv.reserve_qty,
						'salesperson_id': rv.salesperson_id.id,
						'selected_line': False,
						'uom_id': rv.uom_id.id,
						'soft_reservation_id': rv.id,
						'queue': rv.sequence,
						'sale_id': sale_ref.id
					}
					lend_confirmation_ids.append((0, 0, confirm_vals))

				values = {
					'product_id': partial.product_id.id,
					'needed_qty': xf_at_risk_qty,
					'uom_id': partial.product_id.uom_id.id,
					'lend_confirmation_ids': lend_confirmation_ids,
				}

				wiz_lines.append((0, 0, values))

			wiz = self.env['xf.lend.soft.reservation.wizard'].sudo().create({
				'order_id': order.id,
				'line_ids': wiz_lines
			})

			return {
				'name': 'Lend/Wait Shipment',
				'type': 'ir.actions.act_window',
				'res_model': 'xf.lend.soft.reservation.wizard',
				'view_mode': 'form',
				'target': 'new',
				'context': {'form_view_ref': 'xingfloor_custom.view_xf_lend_soft_reservation_wizard_form', 'lines_data': lines_data},
				'res_id': wiz.id
			}

		proceed_planning = order.so_state != 'waiting_admin_approval' and not order.is_reserve_order
		return self.with_context(proceed_planning=proceed_planning)._confirmation_soft_reservation(lines_data)
	

	def assign_materials_for_topup_order(self, order, task, material_lines):
		for line in material_lines:
			material = self.env['xingfloor.project.task.material'].create({
				'project_task_id': task.id,
				'installation_type_id': line.installation_type_id.id,
				'product_id': line.product_id.id,
				'name': line.name,
				'sqft': line.sqft,
				'area': line.area,
				'line_reason': line.line_reason,
				'product_uom_qty': line.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference').id,
				'sale_line_id': line.id,
			})

			line.write({'material_id': material.id})
		return


	def copy(self, default=None):
		team = self.env['crm.team'].sudo().search([('is_default','=',True)],limit=1)
		for order in self:
			default = dict(default or {})
			
			if order.is_sponsor:
				self.env.context = dict(self.env.context, default_is_sponsor=True)

			default.update({
				'delivery_date': False,
				'delivery_date_to': False,
				'screeding_date': False,
				'screeding_date_to': False,
				'leveling_date': False,
				'leveling_date_to': False,
				'dismantle_date': False,
				'dismantle_date_to': False,
				'clear_rubbish_date': False,
				'clear_rubbish_date_to': False,
				'installation_date': False,
				'installation_date_to': False,
				'surveyor_id': 101,
				'driver_id': 101,
				'helper_ids': [(6, 0, [101])],
				'installer_ids': [(6, 0, [101])],
				'survey_id': False,
				'is_floor_uneven': False,
				'is_lh_order': False,
				'livinghut_reference': False,
				'reserve_state': 'draft',
				'is_reserve_order': False,
				'so_state': 'draft',
				'padlock_no': False,
				'state': 'draft',
				'previous_state': False,
				'is_warranty_order': False,
				'is_sponsor': False,
				'is_touch_up_order': False,
				'is_topup_order': False,
				'is_other_order': False,
				'is_repair_order': False,
				'is_exchange_order': False,
				'team_id': team.id,

			})

		return super(SaleOrder, self).copy(default=default)
	
	def action_submit_admin(self):
		admin_user_type = self.env['xf.user.type'].search([('type', '=', 'admin')])
		
		if not admin_user_type:
			raise UserError("No user type 'admin' found.")

		admin_users = self.env['res.users'].sudo().search([
			('xf_user_type_ids', 'in', admin_user_type.ids)
		])
		
		booking_role = self.env['planning.role'].sudo().search([('name', '=', 'Booking')], limit=1)

		all_supply_only = False
		for record in self:
			for line in record.order_line:
				line.reserve_date = datetime.now()
			if record.order_line:
				all_supply_only = all(
					not line.supply_install_id or
					not line.supply_install_id.supply_type_id or
					not getattr(line.supply_install_id.supply_type_id, 'supply_type', None) or
					line.supply_install_id.supply_type_id.supply_type == 'supply_only_a'
					for line in record.order_line
				)

			if not record.jobsite_address:
				raise ValidationError("Please fill in jobsite address first!")
			if record.partner_id.is_blacklist:
				raise ValidationError("Sorry, this order cannot be processed The partner "+ record.partner_id.name + " has been blacklist.")
			
			if record.survey_id:
				if not record.survey_date:
					raise ValidationError("Please fill in the Survey Date first!")
				if not record.surveyor_id:
					raise ValidationError("Please fill in the Surveyor first!")
			if not record.driver_id:
				raise ValidationError("Please fill in the Driver first!")

			if not record.installation_date and not all_supply_only:
				for line in record.order_line:
					installation_type_id = line.installation_type_id
					if installation_type_id:
						raise ValidationError("Please fill in the Installation Date first!")
			if record.is_delivery_red:
				raise ValidationError("The delivery date exceeds the maximum daily deliveries. Please select another date or ask administrator to overwrite maximum daily deliveries.")
			if record.is_installation_red:
				raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")

			record.with_context(skip_tax_validation=True).write({
				'so_state': 'waiting_admin_approval'
			})
			
			for admin in admin_users:
				self.env['mail.activity'].sudo().with_context(skip_tax_validation=True).create({
					'res_model_id': self.env['ir.model']._get_id('sale.order'),
					'res_id': record.id,
					'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
					'user_id': admin.id,
					'summary': 'Sales Order Waiting Approval',
					'note': 'Please review and approve this Sales Order.',
					'date_deadline': fields.Date.today(),
				})

			if self.env.company.book_role_id:
				company = self.env.company

				role_ids_to_remove = [company.book_role_id.id]
				if booking_role:
					role_ids_to_remove.append(booking_role.id)
					
				remove_previous_books = self.env['planning.slot'].sudo().search([
					('sale_id', '=', record.id),
					('role_id', 'in', role_ids_to_remove) 
				])
				if remove_previous_books:
					remove_previous_books.unlink()

				contact = ''
				if record.attention and record.phone_attention:
					contact = f"{record.attention} ({record.phone_attention})"
				elif record.attention:
					contact = f"{record.attention}"
				elif record.phone_attention:
					contact = f"{record.phone_attention}"
				else:
					contact = '-'

				sqft_area = ''
				code = ''
				for line in record.order_line:
					if line.product_id:
						sqft = line.sqft or '-'
						area = line.area or '-'
						sqft_area += f", {sqft}/{area}"
						code += f"{line.product_id.display_name}, "
				if code.endswith(', '):
					code = code[:-2]
				if sqft_area.startswith(', '):
					sqft_area = sqft_area[2:]

				dates_to_process = [
					('delivery_date', 'delivery'),
					('leveling_date', 'leveling'),
					('dismantle_date', 'dismantle'),
					('screeding_date', 'screeding'),
					('installation_date', 'installation'),
					('clear_rubbish_date', 'clear')
				]
				
				for field_name, date_type in dates_to_process:

					if record.is_touch_up_order and date_type == 'delivery':
						continue

					if record.is_self_collect and date_type == 'delivery':
						continue

					start_dt = getattr(record, field_name)
					if start_dt:
						end_dt_attr = field_name + '_to'
						end_dt = getattr(record, end_dt_attr, False)
						if not end_dt or end_dt <= start_dt:
							end_dt = start_dt + relativedelta(hours=2)
							
						self.env['planning.slot'].sudo().create({
							'start_datetime': start_dt,
							'end_datetime': end_dt,
							'user_id': record.driver_id.id if date_type == 'delivery' else False,
							'sale_id': record.id,
							'name': record.name,
							'is_delivery': date_type == 'delivery',
							'is_installation': date_type != 'delivery',
							'role_id': company.book_role_id.id,
							'state': 'published',
							'date_type': date_type,
							'task_id': False,
							'picking_id': False,
							'is_manual': True,
							'contact': contact,
							'site_address': record.delivery_address if date_type == 'delivery' else record.jobsite_address,
							'salesperson_id': record.user_id.id,
							'customer_id': record.partner_id.id,
							'padlock_no': record.padlock_no,
							'directions': record.laying_direction,
							'trim_door': record.trim_door,
							'protection_sheet': record.protection_sheet,
							'house_type': record.house_type,
							'code': code,
							'sqft_area': sqft_area,
						})
			record.is_booking_locked = True
		self.message_post(body=f"Approval request for {self.name} has been sent to Admin.")
		return self._validation_soft_reservation(self)

	def action_submit_boss(self):
		boss_group = self.env.ref('xingfloor_custom.xf_credit_limit_approver_group')
		boss_users = self.env['res.users'].sudo().search([
			('groups_id', 'in', boss_group.id)
		])
		for record in self:
			record.with_context(skip_tax_validation=True).write({
				'so_state': 'waiting_boss_approval'
			})
			for boss in boss_users:
				self.env['mail.activity'].sudo().with_context(skip_tax_validation=True).create({
					'res_model_id': self.env['ir.model']._get_id('sale.order'),
					'res_id': record.id,
					'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
					'user_id': boss.id,
					'summary': 'Sales Order Boss Approval',
					'note': record.partner_credit_warning,
					'date_deadline': fields.Date.today(),
				})

		self.message_post(body=f"Approval request for {self.name} has been sent to Boss.")

	def action_confirm(self):
		minus_virtual_available = 0
		all_supply_only = False
			
		for record in self:
			record.is_booking_locked = False
			booking_role = self.env['planning.role'].sudo().search([('name', '=', 'Booking')], limit=1)
			target_role_id = record.company_id.book_role_id.id or (booking_role.id if booking_role else False)
			if target_role_id and not record.is_touch_up_order and not record.is_repair_order and not self.env.context.get('skip_planning'):
				book_plannings = self.env['planning.slot'].sudo().search([
					('sale_id', '=', record.id),
					('role_id', '=', target_role_id)
				])
				
				if book_plannings:
					book_plannings.sudo().write({'subtask_id': False})
					
					book_plannings.unlink()

			record.locked = False
			
			if not record.is_lh_order:
				for line in record.order_line:

					if not line.product_id:
						continue

					if line.company_id.id == 1:
						if not line.sudo().with_context(active_test=False).tax_id:
							raise ValidationError(_("Each sales order line must have at least one tax configured."))
			
			if record.reserve_state != 'reserve':
				if record.is_self_collect:
					blank_self_collect_lines = record.order_line.filtered(lambda x: x.product_id.detailed_type != 'service' and x.self_collect_qty == 0 and x.product_id)
					if blank_self_collect_lines:
						raise ValidationError("Please fill in the self collect quantity first!")

				record.so_state = 'done'
				if record.order_line:
					all_supply_only = all(
						not line.supply_install_id or
						not line.supply_install_id.supply_type_id or
						not getattr(line.supply_install_id.supply_type_id, 'supply_type', None) or
						line.supply_install_id.supply_type_id.supply_type == 'supply_only_a'
						for line in record.order_line
					)
					if all_supply_only:
						record.installation_date = False
						record.installation_date_to = False
				
				xf_activate_verification_contact = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_verification_contact')
				if xf_activate_verification_contact and record.partner_id and record.partner_id.company_type == 'company' and record.partner_id.contact_company_state == 'not_verified':
					raise ValidationError("Sorry, "+ record.partner_id.name + " is still not verified. Please contact the accountant.")

				if record.partner_id.is_blacklist:
					raise ValidationError("Sorry, this order cannot be processed The partner "+ record.partner_id.name + " has been blacklist.")
				
				if record.survey_id:
					if not record.survey_date:
						raise ValidationError("Please fill in the Survey Date first!")
					if not record.surveyor_id:
						raise ValidationError("Please fill in the Surveyor first!")
				if not record.delivery_date and not record.is_other_order and record.subscription_state == False:
					raise ValidationError("Please fill in the Delivery Date first!")
				if not record.driver_id:
					raise ValidationError("Please fill in the Driver first!")
				if not record.jobsite_address and not record.is_subscription:
					raise ValidationError("Please fill in jobsite address first!")
				if not record.delivery_address and not record.is_subscription:
					raise ValidationError("Please fill in delivery address first!")

				# if not record.installation_date and not all_supply_only:
				# 	for line in record.order_line:
				# 		installation_type_id = line.installation_type_id
				# 		if installation_type_id:
				# 			raise ValidationError("Please fill in the Installation Date first!")
				if record.is_delivery_red:
					raise ValidationError("The delivery date exceeds the maximum daily deliveries. Please select another date or ask administrator to overwrite maximum daily deliveries.")
				if record.is_installation_red:
					raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")

				have_less_pricelist = record.order_line.filtered(lambda x: x.is_less_pricelist)
				if have_less_pricelist:
					less_pricelist_items = []
					lessprice_activity = self.env['mail.activity'].sudo().search([('sale_id','=',record.id),('is_less_pricelist','=',True)])
					if not self.env.context.get('activity_confirm') and lessprice_activity and record.locked:
						raise ValidationError('This order have a less pricelist. Please Approve first!')
					else:
						for line in record.order_line:
							if line.is_less_pricelist and line.product_template_id and line.supply_type_id:
								price_item = self.env['product.pricelist.item'].sudo().search([
									('product_tmpl_id', '=', line.product_template_id.id),
									('supply_type_id', '=', line.supply_type_id.id)
								], limit=1)
								pricelist_price_unit = price_item.fixed_price if price_item else 0

								# Handle pricing format (integer or float)
								if pricelist_price_unit == int(pricelist_price_unit):
									pricelist_price_unit = int(pricelist_price_unit)  # Integer if no decimal
								else:
									pricelist_price_unit = float(pricelist_price_unit)  # Keep float if decimal exists
									
								price_unit = line.price_unit
								currency_id = record.currency_id.symbol if record.currency_id else record.company_id.currency_id.symbol
										
								# Add the product details to the list
								less_pricelist_items.append(
									f"{line.name} : {currency_id}{pricelist_price_unit} -> {currency_id}{price_unit}."
								)
							
						xf_activate_less_pricelist_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_less_pricelist_validation')
						if less_pricelist_items and xf_activate_less_pricelist_validation!= False:
							group = self.env.ref('xingfloor_custom.xf_pricelist_approver_group')
							if group and group.users:
								# Prepare the activity note
								summary = "Less Pricelist"
								note = ''
								if less_pricelist_items:
									note = (
										"This Order has product unit price less than the product pricelist.<br>" +
										"<br>".join(less_pricelist_items)
									)
								else:
									note = (
										"This Order has product unit price less than the product pricelist.<br>"
									)
								# Schedule activity only once for the first user in the group
								user = group.sudo().users[0]
								record.sudo().activity_schedule(
									summary=summary,
									note=note,
									user_id=user.id,
									sale_id=record.id,
									is_less_pricelist=True
								)
								# Send Firebase notification
								user.firebase_fcm_send(title=summary, body=note)
								record.locked = True
							return
					
				lessamount_activity = self.env['mail.activity'].sudo().search([('sale_id', '=', record.id), '|',('is_touchup_less_amount', '=',True),('is_repair_less_amount', '=',True)])
				if lessamount_activity and record.locked:
					raise ValidationError('This order have lower amount than minimum. Please Approve first!')

				# if not self.env.context.get('activity_confirm') and self.env['mail.activity'].sudo().search([('is_credit_limit', '=', True), ('sale_id', '=', record.id)]):
				# 	raise ValidationError(_(f"{record.partner_credit_warning}. Please Approve First!"))
				
				# xf_activate_credit_limit_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_credit_limit_validation')
				# reached_credit_limit = self.env['mail.activity'].sudo().search([('is_credit_limit', '=', True), ('sale_id', '=', record.id)])
				# if not self.env.context.get('skip_credit_limit_check'):
				# 	if record.partner_credit_warning and not reached_credit_limit and not record.is_credit_limit_approved and xf_activate_credit_limit_validation != False:
				# 		record.action_lock()
				# 		group = self.env.ref('xingfloor_custom.xf_credit_limit_approver_group')
				# 		user = group.sudo().users[0]
						# if group and group.users:
						# 	if not reached_credit_limit:
						# 		summary = "Credit Limit"
						# 		reached_credit_limit = record.sudo().activity_schedule(
						# 			summary=summary,
						# 			note=record.partner_credit_warning,
						# 			user_id=user.id,
						# 			sale_id=record.id,
						# 			is_credit_limit=True,
						# 		)

						# 		user.firebase_fcm_send(title=summary, body=record.partner_credit_warning)
						# 		record.locked = True
						# 		return
						
				# reached_credit_limit = self.env['mail.activity'].sudo().search([('is_credit_limit', '=', True), ('sale_id', '=', record.id)])
				# if reached_credit_limit and record.locked:
				#     raise ValidationError(_(f"{record.partner_credit_warning}. Please Approve First!"))
				if not self.env.context.get('skip_less_amount'):
					if record.is_touch_up_order:
						for line in record.order_line:
							xf_touchup_product_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_product_id'))
							touchup = self.env['product.product'].browse(xf_touchup_product_id).name
							xf_touchup_minimum_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_minimum_amount'))
							if line.product_template_id.name == touchup:
								if line.price_unit < xf_touchup_minimum_amount:
									record.action_lock()
									group = self.env.ref('xingfloor_custom.xf_touchup_repair_minimum_approver_group')
									currency_id = record.currency_id.symbol if record.currency_id else record.company_id.currency_id.symbol

									if group and group.users:
										summary = "Touch up Amount Lower Than Minimum"
										note = ''
										if line.price_unit:
											note = (
												f"This Touch up Order has lower amount ({currency_id}{line.price_unit}) than the minimum Touch up amount ({currency_id}{xf_touchup_minimum_amount}). "
											) 
										else:
											note = (
												"This Touch up Order has lower amount than the minimum Touch up amount. "
											)
										user = group.sudo().users[0]
										self.sudo().activity_schedule(
											summary=summary,
											note=note,
											user_id=user.id,
											sale_id=self.id,
											is_touchup_less_amount=True,
										)
										user.firebase_fcm_send(title=summary, body=note)
										return

					if record.is_repair_order:
						for line in record.order_line:
							xf_repair_product_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_product_id'))
							repair = self.env['product.product'].browse(xf_repair_product_id).name
							xf_repair_minimum_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_minimum_amount'))
							if line.product_template_id.name == repair:
								if line.price_unit < xf_repair_minimum_amount:
									record.action_lock()
									group = self.env.ref('xingfloor_custom.xf_touchup_repair_minimum_approver_group')
									currency_id = self.currency_id.symbol if self.currency_id else self.company_id.currency_id.symbol

									if group and group.users:
										summary = "Repair Amount Lower Than Minimum"
										note = ''
										if line.price_unit:
											note = (
												f"This Repair Order has lower amount ({currency_id}{line.price_unit}) than the minimum Repair amount ({currency_id}{xf_repair_minimum_amount}). "
											) 
										else:
											note = (
												"This Repair Order has lower amount than the minimum Repair amount. "
											)
										user = group.sudo().users[0]
										self.sudo().activity_schedule(
											summary=summary,
											note=note,
											user_id=user.id,
											sale_id=self.id,
											is_repair_less_amount=True,
										)
										user.firebase_fcm_send(title=summary, body=note)
										return
									
					if record.is_warranty_order:
						try:

							if re.match(r"^SO-\d{9}-WRT$", record.name or ""):
								continue


							seq = self.env['ir.sequence'].sudo().search([
								('code', '=', 'xf.warranty.order'),
								('company_id', '=', record.company_id.id)
							], limit=1)
							if not seq:
								continue


							existing_num = re.findall(r"(\d{7})", record.name or "")
							if existing_num:
								core_num = existing_num[0]
								record.name = f"SO-20{core_num}-WRT"
								continue


							next_name = seq.next_by_id() 
							seq_num_match = re.findall(r"(\d{7})", next_name)
							if not seq_num_match:
								continue

							seq_num = seq_num_match[0] 
							record.name = f"SO-20{seq_num}-WRT" 

						except Exception as e:
							continue



				is_sponsor_team = record.team_id and record.team_id.name.strip().lower() == 'sponsor'
				is_not_sp = not record.name or not record.name.startswith('SP')
				

				if not record.quotation_number:
					quo_name = record.name
					record.quotation_number = quo_name

				if is_sponsor_team and is_not_sp:


					sponsor_seq = self.env['ir.sequence'].sudo().search([
						('code', '=', 'xf.sponsor.order'),
						('company_id', '=', self.env.company.id)
					], limit=1)

					if sponsor_seq:
						number_so = sponsor_seq.number_next_actual
						padding = sponsor_seq.padding or 5
						prefix = sponsor_seq.prefix or 'SP'
						sequence_size = str(number_so).zfill(padding)
						next_number = f"{prefix}{sequence_size}"

						record.name = next_number
						sponsor_seq.sudo().number_next_actual += sponsor_seq.number_increment

					else:
						pass

					continue  # Lewati ke record berikutnya

				# Jika BUKAN sponsor → lanjut pakai sequence SO

				quo_seq = self.env['ir.sequence'].sudo().search([
					('code', '=', 'xf.sale.quo.seq'),
					('company_id', '=', self.env.company.id)
				], limit=1)

				# reserve_seq = self.env['ir.sequence'].sudo().search([
				# 	('code', '=', 'xf.reserve.code.seq'),
				# 	('company_id', '=', self.env.company.id)
				# ], limit=1)

				if (
					quo_seq and record.name and 'SQ' in record.name and
					not any([
						record.is_touch_up_order,
						record.is_topup_order,
						record.is_sponsor,
						record.is_repair_order,
						record.is_other_order,
						record.is_exchange_order,
						record.is_warranty_order,
					])
				):
				
					seq_date = fields.Datetime.context_timestamp(self, datetime.now())
					year = seq_date.strftime('%Y')
					if seq_date:
						next_number = self.env['ir.sequence'].next_by_code('xf.sale.order.seq') or _('New')
						self = self.with_context(origin=next_number)
						record.name = next_number
					else:
						pass

				xf_activate_stock_forecast_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_stock_forecast_validation')
				for line in record.order_line:
					qty_to_order = line.product_uom_qty
					if line.product_uom.uom_type != 'reference':
						ratio = line.product_uom.ratio
						qty = line.product_uom_qty
						qty_to_order = math.ceil(qty / ratio if ratio != 0 else 0)

					xf_activate_stock_forecast_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_stock_forecast_validation')
					out_of_stock_lines = record.order_line.filtered(lambda x: (x.original_quantity > 0 and x.original_quantity > x.free_qty_today) or (x.product_uom_qty > 0 and x.product_uom_qty > x.free_qty_today))
					out_of_stock_lines = out_of_stock_lines.filtered(lambda x: x.product_id.detailed_type == 'product' and x.scheduled_date)
					if out_of_stock_lines:
						record.out_of_stock = True
						for out in out_of_stock_lines:
							self.env.cr.execute("""
								UPDATE sale_order_line
								SET out_of_stock = %s 
								WHERE id = %s
							""", (True, out.id))
					if out_of_stock_lines and xf_activate_stock_forecast_validation and not record.bypass_stock:
						product_name = ''
						for sol in out_of_stock_lines:
							product_name += f"- {sol.product_id.name}\n"					
						raise ValidationError("Sorry, some product is not enough to confirm this order."+ '\n' + product_name)	

			if record.reserve_state == 'reserve':
				xf_activate_stock_forecast_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_stock_forecast_validation')
				out_of_stock_lines = record.order_line.filtered(lambda x: (x.original_quantity > 0 and x.original_quantity > x.free_qty_today) or (x.product_uom_qty > 0 and x.product_uom_qty > x.free_qty_today))
				out_of_stock_lines = out_of_stock_lines.filtered(lambda x: x.product_id.detailed_type == 'product' and x.scheduled_date)
				if out_of_stock_lines:
					record.out_of_stock = True
					for out in out_of_stock_lines:
						self.env.cr.execute("""
							UPDATE sale_order_line
							SET out_of_stock = %s 
							WHERE id = %s
						""", (True, out.id))

				if out_of_stock_lines and xf_activate_stock_forecast_validation and not record.bypass_stock:
					product_name = ''
					for sol in out_of_stock_lines:
						product_name += f"- {sol.product_id.name}\n"					
					raise ValidationError("Sorry, some product is not enough to confirm this order."+ '\n' + product_name)	

		res = super(SaleOrder, self).action_confirm()
		
  
		for order in self:
			valid_order_lines = order.order_line.filtered(lambda x: not x.reserve_date)
			if valid_order_lines:
				valid_order_lines.write({'reserve_date': fields.Date.context_today(self)})

			order.locked = False

			if order.delivery_date:
				from datetime import timedelta

				delivery_date = order.delivery_date

				prepare_date = delivery_date - timedelta(days=1)

				if prepare_date.weekday() == 6:  
					prepare_date -= timedelta(days=1)

				all_pickings = self.env['stock.picking'].sudo().search([
					('id', 'in', order.picking_ids.ids),
					('state', 'not in', ['done', 'cancel'])
				])

				prepare_pickings = all_pickings.filtered(lambda p: p.picking_type_code == 'internal')
				delivery_pickings = all_pickings.filtered(lambda p: p.picking_type_code == 'outgoing')

				if prepare_pickings:
					prepare_pickings.sudo().write({'scheduled_date': prepare_date})

				if delivery_pickings:
					delivery_pickings.sudo().write({'scheduled_date': delivery_date})

			if order.reserve_state != 'reserve':
				if order.reserve_state == 'done' and order.name and order.tasks_ids:
					context = self.env.context
					for task in order.tasks_ids:
						if context.get('origin'):
							origin = context.get('origin')
							new_num = task.generate_work_order_sequence(order, origin)
							task.write({'name': new_num})

				xf_use_installationdate_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_use_installationdate_validation')
				if order.po_confirmation_date and order.installation_date and xf_use_installationdate_validation:
					po_confirmation_date = order.po_confirmation_date.strftime('%Y-%m-%d')
					installation_date = order.installation_date.strftime('%Y-%m-%d')
					if installation_date < po_confirmation_date:
						po_confirmation_date = order.po_confirmation_date.strftime('%d %b %Y')
						# order.installation_date = False
						raise ValidationError("Sorry, you cannot set installation date before "+ str(po_confirmation_date))
					else:
						pass

				if order.topup_sale_id:
					material_lines = order.order_line.filtered(lambda x: x.installation_type_id and not x.material_id)
					if material_lines:
						task = order.topup_sale_id.tasks_ids.filtered(lambda x: x.state != '1_done')
						if task:
							task = task[0]
							self.assign_materials_for_topup_order(order, task, material_lines)

				if order.is_touch_up_order:
					for line in record.order_line:
						line.sudo().write({'area': line.area})
						line.sudo().write({'line_reason': line.line_reason})

				if order.is_repair_order:
					for line in record.order_line:
						line.sudo().write({'area': line.area})
						line.sudo().write({'line_reason': line.line_reason})

				if order.is_topup_order:
					for line in record.order_line:
						line.sudo().write({'area': line.area})
						line.sudo().write({'line_reason': line.line_reason})

					prepare_users = self.env['res.users'].sudo().search([('xf_user_type_ids.type', 'in', ['preparer'])])
					if prepare_users:
						for user in prepare_users:
							summary = 'Add On Order'
							note = f"Add On order {order.name} has been confirmed."
							order.sudo().activity_schedule(
								summary=summary,
								note=note,
								user_id=user.id,
							)
							
				if order.partner_id and order.partner_id.is_company and not order.partner_id.parent_id and not order.is_subscription:
					raise ValidationError(
						_("You cannot select a company directly. Please select an individual contact (child) under the company '%s'.") 
						% (order.partner_id.name)
					)		
				
				if order.state != 'sale':
					continue

				order._assign_self_collect_in_picking(order)
				for sol in order.order_line:
					sol._update_material()
					sol.from_quotation = True

				all_moves = order.picking_ids.mapped('move_ids_without_package').filtered(
					lambda x: x.picking_id.picking_type_code == 'internal' and x.state != 'done'
				)

				for move in all_moves:
					base_qty = 0

					if move.picking_id.location_id.id != move.location_id.id:
						get_order_lines = order.order_line.filtered(
							lambda x: x.product_id.id == move.product_id.id and x.location_id and x.location_id.id == move.location_id.id
						)
					else:
						get_order_lines = order.order_line.filtered(
							lambda x: x.product_id.id == move.product_id.id and (x.location_id.id == move.picking_id.location_id.id or not x.location_id)
						)

					if not get_order_lines:
						continue

					description = get_order_lines[0].name if get_order_lines else False

					for sol in get_order_lines:

						already_done = getattr(sol, 'qty_delivered', 0.0)
						total_qty = sol.original_quantity if sol.original_quantity > 0 else sol.product_uom_qty
						delta_qty = total_qty - already_done
						if delta_qty < 0:
							delta_qty = 0.0

						if sol.product_uom.uom_type == 'reference':
							converted_qty = delta_qty
						else:
							try:
								converted_qty = sol.product_uom._compute_quantity(delta_qty, move.product_uom)
							except Exception:
								converted_qty = 0

						base_qty += converted_qty

					if base_qty > 0:
						self.env.cr.execute("""
							UPDATE stock_move
							SET product_uom_qty = %s,
								quantity = %s,
								prepared_qty = %s,
								product_qty = %s,
								description_picking = %s
							WHERE id = %s
						""", (base_qty, base_qty, base_qty, base_qty, description, move.id))

						for mv_line in move.move_line_ids:
							self.env.cr.execute("""
								UPDATE stock_move_line
								SET quantity = %s,
									description_picking = %s
								WHERE id = %s
							""", (base_qty, description, mv_line.id))
					else:
						pass

				# === HANDLE DELIVERY MOVES ===
				all_delivery_moves = order.picking_ids.mapped('move_ids_without_package').filtered(
					lambda x: x.picking_id.picking_type_code == 'outgoing' and x.state != 'done'
				)

				for delivery in all_delivery_moves:

					if not delivery.sale_line_id:

						continue

					sale_line_id = delivery.sale_line_id
					qty = sale_line_id.original_quantity if sale_line_id.original_quantity > 0 else sale_line_id.product_uom_qty


					try:
						converted_qty = sale_line_id.product_uom._compute_quantity(qty, delivery.product_uom)
					except Exception as e:

						converted_qty = 0

					description = sale_line_id.name if sale_line_id.name else False

					self.env.cr.execute("""
						UPDATE stock_move
						SET product_uom_qty = %s,
							quantity = %s,
							prepared_qty = %s,
							product_qty = %s,
							description_picking = %s
						WHERE id = %s
					""", (converted_qty, 0, 0, converted_qty, description, delivery.id))

					if description and delivery.move_line_ids:
						for mv_line in delivery.move_line_ids:
							self.env.cr.execute("""
								UPDATE stock_move_line
								SET description_picking = %s
								WHERE id = %s
							""", (description, mv_line.id))

				# === FINAL CALLS ===
				self._check_onhand_stock(order)


			# delivery_date = order.delivery_date

			# delivery_pickings = order.picking_ids

			# delivery_pickings.sudo().write({
			# 	'scheduled_date': delivery_date,
			# })
			updated_sale_order_id = self.env['sale.order'].browse(order.id)
			updated_sale_order_id._compute_tasks_ids()
			updated_sale_order_id.action_send_instruction()
		return res

	def _assign_self_collect_in_picking(self, order):
		has_self_collect = order.order_line.filtered(lambda x: x.is_self_collect == True)
		if has_self_collect:
			grouped_data = defaultdict(float)
			for line in order.order_line:
				sol_self_collect = line.self_collect_qty
				product_id = line.product_id.id

				remaining_qty = line.self_collect_qty - line.qty_delivered
				if remaining_qty > 0:
					base_qty = line.product_uom._compute_quantity(remaining_qty, line.product_id.uom_id)
					grouped_data[product_id] += base_qty

			has_internal = any(x.picking_type_code == 'internal' for x in order.picking_ids)
			target_code = 'internal' if has_internal else 'outgoing'
			for pick in order.picking_ids.filtered(lambda x: x.picking_type_code == target_code and x.state not in ['done', 'cancel']):
				for move in pick.move_ids_without_package:
					product_id = move.product_id.id
					if product_id in grouped_data:
						if grouped_data[product_id] > 0:
							converted_qty = move.product_id.uom_id._compute_quantity(grouped_data[product_id], move.product_uom)
							move.write({'self_collect_qty': converted_qty, 'prepared_qty': converted_qty, 'quantity': converted_qty})
						else:
							move.write({'self_collect_qty': 0, 'prepared_qty': move.product_uom_qty, 'quantity': move.product_uom_qty})
					else:
						move.write({'self_collect_qty': 0, 'prepared_qty': move.product_uom_qty, 'quantity': move.product_uom_qty})

	def action_submit(self):
		self.ensure_one()
		return {
			'name': 'Credit Limit Approval',
			'type': 'ir.actions.act_window',
			'res_model': 'sale.approval.wizard',
			'view_mode': 'form',
			'target': 'new',
			'context': {
				'default_sale_id': self.id,
			}
		}


	def action_draft(self):
		self = self.with_context(skip_tax_validation=True)
		for order in self:
			order.reserve_state = 'draft'
			order.is_reserve_order = False
		res = super(SaleOrder, self).action_draft()
		return res

	def action_cancel(self):
		""" Cancel SO after showing the cancel wizard when needed. (cfr :meth:`_show_cancel_wizard`)

		For post-cancel operations, please only override :meth:`_action_cancel`.

		note: self.ensure_one() if the wizard is shown.
		"""
		self = self.with_context(skip_tax_validation=True)
		self.so_state = 'draft'
		self.reserve_state = 'cancel'
		self.is_booking_locked = False
		cancel_warning = self._show_cancel_wizard()

		if self.is_reserve_order:
			self.is_reserve_order = False
			self.reserve_state = 'cancel'

		previous_planning = self.env['planning.slot'].sudo().search([('sale_id','=',self.id)])
		for plan in previous_planning:
			plan.unlink()

		soft_reservations = self.env['xf.soft.reservation'].sudo().search([('order_id', '=', self.id)])
		products = soft_reservations.mapped('product_id')
		if soft_reservations:
			soft_reservations.unlink()
			self._reallocate_soft_reservations(products)


		if cancel_warning and not self.env.context.get('to_unreserve'):
			self.ensure_one()
			template_id = self.env['ir.model.data']._xmlid_to_res_id(
				'sale.mail_template_sale_cancellation', raise_if_not_found=False
			)
			lang = self.env.context.get('lang')
			template = self.env['mail.template'].browse(template_id)
			if template.lang:
				lang = template._render_lang(self.ids)[self.id]
			ctx = {
				'default_template_id': template_id,
				'default_order_id': self.id,
				'mark_so_as_canceled': True,
				'default_email_layout_xmlid': "mail.mail_notification_layout_with_responsible_signature",
				'model_description': self.with_context(lang=lang).type_name,
			}

			for line in self.order_line:
				if line.material_id:
					line.material_id.unlink()

			return {
				'name': _('Cancel %s', self.type_name),
				'view_mode': 'form',
				'res_model': 'sale.order.cancel',
				'view_id': self.env.ref('sale.sale_order_cancel_view_form').id,
				'type': 'ir.actions.act_window',
				'context': ctx,
				'target': 'new'
			}
		else:
			return self._action_cancel()

	def _reallocate_soft_reservations(self, product_ids):
		for p in product_ids:
			reserves = self.env['xf.soft.reservation'].sudo().search([
				('product_id', '=', p.id),
				('status', 'in', ['reserved', 'waiting', 'partial'])
			], order='sequence asc, id asc')
			
			for i, r in enumerate(reserves, 1):
				r.sequence = i
				
			total_reserved = sum(reserves.mapped('reserve_qty'))
			available_stock = p.qty_available - total_reserved
			
			if available_stock > 0:
				for r in reserves:
					if r.queue_qty > 0 and available_stock > 0:
						fulfill_qty = min(r.queue_qty, available_stock)
						old_reserve = r.reserve_qty
						old_queue = r.queue_qty

						r.reserve_qty += fulfill_qty
						r.queue_qty -= fulfill_qty
						available_stock -= fulfill_qty
						
						# Log history & notify salesperson
						def fmt_qty(qty):
							return int(qty) if qty == int(qty) else round(qty, 2)
						
						uom_name = r.uom_id.name if r.uom_id else p.uom_id.name
						history_desc = f"Stock reallocated from quantity decrease / release. Reserve qty increased from {fmt_qty(old_reserve)} {uom_name} to {fmt_qty(r.reserve_qty)} {uom_name}. Queue qty decreased from {fmt_qty(old_queue)} {uom_name} to {fmt_qty(r.queue_qty)} {uom_name}."
						
						self.env['xf.soft.reservation.history'].sudo().create({
							'reservation_id': r.id,
							'action_type': 'updated',
							'description': history_desc,
							'user_id': self.env.user.id,
							'recipient_id': r.salesperson_id.id
						})
						
						if r.salesperson_id and r.salesperson_id.partner_id:
							partner = r.salesperson_id.partner_id
							msg = f"Your soft reservation for {p.name} on order {r.order_id.name if r.order_id else 'Unknown'} was partially/fully fulfilled by stock reallocation. Reserved qty increased by {fmt_qty(fulfill_qty)}."
							self.env['mail.message'].sudo().create({
								'body': msg,
								'subtype_id': self.env.ref("mail.mt_note").id,
								'model': 'sale.order',
								'res_id': r.order_id.id if r.order_id else False,
								'partner_ids': [(4, partner.id)],
								'message_type': 'notification',
								'record_name': r.order_id.name if r.order_id else ''
							})
							
							# Send real-time bus notification!
							self.env['bus.bus'].sudo()._sendone(
								partner, 'simple_notification', {
									'title': "Soft Reservation Reallocated",
									'message': msg,
									'type': 'success',
									'sticky': True
								}
							)

						if r.queue_qty == 0:
							r.po_details = False
							r.eta_date = False
							if r.order_id.picking_ids:
								for picking in r.order_id.picking_ids.filtered(lambda pick: pick.state not in ['done', 'cancel']):
									picking.action_assign()
		
	def _action_cancel(self):
		self = self.with_context(skip_tax_validation=True)
		for record in self:
			record.so_state = 'draft'
			record.locked = False
			mail_activities = self.env['mail.activity'].sudo().search([('res_id', '=', record.id), ('res_model', '=', 'sale.order')])
			mail_activities.with_context(force_unlink=True).unlink()
		

			for line in record.order_line:
				if line.material_id:
					line.material_id.unlink()
		return super(SaleOrder, self.with_context(disable_cancel_from_so=True))._action_cancel()
		
	# def _action_cancel(self):
	#     inv = self.invoice_ids.filtered(lambda inv: inv.state == 'draft')
	#     inv.button_cancel()
		
	#     self.locked = False
		
	#     mail_activities = self.env['mail.activity'].sudo().search([('res_id','=',self.id), ('res_model', '=', 'sale.order')])
	#     mail_activities.with_context(force_unlink=True).unlink()

	#     return self.write({'state': 'cancel'})
 
	def _check_onhand_stock(self, order):
		today = datetime.now()
		formatted_date = today.strftime("%d %b %Y")
		details = Markup(
			"<p>Confirmed by: %s</p><p>The stock of the product(s) below has run out as of %s:</p>" % (
				self.env.user.name, str(formatted_date)
			)
		)
		outofstock_lines = self.env['stock.quant']

		product_list = []
		for line in order.order_line:
			quants = self.env['stock.quant'].sudo().search([
				('product_id','=',line.product_id.id),
				('location_id','=',order.warehouse_id.lot_stock_id.id),
				('company_id','=',self.env.company.id)
			])
			qty_available = 0
			if quants:
				for quant in quants:
					qty_available += quant.inventory_quantity_auto_apply
			if qty_available == 0 or line.product_uom_qty > qty_available:
				outofstock_lines += quants
				product_list.append(f"- {line.product_id.product_tmpl_id.name}")
				
		if product_list:
			details += Markup("<br>".join(product_list))

		if outofstock_lines and len(outofstock_lines) > 0:
			order.message_post(body=details, subtype_id=self.env.ref("mail.mt_note").id)
		return


	def _prepare_invoice(self):
		values = {
			'ref': self.client_order_ref or '',
			'move_type': 'out_invoice',
			# 'narration': self.note,
			'currency_id': self.currency_id.id,
			'campaign_id': self.campaign_id.id,
			'medium_id': self.medium_id.id,
			'source_id': self.source_id.id,
			'team_id': self.team_id.id,
			'partner_id': self.partner_invoice_id.id,
			'partner_shipping_id': self.partner_shipping_id.id,
			'fiscal_position_id': (self.fiscal_position_id or self.fiscal_position_id._get_fiscal_position(self.partner_invoice_id)).id,
			'invoice_origin': self.name,
			'invoice_payment_term_id': self.payment_term_id.id,
			'invoice_user_id': self.user_id.id,
			'payment_reference': self.reference,
			'transaction_ids': [Command.set(self.transaction_ids.ids)],
			'company_id': self.company_id.id,
			'invoice_line_ids': [],
			'user_id': self.user_id.id,
			'sale_id': self.id,
			'jobsite_address': self.partner_shipping_id.contact_address_complete,
			'delivery_address': self.delivery_address,
			'attention': self.attention,
			'other_user_ids': self.other_user_ids.ids,
		}

		if self.jobsite_address:
			values = {
				'ref': self.client_order_ref or '',
				'move_type': 'out_invoice',
				# 'narration': self.note,
				'currency_id': self.currency_id.id,
				'campaign_id': self.campaign_id.id,
				'medium_id': self.medium_id.id,
				'source_id': self.source_id.id,
				'team_id': self.team_id.id,
				'partner_id': self.partner_id.id,
				'partner_shipping_id': self.partner_shipping_id.id,
				'fiscal_position_id': (self.fiscal_position_id or self.fiscal_position_id._get_fiscal_position(self.partner_invoice_id)).id,
				'invoice_origin': self.name,
				'invoice_payment_term_id': self.payment_term_id.id,
				'invoice_user_id': self.user_id.id,
				'payment_reference': self.reference,
				'transaction_ids': [Command.set(self.transaction_ids.ids)],
				'company_id': self.company_id.id,
				'invoice_line_ids': [],
				'user_id': self.user_id.id,
				'sale_id': self.id,
				'jobsite_address': self.jobsite_address,
				'delivery_address': self.delivery_address,
				'attention': self.attention,
				'other_user_ids': self.other_user_ids.ids,
			}

		if self.journal_id:
			values['journal_id'] = self.journal_id.id
		return values

	def action_combine_topup_product(self):
		for order in self:
			if order.is_topup_partial:
				order.is_topup_partial = False

			if not order.xf_topup_product_partial_ids:
				raise ValidationError("Add On Product not found!")

			for ln in order.xf_topup_product_partial_ids:
				self.env['sale.order.line'].create({
					'product_id': ln.product_id.id,
					'product_uom': ln.product_uom.id,
					'product_uom_qty': ln.quantity,
					'price_unit': ln.price_unit,
					'order_id': order.id,
					'qty_invoiced': 1
				})

			for inv in order.invoice_ids:
				if inv.payment_state == 'partial':
					invoice_line_ids = []
					for inv_line in inv.invoice_line_ids:
						invoice_line_ids.append(inv_line.id)

					values = {}
					for topline in order.xf_topup_product_partial_ids:
						values = {
							'product_id': topline.product_id.id,
							'product_uom_id': topline.product_uom.id,
							'quantity': topline.quantity,
							'price_unit': topline.price_unit,
							'sale_line_ids': topline.sale_line_ids,
							'move_id': inv.id,
						}

					payment = self.env['account.payment'].search([('move_id','=',inv.id)], limit=1)

					inv.button_cancel()
					inv.button_draft()
					new_line = self.env['account.move.line'].create(values)
					inv.invoice_line_ids |= new_line
					inv.action_post()
					# lines = inv.invoice_line_ids.filtered(lambda x: x.id in invoice_line_ids)
					for line in inv.invoice_line_ids:
						if line.id in invoice_line_ids:
							inv.js_assign_outstanding_line(line.id)

		return

	def action_split_topup_product(self):
		for order in self:
			if order.is_topup_partial:
				order.is_topup_partial = False

			order_line = []
			for ln in order.xf_topup_product_partial_ids:
				lines = {
					'product_id': ln.product_id.id,
					'product_uom': ln.product_uom.id,
					'product_uom_qty': ln.quantity,
					'price_unit': ln.price_unit,
				}
				order_line.append((0,0,lines))
			new_sale = self.env['sale.order'].create({
				'partner_id': order.partner_id.id,
				'partner_invoice_id': order.partner_invoice_id.id,
				'partner_shipping_id': order.partner_shipping_id.id,
				'xf_contractor_id': order.xf_contractor_id.id,
				'survey_date': order.survey_date,
				'delivery_date': order.delivery_date,
				'installation_date': order.installation_date,
				'driver_id': order.driver_id.id,
				'surveyor_id': order.surveyor_id.id,
				'installer_ids': order.installer_ids,
				'date_order': order.date_order,
				'exchange_order_id': order.id,
				'order_line': order_line,
				'floor_uneven': order.floor_uneven
			})
			new_sale.action_confirm()
			new_sale._create_invoices()
		return
	
	def action_save_instruction(self, instruction_text):
		self.env['xf.instruction'].sudo().create({
			'sale_id': self.id,
			'instruction_text': instruction_text,
			'user_id': self.env.user.id,
		})

	def action_set_related_model_instruction_note(self):
		"""
		Send the instructions from the sale order to the related models
		"""
		sale_id_xf_instruction_ids = self.xf_instruction_ids
		selected_survey = self.survey_id
		selected_pickings = self.picking_ids
		selected_tasks = self.tasks_ids

		if self.is_topup_order:
			selected_tasks = self.topup_sale_id.tasks_ids

		message = ""

		for instruction in sale_id_xf_instruction_ids:
			if instruction.instruction_text:
				singapore_tz = pytz.timezone('Asia/Singapore')
				create_date = instruction.create_date.astimezone(singapore_tz).strftime('%Y-%m-%d %H:%M:%S')
				message += f"[{create_date}] {instruction.user_id.name}: {instruction.instruction_text} <br/>\n"

		if selected_survey:
			selected_survey.action_send_instruction(message)
		if selected_pickings:
			selected_pickings.action_send_instruction(message)
		if selected_tasks:
			selected_tasks.action_send_instruction(message)
		
		return message
   
	def action_send_instruction(self):
		return self.action_set_related_model_instruction_note()
 
	def copy_data(self, default=None):
		if default is None:
			default = {}
		if 'order_line' not in default:
			default['order_line'] = [
				Command.create(line.copy_data()[0])
				for line in self.order_line.filtered(lambda l: not l.is_downpayment)
			]

		if self.is_self_collect == True:
			default['jobsite_address'] = ''
			default['delivery_address'] = ''

		default['move_line_check'] = False
		default['is_credit_limit_approved'] = False
		default['is_rebate'] = False
		default['is_self_collect'] = False
		default['quotation_number'] = False
		default['out_of_stock'] = False
		for line_data in default['order_line']:
			line_data[2]['out_of_stock'] = False
			line_data[2]['is_self_collect'] = False
			line_data[2]['self_collect_qty'] = 0
			line_data[2]['product_state'] = 'order'
			line_data[2]['reserve_date'] = False

		return super().copy_data(default)

	def get_ordered_and_delivered_product(self, product_id):
		ordered_product = 0
		delivered_product = 0
		for order_line in self.order_line:
			if order_line.product_id.id == product_id:
				ordered_product += order_line.product_uom_qty
				delivered_product += order_line.qty_delivered

		return {
			'ordered': ordered_product, 
			'delivered': delivered_product
		}
	
	def action_change_tnc(self):
		return {
			'name': 'Change Terms and Conditions',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.change.tnc.wizard',
			'view_mode': 'form',
			'target': 'new',
		}
	
	def _get_grouped_lines(self):
		self.ensure_one()
		processed_line_ids = set()
		herringbone_by_product = defaultdict(list)
		raw_groups = []
		current_main = None

		def is_herringbone(line):
			return line.supply_install_id and 'HERRINGBONE' in line.supply_install_id.name.upper()

		for idx, line in enumerate(self.order_line):
			if line.id in processed_line_ids:
				continue
			if not line.optional_from_popover:
				current_main = {'main': line, 'addons': [], 'index': idx}
				raw_groups.append(current_main)
			elif current_main:
				current_main['addons'].append(line)
			processed_line_ids.add(line.id)

		temp_result = []

		for group in raw_groups:
			main_line = group['main']
			if is_herringbone(main_line) and main_line.product_state != 'cancel':
				key = (main_line.product_id.product_tmpl_id.id, main_line.supply_install_id.id)
				herringbone_by_product[key].append(group)
			elif not is_herringbone(main_line):
				temp_result.append(group)

		for group_list in herringbone_by_product.values():
			if not group_list:
				continue

			origin_line = group_list[0]['main']
			idx = group_list[0]['index']
			origin_uom_cat = origin_line.product_uom.category_id
			
			qty_total = 0.0
			subtotal_total = 0.0
			
			names = set() 
			merged_addons = []

			for g in group_list:
				qty_total += g['main'].product_uom_qty
				subtotal_total += g['main'].price_subtotal
				names.add(g['main'].name)
				
				for addon in g['addons']:
					is_same_uom_category = addon.product_uom.category_id == origin_uom_cat
					
					if is_herringbone(addon) and is_same_uom_category:
						qty_total += addon.product_uom_qty
						subtotal_total += addon.price_subtotal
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
				'override_discount': origin_line.discount or 0,
				'override_name': merged_name,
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
				total_qty = sum(g['main'].product_uom_qty for g in non_lumpsum_groups)
				
				for group in non_lumpsum_groups:
					line_qty = group['main'].product_uom_qty
					if total_qty > 0:
						proportional_amount = (line_qty / total_qty) * lumpsum_total
						proportional_unit_price = proportional_amount / line_qty if line_qty > 0 else 0
						
						group['override_subtotal'] = proportional_amount
						group['override_unit_price'] = proportional_unit_price
						group['override_discount'] = 0
			
			return non_lumpsum_groups

		return temp_result

	def _get_invoiceable_lines(self, final=False):
		date_from = fields.Date.today()
		res = SaleOrderCore._get_invoiceable_lines(self, final=final)
		res = res.filtered(lambda l: not l.recurring_invoice or l.order_id.subscription_state == '7_upsell')
		automatic_invoice = self.env.context.get('recurring_automatic')

		invoiceable_line_ids = []
		downpayment_line_ids = []
		pending_section = None
		for line in self.order_line:
			if line.display_type == 'line_section':
				# Only add section if one of its lines is invoiceable
				pending_section = line
				continue

			if line.state not in ('sale', 'draft'):
				continue

			if automatic_invoice:
				# We don't invoice line before their SO's next_invoice_date
				line_condition = line.order_id.next_invoice_date and line.order_id.next_invoice_date <= date_from and line.order_id.start_date and line.order_id.start_date <= date_from
			else:
				# We don't invoice line past their SO's end_date
				line_condition = not line.order_id.end_date or (line.order_id.next_invoice_date and line.order_id.next_invoice_date < line.order_id.end_date)

			line_to_invoice = False
			if line in res:
				# Line was already marked as to be invoiced
				line_to_invoice = True
			elif line.order_id.subscription_state == '7_upsell':
				# Super() already select everything that is needed for upsells
				line_to_invoice = False
			elif line.display_type or not line.recurring_invoice:
				# Avoid invoicing section/notes or lines starting in the future or not starting at all
				line_to_invoice = False
			elif line_condition:
				if(
					line.product_id.invoice_policy == 'order'
					and line.order_id.subscription_state != '5_renewed'
				):
					# Invoice due lines
					line_to_invoice = True
				elif (
					line.product_id.invoice_policy == 'delivery'
					and not float_is_zero(
						line.qty_delivered,
						precision_rounding=line.product_id.uom_id.rounding,
					)
				):
					line_to_invoice = True

			if line_to_invoice:
				if line.is_downpayment:
					# downpayment line must be kept at the end in its dedicated section
					downpayment_line_ids.append(line.id)
					continue
				if pending_section:
					invoiceable_line_ids.append(pending_section.id)
					pending_section = False
				invoiceable_line_ids.append(line.id)

		return self.env["sale.order.line"].browse(invoiceable_line_ids + downpayment_line_ids)
	
	def cron_update_quotation_invoice_status(self):
		quotations = self.env['sale.order'].search([
			('state', '=', 'sale'),
			('invoice_status', '!=', 'invoiced'),
		])

		for order in quotations:
			if order.order_line:
				order.order_line._compute_qty_invoiced()
				order.order_line._compute_invoice_status()			
			order._compute_invoice_status()

	@api.model
	def cron_notify_old_reserved_orders(self):

		cutoff = fields.Datetime.now() - timedelta(days=30)

		orders = self.search([
			('reserve_state', '=', 'reserve'),
			('create_date', '<=', cutoff),
			('state', '!=', 'cancel'),
			'|',
				('so_state', '!=', 'done'),
				('so_state', '=', False),
		])

		for order in orders:

			message = (
				f"Quotation/Order {order.name} has been in RESERVE state for more than 30 days "
				f"(created {order.create_date.strftime('%Y-%m-%d %H:%M:%S')}). Please review."
			)

			for user in order.other_user_ids:
				try:
					order.sudo().activity_schedule(
						summary=_("Reserved more than 30 days"),
						note=message,
						user_id=user.id,
					)
				except Exception:
					self.env['mail.activity'].sudo().create({
						'res_model_id': self.env.ref('sale.model_sale_order').id,
						'res_id': order.id,
						'user_id': user.id,
						'summary': 'Reserved >30 days',
						'note': message,
					})

		return True

	@api.depends('picking_ids.state')
	def _compute_delivery_orders(self):
		for order in self:
			order.delivery_orders = order.picking_ids.filtered(lambda p: p.state != 'cancel')
			
	def action_archive(self):
		for order in self:
			if order.state != 'cancel':
				raise UserError("Only cancelled orders can be archived.")
		return super(SaleOrder, self).action_archive()
	# def _update_is_floor_uneven(self):
	# 	if not self.is_floor_uneven:
	# 		project_task_ids = self.env['project.task'].search([
	# 			('sale_order_id', '=', self.id),
	# 			('is_floor_uneven', '=', True)
	# 		])
			
	# 		if project_task_ids:
	# 			self.with_context(skip_site_survey_update_floor_uneven=True).write({
	# 				'is_floor_uneven': True
	# 			})
	# 			return
			
	# 		stock_picking_ids = self.env['stock.picking'].search([
	# 			('sale_id', '=', self.id),
	# 			('is_floor_uneven', '=', True)
	# 		])

	# 		if stock_picking_ids:
	# 			self.with_context(skip_site_survey_update_floor_uneven=True).write({
	# 				'is_floor_uneven': True
	# 			})
	# 			return
			
	# 		site_survey_ids = self.env['xf.site.survey'].search([
	# 			('sale_id', '=', self.id),
	# 			('is_floor_uneven', '=', True)
	# 		])

	# 		if site_survey_ids:
	# 			self.with_context(skip_site_survey_update_floor_uneven=True).write({
	# 				'is_floor_uneven': True
	# 			})
	# 			return
	# 	else:
	# 		self.with_context(skip_site_survey_update_floor_uneven=True).write({
	# 			'is_floor_uneven': False
	# 		})

	def action_link_work_order(self):
		self.ensure_one()
		Task = self.env['project.task']

		tasks = Task.search([
			('origin_sale_order_id', '=', self.id),
			('sale_order_id', '=', False),
		])
		if tasks:
			sale_line = self.order_line.filtered(lambda l: l.product_template_id.id == int(
				self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id')
			))[:1]

			vals = {
				'sale_order_id': self.id,
				'partner_id': self.partner_id.id,
			}

			if sale_line:
				vals['sale_line_id'] = sale_line.id

			tasks.write(vals)
			self._compute_tasks_ids()
			return {'type': 'ir.actions.client', 'tag': 'reload'}

		return {
			'type': 'ir.actions.client',
			'tag': 'display_notification',
			'params': {
				'title': 'Link Work Order',
				'message': f'No matching tasks found for {self.name}.',
				'type': 'warning',
			}
		}

	def _compute_received_amount(self):
		self.ensure_one()

		invoices = self.invoice_ids.filtered(lambda inv: inv.state == 'posted' and inv.payment_state == 'paid')

		return sum(inv.amount_total_signed for inv in invoices)

	@api.depends('referrer_id', 'commission_plan_id', 'order_line', 'invoice_ids.payment_state')
	def _compute_commission(self):
		for so in self:
			plan = so.commission_plan_id

			if not plan or plan.commission_type != 'salesperson' or not so.referrer_id:
				so.commission = 0
				continue

			received_amount = so._compute_received_amount()

			commission = 0

			for rule in plan.xf_commission_rule_percentage_ids:
				if (
					received_amount >= rule.min_amount
					and (rule.max_amount == 0 or received_amount <= rule.max_amount)
				):
					commission += received_amount * rule.percentage

			so.commission = commission
			so.referral_fee = commission

	@api.depends('tasks_ids.installer_ids')
	def _compute_installer_ids(self):
		for so in self:
			if so.tasks_ids:
				for task in so.tasks_ids:
					values = task._get_installer_values()
					so.xf_contractor_id = values['xf_contractor_id']
					so.installer_ids = values['installer_ids']
			else:
				so.xf_contractor_id = False
				so.installer_ids = False

	def action_change_customer(self):
		self.ensure_one()
		return {
			'type': 'ir.actions.act_window',
			'name': 'Change Customer',
			'res_model': 'xf.change.customer.wizard',
			'view_mode': 'form',
			'target': 'new',
			'context': {
				'default_sale_order_id': self.id,
				'default_partners_domain': self.partners_domain.ids,
				'is_from_sale': True,
				'xf_filter_salesperson': True,
				'res_partner_search_mode': 'customer',
				'show_address': 1,
				'show_vat': True,
				'show_parent': 1,
				'active_model': 'sale.order',
				'active_id': self.id,
				'active_ids': [self.id],
			}
		}

	def _process_auto_invoice(self, invoice):
		invoice.action_post()
		if invoice.state == 'posted':
			self._update_next_invoice_date()
		return

	@api.constrains('order_line', 'amount_untaxed', 'state')
	def _check_subscription_validity_after_changes(self):
		for record in self:
			if not record.plan_id:
				continue 
			if not record.is_subscription:
				continue
			if record.state != 'sale':
				continue
				
			if record.plan_id and record.state == 'sale' and record.is_subscription:
				if record.currency_id.compare_amounts(record.amount_untaxed, 0.0) == 0:
					raise ValidationError(_("A subscription cannot operate with a total amount of zero. Please ensure the order has a product or a valid price."))

	@api.depends('order_line.product_id.project_id')
	def _compute_tasks_ids(self):
		tasks_per_so = self.env['project.task']._read_group(
			domain=['&', ('project_id', '!=', False), '|', ('sale_line_id', 'in', self.order_line.ids), ('sale_order_id', 'in', self.ids)],
			groupby=['sale_order_id'],
			aggregates=['id:recordset', '__count']
		)
		so_with_tasks = self.env['sale.order']
		for order, tasks_ids, tasks_count in tasks_per_so:
			if order:
				order = order.with_context(skip_tax_validation=True)
				order.tasks_ids = tasks_ids
				order.tasks_count = tasks_count
				so_with_tasks += order
			else:
				# tasks that have no sale_order_id need to be associated with the SO from their sale_line_id
				for task in tasks_ids:
					task_so = task.sale_line_id.order_id
					task_so.with_context(skip_tax_validation=True).write({
						'tasks_ids': [Command.link(task.id)]
					})
					task_so.tasks_count += 1
					so_with_tasks += task_so
		remaining_orders = self - so_with_tasks
		if remaining_orders:
			remaining_orders.tasks_ids = [Command.clear()]
			remaining_orders.tasks_count = 0

	@api.depends('user_id', 'company_id')
	def _compute_warehouse_id(self):
		for order in self:
			order_ctx = order.with_context(skip_tax_validation=True)
			
			default_warehouse_id = self.env['ir.default'].with_company(
				order.company_id.id)._get_model_defaults('sale.order').get('warehouse_id')
			
			if order.state in ['draft', 'sent'] or not order.ids:
				if default_warehouse_id is not None:
					order_ctx.warehouse_id = default_warehouse_id
				else:
					order_ctx.warehouse_id = order.user_id.with_company(order.company_id.id)._get_default_warehouse_id()


	def action_set_bring_together(self):
		bring_together_line_ids_array = []

		for sol in self.order_line.filtered(lambda l: l.product_template_id.detailed_type == 'product'):
			reference_uom_id = sol.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]

			bring_together_line_ids_array.append((0, 0, {
				'is_bring_together': sol.is_bring_together,
				'sale_order_line_id': sol.id,
				'product_tmpl_id': sol.product_template_id.id,
				'quantity': sol.product_uom_qty,
				'uom_id': sol.product_uom.id,
				'quantity_reference': sol.product_uom._compute_quantity(sol.product_uom_qty, reference_uom_id),
				'uom_reference_id': reference_uom_id.id,
				'bring_together_quantity': sol.bring_together_quantity,
				'xf_project_subtask_ids': [(6, 0, sol.xf_project_subtask_ids.ids)],
			}))

		tasks = self.env['project.task'].search([('sale_order_id', '=', self.id)])
		task_id = tasks[0].id if len(tasks) == 1 else False
		bring_together_wizard = self.env['xf.sale.order.bring.together.wizard'].create({
			'xf_sale_order_bring_together_line_wiz_ids': bring_together_line_ids_array,
			'sale_order_id': self.id,
			'task_id': task_id,
		})

		return {
			'type': 'ir.actions.act_window',
			'name': 'Bring Together',
			'res_model': 'xf.sale.order.bring.together.wizard',
			'view_mode': 'form',
			'target': 'new',
			'views': [(False, 'form')],
			'res_id': bring_together_wizard.id
		}

	@api.depends('order_line.is_bring_together')
	def _compute_is_bring_together(self):
		for rec in self:
			rec.is_bring_together = any(line.is_bring_together for line in rec.order_line)

	def action_confirm_planning(self):
		Planning = self.env['planning.slot'].sudo()
		company = self.env.company

		for rec in self:
			if not rec.delivery_date:
				raise UserError("Delivery Date (From) is required before confirming planning.")

			have_schedules = Planning.search([('sale_id', '=', rec.id)])
			schedule_data = [
				('Delivery Date',      rec.delivery_date,      rec.delivery_date_to,      'delivery'),
				('Screeding Date',     rec.screeding_date,     rec.screeding_date_to,     'screeding'),
				('Leveling Date',      rec.leveling_date,      rec.leveling_date_to,      'leveling'),
				('Dismantle Date',     rec.dismantle_date,     rec.dismantle_date_to,     'dismantle'),
				('Installation Date',  rec.installation_date,  rec.installation_date_to,  'installation'),
				('Clear Rubbish Date', rec.clear_rubbish_date, rec.clear_rubbish_date_to, 'clear'),
			]
			if rec.is_self_collect:
				schedule_data = [s for s in schedule_data if s[3] != 'delivery']

			existing_types = set(have_schedules.mapped('date_type'))
			filled_types   = {s[3] for s in schedule_data if s[1] or s[2]}
			missing_types  = filled_types - existing_types
			remove_types   = (existing_types - filled_types) - {'touch_up', 'repair'}

			if remove_types and not self.env.context.get('from_generate_planning'):
				plans = have_schedules.filtered(lambda p: p.date_type in remove_types)
				subtasks = plans.mapped('subtask_id')
				for subtask in subtasks:
					subtask.sudo().action_cancel()
					subtask.sudo().unlink()
				plans_without_subtasks = plans.filtered(lambda p: not p.subtask_id)
				if plans_without_subtasks:
					plans_without_subtasks.sudo().unlink()

			lines = []
			if missing_types:
				for type_name, date_from, date_to, date_type in schedule_data:
					if date_type not in missing_types:
						continue
					if date_type in ('touch_up', 'repair'):
						continue
					str_from = date_from.strftime('%d/%m/%Y %H:%M:%S') if date_from else False
					str_to   = date_to.strftime('%d/%m/%Y %H:%M:%S')   if date_to   else False
					reference = (
						f"{str_from} -> {str_to}" if str_from and str_to
						else str_from or str_to or '-'
					)
					selected_date = (
						False if (str_from and str_to)
						else date_from or date_to
					)
					lines.append((0, 0, {
						'type':          type_name,
						'reference':     reference,
						'selected_date': selected_date,
						'date_type':     date_type,
						'hours_from': company.planning_hours,
						'hours_to': company.planning_hours_to
					}))

			if have_schedules and not missing_types and not self.env.context.get('from_generate_planning'):
				for sch in have_schedules.exists():
					if sch.is_delivery and sch.picking_id:
						sch.onchange_picking()
					if sch.is_installation and sch.task_id:
						sch.onchange_task()

			if lines:
				return {
					'name': 'Assign Schedule',
					'type': 'ir.actions.act_window',
					'res_model': 'xf.assign.schedule.wizard',
					'view_mode': 'form',
					'target': 'new',
					'context': {
						'default_line_ids': lines,
						'missing_records':  True,
						'dialog_class': 'no-close-btn',
						'from_generate_planning': self.env.context.get('from_generate_planning') if self.env.context.get('from_generate_planning') else False
					}
				}


	def action_generate_planning(self):
		self.ensure_one()
		Planning = self.env['planning.slot'].sudo()
		company = self.env.company
		rec = self
		if not rec.delivery_date:
			raise UserError("Delivery Date (From) is required before confirming planning.")

		have_schedules = Planning.search([('sale_id', '=', rec.id)])
		schedule_data = [
			('Delivery Date',      rec.delivery_date,      rec.delivery_date_to,      'delivery'),
			('Screeding Date',     rec.screeding_date,     rec.screeding_date_to,     'screeding'),
			('Leveling Date',      rec.leveling_date,      rec.leveling_date_to,      'leveling'),
			('Dismantle Date',     rec.dismantle_date,     rec.dismantle_date_to,     'dismantle'),
			('Installation Date',  rec.installation_date,  rec.installation_date_to,  'installation'),
			('Clear Rubbish Date', rec.clear_rubbish_date, rec.clear_rubbish_date_to, 'clear'),
		]

		existing_types = set(have_schedules.mapped('date_type'))
		filled_types   = {s[3] for s in schedule_data if s[1] or s[2]}
		missing_types  = filled_types - existing_types
		if not missing_types:
			raise UserError("All planning already created!")
		return self.with_context(from_generate_planning=True).action_confirm_planning()
			


	def xtf_action_confirm(self):
		Planning = self.env['planning.slot'].sudo()
		company = self.env.company

		for rec in self:
			if not rec.delivery_date:
				raise UserError("Delivery Date (From) is required before confirming planning.")

			booking_role_ids = []
			if company.book_role_id:
				booking_role_ids.append(company.book_role_id.id)
			
			literal_booking_role = self.env['planning.role'].sudo().search([('name', '=', 'Booking')], limit=1)
			if literal_booking_role:
				booking_role_ids.append(literal_booking_role.id)

			if not booking_role_ids:
				booking_role_ids = [0]

			book_slots_to_remove = Planning.sudo().search([
				('sale_id', '=', rec.id),
				('role_id', 'in', booking_role_ids),
				('date_type', 'not in', ['touch_up', 'repair']),
			])
			
			if book_slots_to_remove:
				book_slots_to_remove.sudo().unlink()

			rec.with_context(confirm_sales_order=True).sudo().action_confirm()
			return self._validation_soft_reservation(rec)


	@api.depends('floor_plan_image_ids')
	def _compute_has_floor_plan(self):
		for rec in self:
			rec.has_floor_plan = bool(rec.floor_plan_image_ids)

	@api.depends('internal_note')
	def _compute_has_internal_note(self):
		for rec in self:
			raw_text = tools.html2plaintext(rec.internal_note or '')
			rec.has_internal_note = bool(raw_text and raw_text.strip())

	def action_booking_planning(self):
		self.ensure_one()
		if self.planning_count > 0:
			raise ValidationError("This Sales Order already has planning slots. You cannot create duplicate bookings.")

		wizard_lines = []
		dates_to_process = [
			('delivery_date',      'Delivery Date'),
			('leveling_date',      'Leveling Date'),
			('dismantle_date',     'Dismantle Date'),
			('screeding_date',     'Screeding Date'),
			('installation_date',  'Installation Date'),
			('clear_rubbish_date', 'Clear Rubbish Date'),
		]

		is_special = self.is_touch_up_order or self.is_repair_order
		if is_special:
			special_label = 'Touch Up Date' if self.is_touch_up_order else 'Repair Date'
			dates_to_process.append(('date_order', special_label))

		for field_name, label in dates_to_process:
			if self.is_touch_up_order and label == 'Delivery Date':
				continue
			
			start_dt = getattr(self, field_name)
			if start_dt:
				end_dt_attr = field_name + '_to'
				end_dt = getattr(self, end_dt_attr, False) if field_name != 'date_order' else False
				
				# Susun teks From -> To
				# Catatan: Jika ini datetime, formatnya akan tampil dalam UTC kecuali di-convert
				if end_dt:
					reference_str = f"{start_dt} -> {end_dt}"
				else:
					reference_str = f"{start_dt}"

				wizard_lines.append((0, 0, {
					'type': label,
					'reference': reference_str
				}))

		if not wizard_lines:
			raise ValidationError("Please fill at least one schedule date before booking!")

		wizard = self.env['xf.booking.confirmation.wizard'].create({
			'sale_order_id': self.id,
			'line_ids': wizard_lines
		})

		return {
			'name': 'Confirm Booking Schedule',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.booking.confirmation.wizard',
			'res_id': wizard.id,
			'view_mode': 'form',
			'target': 'new',
		}

	def action_unbooking_planning(self):
		booking_role = self.env['planning.role'].sudo().search([('name', '=', 'Booking')], limit=1)
		
		if not booking_role:
			raise ValidationError("Planning Role 'Booking' not found. Nothing to delete based on this role.")

		for record in self:
			slots_to_delete = self.env['planning.slot'].sudo().search([
				('sale_id', '=', record.id),
				('role_id', '=', booking_role.id)
			])

			if not slots_to_delete:
				raise ValidationError("No booking schedules found to delete.")
			record.is_booking_locked = False
			slots_to_delete.unlink()
			
			record.message_post(body="All booking schedules with role 'Booking' have been deleted.")

		return True

	@api.depends('has_internal_note', 'xf_instruction_ids')
	def _compute_show_notes_red_dot(self):
		for record in self:
			record.show_notes_red_dot = record.has_internal_note or bool(record.xf_instruction_ids)

class SaleOrderLine(models.Model):
	_inherit = 'sale.order.line'

	product_updatable = fields.Boolean(compute='_compute_product_updatable')

	@api.depends('state', 'qty_delivered', 'qty_invoiced', 'qty_to_invoice', 'invoice_status', 'move_ids')
	def _compute_product_updatable(self):
		for line in self:
			if line.state == 'sale':
				line.product_updatable = not any(m.state == 'done' for m in line.move_ids)
			else:
				line.product_updatable = line.state in ('draft', 'sent') and not line.move_ids

	xf_project_subtask_ids = fields.Many2many(
		'xf.project.subtask',
		'xf_project_subtask_sale_order_line_rel',
		'sale_order_line_id',
		'subtask_id',
		string='Sub-tasks',
	)
	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	supply_type = fields.Selection(related="supply_type_id.supply_type", string="Supply Type Selection")
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type', default=lambda self: self._get_default_installation())
	is_supply_and_install = fields.Boolean('Is Supply and Install', compute="_compute_is_supply_and_install", store=True)
	line_reason = fields.Text('Reason')
	purchase_line_id = fields.Many2one('purchase.order.line', 'Purchase Line')
	soft_reservation_id = fields.Many2one('xf.soft.reservation', string="Soft Reservation", compute='_compute_soft_reservation_id', store=False)

	def _compute_soft_reservation_id(self):
		for line in self:
			line_origin_id = line._origin.id if line._origin else line.id
			resv = self.env['xf.soft.reservation'].search([('sale_line_id', '=', line_origin_id)], limit=1)
			line.soft_reservation_id = resv.id if resv else False
	purchase_qty = fields.Float('Purchase Qty')
	purchase_due_qty = fields.Float('Purchase Due Qty')
	team_id = fields.Many2one('crm.team', 'Sales Team', related="order_id.team_id")
	price_unit = fields.Float(
		string="Unit Price",
		compute='_compute_price_unit',
		digits='Product Price',
		store=True, readonly=False, required=True, precompute=True, copy=True, force_save=True)
	product_template_id = fields.Many2one(
		string="Product Template",
		comodel_name='product.template',
		compute='_compute_product_template_id',
		readonly=False,
		search='_search_product_template_id', copy=True, store=True, force_save="1")
	product_id = fields.Many2one(
		comodel_name='product.product',
		string="Product",
		change_default=True, ondelete='restrict', index='btree_not_null', copy=True)
	product_uom = fields.Many2one(
		comodel_name='uom.uom',
		string="Unit of Measure",
		compute='_compute_product_uom',
		store=True, readonly=False, precompute=True, ondelete='restrict',
		domain="[('category_id', '=', product_uom_category_id)]")
	is_less_pricelist = fields.Boolean('Is Less Pricelist', default=False)
	product_ids = fields.Many2many('product.template', 'product_tmpl_sol_rel','producttmpl_id','sol_id', string="Products", readonly=True, compute="_compute_installation_type")
	installation_type_ids = fields.Many2many('xf.installation.type', 'xf_installation_type_saleline_rel', 'xf_installation_type_id','saleline_id', string="Installation Types", related="product_template_id.installation_type_ids")
	area = fields.Char('Area')
	is_self_collect = fields.Boolean('Is Self Collect',compute='_compute_self_collect_line', store=True)
	self_collect_qty = fields.Float('Self Collect Qty', inverse="_set_location")
	sqft = fields.Float(string='Sqft', compute="_compute_sqft", readonly=False, store=True)
	categ_id = fields.Many2one('product.category', string="Product Category", related="product_template_id.categ_id")
	box = fields.Float(string='Box')
	product_delivery_date = fields.Datetime('Delivery Date', compute="_compute_product_delivery_date", store=True, readonly=False)
	qty_prepared = fields.Float(string="Prepared", compute="_compute_qty_prepared", store=True)
	qty_self_collected = fields.Float('Self Collected', compute="_compute_qty_prepared", store=True)
	optional_from_popover = fields.Boolean('Optional Product From Popover')
	penalty_ids = fields.One2many('xf.sale.order.line.penalty', 'order_line_id', string="Penalties")
	penalty_amount = fields.Monetary('Penalty Amount', compute="_compute_penalty_amount", store=True)
	is_show_penalty_button = fields.Boolean('Show Penalty Button', compute="_compute_is_show_penalty_button")
	uom_reference = fields.Char('UoM Reference', compute="_compute_uom_reference", store=True)
	location_id = fields.Many2one('stock.location', 'Source Location', compute="_compute_location", store=True, inverse="_set_location")
	locations = fields.Many2many('stock.location', compute="_compute_locations", store=True)
	package_installation_type_id = fields.Many2one('xf.installation.type', compute="_compute_package_installation_tye", store=True)
	warehouse_id = fields.Many2one('stock.warehouse', copy=True, compute="_compute_warehouse", store=True, inverse="_set_warehouse")
	product_uom_qty_alias = fields.Float(string='Lump Sum Quantity')
	price_total_target = fields.Monetary(string='Lump Sum Price', currency_field='currency_id')
	is_include_tax_target = fields.Boolean(string='Include Tax', default=False)
	price_total_minimum = fields.Float('Lump Sum Minimum Price', compute="_compute_price_total_minimum")
	price_unit = fields.Float(digits='XF Accurate Decimal')
	supply_install_id = fields.Many2one('xf.supply.and.installation.type', 'Supply & Install Type', store=True)
	supply_install_ids = fields.Many2many('xf.supply.and.installation.type', related="product_template_id.supply_install_ids")
	supply_install_ids2 = fields.Many2many('xf.supply.and.installation.type', compute="_compute_supply_install_ids")
	installation_group_id = fields.Many2one('xf.installation.group', 'Installation')
	installation_groups = fields.Many2many('xf.installation.group', compute="_compute_supply_install_ids")
	original_quantity = fields.Float(string='Original Qty', readonly=True, copy=False)
	is_pricelist = fields.Boolean(string='Is Pricelist', compute="_compute_is_pricelist", readonly=True, store=True)

	is_lumpsum_editable = fields.Integer(compute='_compute_is_lumpsum_editable', store=True)
	product_state = fields.Selection([
		("order", "Posted"),
		("cancel", "On Going"),
	], default='order', compute="_compute_product_state", store=True)
	is_lumpsum_line = fields.Boolean("Lump Sum Line")
	price_unit_manual = fields.Boolean("Manual Price Unit", store=True)
	analytic_account_id = fields.Many2one('account.analytic.account', 'Analytic Account', compute="_compute_analytic_account", store=True)
	used_qty = fields.Float('Used Qty', compute="_compute_used_qty", store=True)
	material_id = fields.Many2one('xingfloor.project.task.material', 'Material Ref')
	is_from_reserve = fields.Boolean('From Reserve')
	reserve_state = fields.Selection(
		[
			("draft", "Draft"),
			("reserve", "Reserved"),
			("done", "Done"),
			("cancel", "Cancel"),
		], related="order_id.reserve_state")
	route_id = fields.Many2one('stock.route', string='Route', domain=[('sale_selectable', '=', True)], ondelete='restrict', check_company=True, copy=True, compute="_compute_route", store=True)
	name = fields.Text(string='Description', compute="_compute_name", store=True, readonly=False, required=True,)
	from_quotation = fields.Boolean('From Quotation', default=False, copy=False)
	is_installation_product = fields.Boolean(compute='_compute_is_installation_product', store=True)

	out_of_stock = fields.Boolean('Out Of Stock')
	is_bring_together = fields.Boolean('Bring Together', tracking=True)
	bring_together_quantity = fields.Float('Bring Together Quantity', tracking=True)
	reserve_date = fields.Datetime(string="Reserve Date", copy=False)
	queue_qty = fields.Float(string="Queue Qty")
	effective_qty = fields.Float(string="Effective Qty")
	soft_reserve_widget_data = fields.Char(compute='_compute_soft_reserve_data')
	xf_forecast_qty = fields.Float(compute='_compute_soft_reserve_data', string='Forecast Qty')
	xf_soft_reserve_qty = fields.Float(compute='_compute_soft_reserve_data', string='Soft Reserve Qty')
	xf_effective_qty = fields.Float(compute='_compute_soft_reserve_data', string='Effective Qty')
	xf_at_risk_qty = fields.Float(compute='_compute_soft_reserve_data', string='At Risk Qty')


	@api.depends(
		'product_id', 'product_uom_qty', 'queue_qty', 'effective_qty', 'state', 'product_uom',
		'free_qty_today', 'virtual_available_at_date', 'order_id.order_line.product_uom_qty',
		'original_quantity'
	)
	def _compute_soft_reserve_data(self):
		# Set default values for all records in self to avoid Compute method failed to assign errors
		for line in self:
			line.soft_reserve_widget_data = False
			line.xf_forecast_qty = 0.0
			line.xf_soft_reserve_qty = 0.0
			line.xf_effective_qty = 0.0
			line.xf_at_risk_qty = 0.0

		# Group lines by their order to compute cumulatively in sequence
		for order in self.mapped('order_id'):
			self._compute_qty_at_date()
			cumulative_qty = {}
			processed_origins = set()
			reservations = self.env['xf.soft.reservation']
			import logging
			_logger = logging.getLogger(__name__)
			
			# Filter out ghost records by only considering lines that are actively in the order
			active_lines = order.order_line.filtered(lambda l: l.product_uom_qty > 0 or l.state != 'cancel')
			
			for line in active_lines:
				origin_id = line._origin.id if line._origin else None
				if origin_id:
					if origin_id in processed_origins:
						continue
					processed_origins.add(origin_id)
					
				if line not in self:
					# Track demanded quantity of previous lines in the order
					if line.product_id and line.product_id.detailed_type == 'product' and line.state != 'cancel':
						prod_id = line.product_id.id
						base_qty = line.original_quantity if line.original_quantity > 0 else line.product_uom_qty
						qty = line.product_uom._compute_quantity(base_qty, line.product_id.uom_id) if line.product_uom else base_qty
						cumulative_qty[prod_id] = cumulative_qty.get(prod_id, 0.0) + qty
					continue

				if not line.product_id or line.product_id.detailed_type != 'product':
					line.soft_reserve_widget_data = False
					line.xf_forecast_qty = 0.0
					line.xf_soft_reserve_qty = 0.0
					line.xf_effective_qty = 0.0
					line.xf_at_risk_qty = 0.0
					line.queue_qty = 0.0
					continue

				prod_id = line.product_id.id
				base_order_qty = line.original_quantity if line.original_quantity > 0 else line.product_uom_qty
				order_qty = line.product_uom._compute_quantity(base_order_qty, line.product_id.uom_id) if line.product_uom else base_order_qty
				previous_lines_qty = cumulative_qty.get(prod_id, 0.0)
				
				# Update cumulative demand for the next lines in this order
				if line.state != 'cancel':
					cumulative_qty[prod_id] = previous_lines_qty + order_qty

				# 1. Fetch Global Soft Reservations
				reservations = self.env['xf.soft.reservation'].sudo().search([
					('product_id', '=', prod_id),
					('status', 'in', ['reserved', 'waiting', 'partial'])
				], order='sequence asc')
				
				global_reserved = sum(reservations.mapped('reserve_qty'))
				global_queued = sum(reservations.mapped('queue_qty'))
				
				# Find reservation for THIS specific line/order
				current_line_origin_id = line._origin.id if line._origin else line.id
				current_order_origin_id = line.order_id._origin.id if line.order_id._origin else line.order_id.id
				
				my_res = reservations.filtered(lambda r: r.sale_line_id.id == current_line_origin_id)
				print(my_res, '////////////myressss')

				other_reservations = reservations - my_res
				other_reserved = sum(other_reservations.mapped('reserve_qty'))
				other_queued = sum(other_reservations.mapped('queue_qty'))

				# 2. Fetch Base Stock Values
				product_stock = line.product_id.sudo().with_context(warehouse=line.order_id.warehouse_id.id)
				stock_on_hand = product_stock.qty_available
				incoming = product_stock.incoming_qty or 0.0

				# ==========================================
				# SCENARIO 1: Quotation / Draft Sale Order (No reservation)
				# ==========================================
				if order.state in ['draft','sent'] and not order.so_state == 'waiting_admin_approval' and not my_res:
					forecast_qty = stock_on_hand + incoming - global_reserved
					soft_reserve_qty = global_reserved
					queue_qty = global_queued
					
					# Subtract soft reservations belonging to OTHER orders, plus the demand of previous lines in THIS order
					effective_qty = stock_on_hand - other_reserved - other_queued - previous_lines_qty
					
					available_for_this_line = max(0, effective_qty)
					at_risk_qty = available_for_this_line - order_qty
					at_risk_qty = at_risk_qty if at_risk_qty < 0 else 0

				# ==========================================
				# SCENARIO 2: Confirmed / Submitted Sales Order (Reservation exists)
				# ==========================================
				elif order.state in ['draft','sent'] and order.so_state == 'waiting_admin_approval' and not my_res:
					forecast_qty = stock_on_hand + incoming - global_reserved
					soft_reserve_qty = global_reserved
					queue_qty = global_queued
					
					# Subtract soft reservations belonging to OTHER orders, plus the demand of previous lines in THIS order
					effective_qty = stock_on_hand - other_reserved - other_queued
					
					available_for_this_line = max(0, effective_qty)
					at_risk_qty = available_for_this_line - order_qty
					at_risk_qty = at_risk_qty if at_risk_qty < 0 else 0
				else:
					print('MASUK KONDISI ELSE ==============')
					forecast_qty = stock_on_hand + incoming - global_reserved
					
					my_reserve_qty = sum(my_res.mapped('reserve_qty'))
					my_queue_qty = sum(my_res.mapped('queue_qty'))
					
					soft_reserve_qty = my_reserve_qty
					queue_qty = my_queue_qty
					
					# Effective Qty is stock minus other reservations.
					# We DO NOT subtract previous_lines_qty here because their demand is already covered in other_reserved!
					print('stock on hand: ', stock_on_hand)
					print('other_reserved: ', other_reserved)
					print('other_queued: ', other_queued)
					effective_qty = stock_on_hand - other_reserved - line.soft_reservation_id.reserve_qty - other_queued
					
					at_risk_qty = -my_queue_qty if my_queue_qty > 0 else 0.0

				# Status Label
				if order.state in ['draft','sent'] and not order.so_state == 'waiting_admin_approval' and not my_res:
					if effective_qty <= 0:
						status = 'Not Enough'
					elif at_risk_qty < 0:
						status = 'Partial Enough'
					else:
						status = 'Fully Enough'
				elif order.state in ['draft','sent'] and order.so_state == 'waiting_admin_approval' and not my_res:
					if effective_qty <= 0:
						status = 'Not Enough'
					elif at_risk_qty < 0:
						status = 'Partial Enough'
					else:
						status = 'Fully Enough'
				else:
					if my_queue_qty > 0 and my_reserve_qty == 0:
						status = 'Not Enough'
					elif my_queue_qty > 0 and my_reserve_qty > 0:
						status = 'Partial Enough'
					else:
						status = 'Fully Enough'

				# Queue Information
				total_reserve_order = len(reservations)
				if my_res:
					queue_info = str(my_res[0].sequence)
					eta = my_res[0].eta_date and my_res[0].eta_date.strftime('%d/%m/%Y') or False
				else:
					current_priority = reservations and reservations[-1].sequence or 0
					queue_info = f"Predicted: {current_priority + 1}"
					eta = False

				if not eta:
					incoming_pos = self.env['purchase.order.line'].sudo().search([
						('product_id', '=', prod_id),
						('state', 'in', ['purchase', 'done'])
					], order='date_planned asc')
					incoming_po = incoming_pos.filtered(lambda p: p.qty_received < p.product_qty)
					if incoming_po:
						eta = incoming_po[0].date_planned and incoming_po[0].date_planned.strftime('%d/%m/%Y') or False

				data = {
					'soft_reserve_qty': round(soft_reserve_qty, 2),
					'effective_qty': round(effective_qty, 2),
					'at_risk_qty': round(at_risk_qty, 2),
					'status': status,
					'total_reserve_order': total_reserve_order,
					'queue': queue_info,
					'forecast_qty': round(forecast_qty, 2),
					'incoming_qty': round(incoming, 2),
					'eta': eta or 'No ETA',
				}
				
				line.soft_reserve_widget_data = json.dumps(data)
				line.effective_qty = effective_qty
				line.xf_effective_qty = effective_qty
				line.xf_forecast_qty = forecast_qty
				line.xf_soft_reserve_qty = soft_reserve_qty
				line.xf_at_risk_qty = at_risk_qty
				line.queue_qty = queue_qty


	@api.constrains('xf_project_subtask_ids', 'order_id')
	def _check_xf_project_subtask_ids_order_tasks(self):
		for line in self:
			allowed_tasks = line.order_id.tasks_ids
			if not line.xf_project_subtask_ids or not allowed_tasks:
				continue
			bad = line.xf_project_subtask_ids.filtered(lambda s: s.project_task_id not in allowed_tasks)
			if bad:
				raise ValidationError(
					_('Sub-tasks on order lines must belong to a project task linked to this sale order.')
				)

	@api.depends('order_id','order_id.is_self_collect')
	def _compute_self_collect_line(self):
		for line in self:
			if line.order_id and line.order_id.is_self_collect:
				line.is_self_collect = line.order_id.is_self_collect
			else:
				line.is_self_collect = False



	@api.depends('product_id')
	def _compute_is_installation_product(self):
		install_product_id = int(self.env['ir.config_parameter'].sudo().get_param(
			'xingfloor_custom.xf_installation_product_tmpl_id', 0
		))
		
		for line in self:
			line.is_installation_product = (
				line.product_id.product_tmpl_id.id == install_product_id
			)
			
	@api.depends('invoice_lines.move_id.state', 'invoice_lines.quantity')
	def _compute_qty_invoiced(self):
		for line in self:
			qty_invoiced = 0.0
			invoice_lines = line._get_invoice_lines()
			for invoice_line in invoice_lines:
				if invoice_line.move_id.state != 'cancel' or invoice_line.move_id.payment_state == 'invoicing_legacy':
					qty_to_add = invoice_line.product_uom_id._compute_quantity(
						invoice_line.quantity, line.product_uom
					)

					# If invoice line linked to multiple sale lines, split proportionally
					linked_sale_lines = invoice_line.sale_line_ids
					if len(linked_sale_lines) > 1:
						total_sale_qty = sum(s.product_uom_qty for s in linked_sale_lines)
						if total_sale_qty:
							# portion for current line
							qty_to_add = qty_to_add * (line.product_uom_qty / total_sale_qty)

					if invoice_line.move_id.move_type == 'out_invoice':
						qty_invoiced += qty_to_add
					elif invoice_line.move_id.move_type == 'out_refund':
						qty_invoiced -= qty_to_add

			line.qty_invoiced = qty_invoiced



	@api.depends('product_id', 'order_id.partner_id', 'order_id.is_lh_order')
	def _compute_tax_id(self):
		for line in self:
			if line.order_id.is_lh_order:
				line.tax_id = [(5, 0, 0)]
			else:
				super(SaleOrderLine, line)._compute_tax_id()
				
	@api.depends('order_id.tasks_ids', 'order_id.tasks_ids.xingfloor_project_task_materials_ids','order_id.tasks_ids.xingfloor_project_task_materials_ids.used_qty', 'order_id.tasks_ids.state','material_id')
	def _compute_used_qty(self):
		for line in self:
			materials = self.env['xingfloor.project.task.material']
			tasks_ids = line.order_id.tasks_ids
			for task in tasks_ids:
				materials += task.xingfloor_project_task_materials_ids.filtered(lambda x: x.sale_line_id.id == line.id and x.used_qty > 0 and x.product_uom_qty.category_id.id == line.product_uom.category_id.id)

			used_qty = 0
			if materials:
				for m in materials:
					converted_qty = m.used_qty
					if m.product_uom_qty.id != line.product_uom.id:
						converted_qty = m.product_uom_qty._compute_quantity(m.used_qty, line.product_uom)
					used_qty += converted_qty
			else:
				if line.material_id:
					converted_qty = line.material_id.used_qty
					if line.material_id.product_uom_qty.id != line.product_uom.id:
						converted_qty = line.material_id.product_uom_qty._compute_quantity(line.material_id.used_qty, line.product_uom)
					used_qty += converted_qty
			line.used_qty = used_qty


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

	@api.depends('product_uom_qty', 'product_state')
	def _compute_product_state(self):
		for line in self:
			if line.product_uom_qty > 0 and line.product_state == 'cancel':
				line.product_state = 'order'
			elif line.product_uom_qty == 0 and line.product_state == 'cancel':
				line.product_state = 'cancel'
			else:
				line.product_state = 'order'

	def action_cancel_order_line(self):
		self.ensure_one()

		materials = self.env['xingfloor.project.task.material']
		materials_used = self.env['xingfloor.project.task.material']
		for task in self.order_id.tasks_ids:
			materials += task.xingfloor_project_task_materials_ids.filtered(lambda x: x.sale_line_id.id == self.id and x.used_qty == 0)
			materials_used += task.xingfloor_project_task_materials_ids.filtered(lambda x: x.sale_line_id.id == self.id and x.used_qty > 0)

		if materials_used:
			raise ValidationError("Sorry, you can't revise the order because the materials already used for installation")

		done_pickings = self.order_id.picking_ids.filtered(lambda x: x.state == 'done')
		if done_pickings:
			raise ValidationError("Sorry, you can't revise the order since the prepare/delivery is done.")

		invoice_lines = self._get_invoice_lines()
			
		self.write({'product_state': 'cancel', 'product_uom_qty': 0})
		if materials:
			for m in materials:
				m.unlink()

		soft_reservations = self.env['xf.soft.reservation'].sudo().search([
			('order_id', '=', self.order_id.id),
			('sale_line_id', '=', self.id)
		])
		if soft_reservations:
			soft_reservations.unlink()
			self.order_id._reallocate_soft_reservations(self.product_id)

		if invoice_lines:
			for aml in invoice_lines:
				move_id = aml.move_id
				posted_before = False
				if aml.move_id.state == 'posted' or aml.move_id.state in ['paid','in_payment','partial']:
					posted_before = True
					aml.move_id.button_cancel()
					aml.move_id.button_draft()
				aml.unlink()

				if posted_before:
					move_id.action_post()


	@api.depends('product_template_id', 'supply_install_id')
	def _compute_price_total_minimum(self):
		if self.price_unit and self.product_id.pricelist_item_ids and self.product_uom:
			product_price_unit = self._get_display_price()
			fixed_price_unit = product_price_unit / self.product_uom.factor
			fixed_price_unit = round(fixed_price_unit, 2)
			self.price_total_minimum = fixed_price_unit * self.product_uom_qty
		else:
			self.price_total_minimum = 0
			

	@api.depends('product_id.pricelist_item_ids')
	def _compute_is_pricelist(self):
		for line in self:
			line.is_pricelist = 1 if line.product_id.pricelist_item_ids else 0

	@api.depends('order_id.state')
	def _compute_is_lumpsum_editable(self):
		for line in self:
			line.is_lumpsum_editable = 1 if line.order_id.state in ('draft', 'sent') else 0





	def assign_supply_install_type(self):
		sale_lines = self.env['sale.order.line'].search([])
		for line in sale_lines:
			supply_install = self.env['xf.supply.and.installation.type'].search([('supply_type_id','=',line.supply_type_id.id),('installation_type_id','=',line.installation_type_id.id)], limit=1)
			line.with_context(skip_tax_validation=True).write({'supply_install_id': supply_install.id})



	@api.onchange('supply_install_id')
	def onchange_xf_supply_install(self):
		for line in self:
			if line.supply_install_id:
				line.installation_type_id = line.supply_install_id.installation_type_id
				line.supply_type_id = line.supply_install_id.supply_type_id
			else:
				line.installation_type_id = False
				line.supply_type_id = False

	@api.depends('order_id', 'order_id.warehouse_id', 'location_id')
	def _compute_warehouse(self):
		for line in self:
			for line in self:
				line_ctx = line.with_context(skip_tax_validation=True)
				
				if line.location_id:
					line_ctx.warehouse_id = line.location_id.warehouse_id
				else:
					line_ctx.warehouse_id = line.order_id.warehouse_id

	def _set_warehouse(self):
		pass

	
	def action_confirm_lumpsum(self):
		if self.env.context.get('confirm_lumpsum'):
			for record in self:
				if record.order_id.locked:
					raise ValidationError("This order is locked")
				if not record.product_uom_qty_alias:
					record.write({
						'original_quantity': 0,
					})		
				if record.price_total_target and record.product_uom_qty_alias:
					raise ValidationError(_("You can't Lump Sum Quantity and Price at the same time. Please choose one!"))
				if record.price_total_target > 0 and record.price_total_minimum > record.price_total_target and not record.product_uom_qty_alias:
					raise ValidationError(_("Lump Sum Price can't be smaller than minimum!"))

				if record.product_uom_qty_alias and record.product_uom_qty != record.product_uom_qty_alias:
					if not record.original_quantity:
						record.original_quantity = record.product_uom_qty
					record.write({
						'product_uom_qty': record.product_uom_qty_alias,
						'price_unit': record.price_unit,
					})

				elif record.price_total_target:
					tax_excl = record.price_subtotal
					tax_incl = record.price_total
					if record.is_include_tax_target:
						if not tax_excl:
							raise ValidationError("Cannot calculate tax: subtotal is zero.")
						get_tax = round((tax_incl - tax_excl) / tax_excl, 2)
						new_total_unit_price = record.price_total_target / (1 + get_tax)
					else:
						new_total_unit_price = record.price_total_target


					qty = record.product_uom_qty_alias or record.product_uom_qty or 1.0
					record.price_unit = new_total_unit_price / qty
					
				record._sync_lumpsum_to_invoice()
					
	def _sync_lumpsum_to_invoice(self):
		for line in self:
			inv_lines = self.env['account.move.line'].search([
				('sale_line_ids', 'in', line.id),
				('move_id.state', '!=', 'cancel')
			])
			for inv in inv_lines:
				inv.write({
					'price_total_target': line.price_total_target,
					'is_include_tax_target': line.is_include_tax_target,
				})

	# def action_confirm_lumpsum(self):
	# 	for record in self:
	# 		if record.order_id.locked:
	# 			raise ValidationError("This order is locked")

	# 		tax_excl = record.price_subtotal
	# 		tax_incl = record.price_total

	# 		if record.price_total_target != 0:
	# 			if record.is_include_tax_target:
	# 				get_tax = round((tax_incl - tax_excl) / tax_excl, 2)

	# 				new_total_unit_price = record.price_total_target / (1 + get_tax)
	# 			else:
	# 				new_total_unit_price = record.price_total_target
					
	# 			record.price_unit = new_total_unit_price / (record.product_uom_qty_alias or record.product_uom_qty)

	def action_open_lumpsum_form(self):
		self.ensure_one()
		action = self.env.ref('xingfloor_custom.action_xf_sale_order_line_lumpsum_form').sudo().read()[0]
		action['res_id'] = self.id
		return action

	@api.depends('product_id')
	def _compute_product_uom(self):
		for line in self:
			if not line.product_uom or (line.product_id.uom_id.id != line.product_uom.id):
				default_uom = line.product_id.sales_reference_uom_id if line.product_id.sales_reference_uom_id else line.product_id.uom_id
				line.product_uom = default_uom

	def _get_default_installation(self):
		installation_type_id = False
		if self.order_id.subscription_state == False and not self.env.context.get('is_subscription'):
			last_line = self.order_id.order_line.sorted(key=lambda x: x.id and x.optional_from_popover == False and x.product_id.detailed_type != 'product' and x.package_installation_type_id, reverse=True)[0] if self.order_id.order_line else None
			if last_line and last_line.installation_type_id:
				installation_type_id = last_line.package_installation_type_id
		return installation_type_id


	@api.depends('installation_type_id','optional_from_popover')
	def _compute_package_installation_tye(self):
		for line in self:
			if line.installation_type_id.id and not line.optional_from_popover:
				line.package_installation_type_id = line.installation_type_id
			else:
				line.package_installation_type_id = False

	@api.depends('product_id','product_uom_qty')
	def _compute_locations(self):
		for line in self:
			locations = self.env['stock.location'].sudo().search([('usage','=','internal'),('company_id','=',self.env.company.id)])
			if line.product_id:
				quant = self.env['stock.quant'].sudo().search([('product_id','=',line.product_id.id),('quantity','>=',line.product_uom_qty),('location_id.usage','=','internal'),('company_id','=',self.env.company.id)])
				if quant:
					quant.sudo()
					locations = quant.mapped('location_id')
					line.locations = locations
				else:
					line.locations = locations
			else:
				line.locations = locations

	@api.depends('product_id','product_uom_qty')
	def _compute_location(self):
		for line in self:
			line.location_id = False
			# if line.product_id:
			# 	quant = self.env['stock.quant'].sudo().search([('product_id','=',line.product_id.id),('quantity','>=',line.product_uom_qty),('location_id.usage','=','internal'),('company_id','=',self.env.company.id)], limit=1)
			# 	if quant:
			# 		line.location_id = quant.location_id
			# 		line.warehouse_id = quant.location_id.warehouse_id
			# 	else:
			# 		line.location_id = False
			# else:
			# 	line.location_id = False

	def _set_location(self):
		"""This method allows manual modification of location_id"""
		pass  # Odoo will now allow manual changes

	def _check_user_authority_penalty(self):
		allowed_user_types = ['admin', 'salesperson']
		user = self.env.user

		if user.xf_user_type_ids and any(user_type.type in allowed_user_types for user_type in user.xf_user_type_ids):
			return True
		else:
			return False
				
	def _compute_is_show_penalty_button(self):
		for line in self:
			if line._check_user_authority_penalty():
				line.is_show_penalty_button = True
			else:
				line.is_show_penalty_button = False

	@api.depends('penalty_ids.amount')
	def _compute_penalty_amount(self):
		for line in self:
			penalty_amount = sum(line.penalty_ids.mapped('amount'))
			line.penalty_amount = penalty_amount

	def action_open_penalty(self):
		self.ensure_one()
		action = self.env.ref('xingfloor_custom.action_xf_sale_order_line_penalty_form').sudo().read()[0]
		action['domain'] = [('order_line_id', '=', self.id)]
		action['target'] = 'new'
		action['res_id'] = self.id
		return action

	@api.depends('product_template_id', 'product_uom')
	def _compute_sqft(self):
		for record in self:
			if record.product_template_id and record.product_uom:
				# Ensure we get the UOM category related to square footage
				uom_category = self.env['uom.category'].search([('id', '=', record.product_uom.category_id.id)], limit=1)
				if record.product_uom.category_id:
					sqft_uom = uom_category.uom_ids.filtered(lambda u: u.is_sqft)
					if sqft_uom:
						ratio = sqft_uom[0].factor
						record.sqft = record.product_uom_qty * ratio
					else:
						record.sqft = 0
				else:
					record.sqft = 0
			else:
				record.sqft = 0
				
	@api.depends('supply_type_id')
	def _compute_is_supply_and_install(self):
		for record in self:
			if record.supply_type_id:
				record.is_supply_and_install = record.supply_type_id.is_install and record.supply_type_id.is_supply
			else:
				record.is_supply_and_install = False
			
	@api.depends('order_id', 'order_id.delivery_date')
	def _compute_product_delivery_date(self):
		for record in self:
			if record.order_id:
				record.product_delivery_date = record.order_id.delivery_date
			else:
				record.product_delivery_date = False

	# @api.onchange('sqft', 'product_uom')
	# def _onchange_sqft(self):
	# 	if self.sqft and self.product_uom:
	# 		uom_category = self.env['uom.category'].search([('id', '=', self.product_uom.category_id.id)], limit=1)
	# 		if self.product_uom.category_id:
	# 			sqft_uom = uom_category.uom_ids.filtered(lambda u: u.is_sqft)
	# 			if sqft_uom:
	# 				ratio = sqft_uom[0].factor
	# 				quantity = math.ceil(self.sqft / ratio)
	# 				self.product_uom_qty = quantity
	# 			else:
	# 				pass
	# 	else:
	# 		pass


	@api.depends('product_uom','product_uom.uom_type','product_uom.is_sqft','product_uom_qty','order_id.is_touch_up_order', 'order_id.is_repair_order', 'original_quantity')
	def _compute_uom_reference(self):
		for line in self:
			uom_reference = ''
			if line.product_uom and line.product_uom_qty > 0:
				categ_id = self.env['uom.category'].search([
					('id', '=', line.product_uom.category_id.id)
				], limit=1)

				if categ_id:
					actual_qty = line.original_quantity if line.original_quantity != 0 else line.product_uom_qty
					if line.product_uom.uom_type == 'reference':
						sqft_lines = categ_id.uom_ids.filtered(lambda x: x.is_sqft)[:1]
						uom_reference = f"{actual_qty} {line.product_uom.name}"
						if sqft_lines:
							sqft_uom = sqft_lines[0]
							ratio = sqft_uom.ratio
							quantity = ratio * actual_qty
							quantity = self._round_uom(quantity, sqft_uom.rounding)
							quantity = round(quantity, 2)  # ← Tambahkan ini
							if float(quantity).is_integer():
								quantity = int(quantity)
							uom_reference = f"{quantity} {sqft_uom.name}"

					elif line.product_uom.uom_type == 'bigger':
						ref_uom = categ_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
						if ref_uom:
							ref_uom = ref_uom[0]
							if actual_qty == 1.0:
								reference_qty = actual_qty * line.product_uom.ratio
								reference_qty = self._round_uom(reference_qty, ref_uom.rounding)
								reference_qty = round(reference_qty, 2)  # ← Tambahkan ini
							else:
								reference_qty = line.product_uom._compute_quantity(
									actual_qty, ref_uom)
								reference_qty = self._round_uom(reference_qty, ref_uom.rounding)
								reference_qty = round(reference_qty, 2)  # ← Tambahkan ini
							if float(reference_qty).is_integer():
								reference_qty = int(reference_qty)

							uom_reference = f"{reference_qty} {ref_uom.name}"

					else:
						box_lines = categ_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
						if box_lines:
							box_uom = box_lines[0]
							sqft_per_box = line.product_uom.ratio

							actual_qty = line.original_quantity if line.original_quantity != 0 else line.product_uom_qty
							box_quantity = Decimal(actual_qty) / Decimal(sqft_per_box)
							box_quantity = box_quantity.quantize(Decimal('0.01'), rounding=ROUND_DOWN)
							box_quantity_rounded = ceil(box_quantity)



							expected_qty = self._round_uom(
								box_quantity_rounded * sqft_per_box,
								line.product_uom.rounding
							)
							expected_qty = round(expected_qty, 2)  # ← Tambahkan ini

							if round(line.product_uom_qty, 2) != expected_qty:

								if line.id:
									if line.original_quantity == 0:
										self.env.cr.execute("""
											UPDATE sale_order_line
											SET product_uom_qty = %s 
											WHERE id = %s
										""", (expected_qty, line.id))

									if line.original_quantity > 0:
										self.env.cr.execute("""
											UPDATE sale_order_line
											SET original_quantity = %s 
											WHERE id = %s
										""", (expected_qty, line.id))
								else:
									if line.original_quantity == 0:
										line.sudo().with_context(update_sqft=True).update({'product_uom_qty': expected_qty})
									if line.original_quantity > 0:
										line.sudo().with_context(update_sqft=True).update({'original_quantity': expected_qty})

							box_display = int(box_quantity_rounded) if float(box_quantity_rounded).is_integer() else round(box_quantity_rounded, 2)
							uom_reference = f"{box_display} {box_uom.name}"

							if line.product_uom.is_sqft:
								line.sudo().with_context(update_sqft=True).update({'sqft': line.product_uom_qty})

				else:
					uom_reference = ''
			else:
				uom_reference = ''
			line.uom_reference = uom_reference


	def _round_uom(self, qty, rounding):
		if rounding <= 0.0:
			raise ValueError("Rounding precision from UoM must be greater than zero.")
		return round(round(qty / rounding) * rounding, 10)




	# @api.depends('product_uom','product_uom.uom_type','product_uom.is_sqft','product_uom_qty','order_id.is_touch_up_order', 'order_id.is_repair_order')
	# def _compute_uom_reference(self):
	# 	for line in self:
	# 		uom_reference = ''
	# 		if line.product_uom and line.product_uom_qty > 0:
	# 			categ_id = self.env['uom.category'].search([('id','=',line.product_uom.category_id.id)], limit=1)
	# 			if categ_id and not line.order_id.is_touch_up_order and not line.order_id.is_repair_order:
	# 				if line.product_uom.uom_type == 'reference':
	# 					sqft_lines = categ_id.uom_ids.filtered(lambda x: x.is_sqft == True)[:1]
	# 					uom_reference = f"{line.product_uom_qty} {line.product_uom.name}"
	# 					if sqft_lines:
	# 						ratio = sqft_lines.ratio
	# 						quantity = ratio * line.product_uom_qty
	# 						if float(quantity).is_integer():
	# 							quantity = int(quantity)
	# 						quantity = round(quantity, 2)
	# 						uom_reference = f"{quantity} {sqft_lines.name}"
	# 				# elif line.product_uom.uom_type == 'bigger' and line.product_uom_qty > 0:
	# 				# 	uom_ref = line.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
	# 				# 	bigger_converted_qty = line.product_uom._compute_quantity(line.product_uom_qty, uom_ref)
	# 				# 	uom_reference = f"{bigger_converted_qty} {uom_ref.name}"
	# 				else:
	# 					box_lines = categ_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
	# 					sqft_ratio = line.product_uom.ratio
	# 					quantity = sqft_ratio * line.product_uom_qty
	# 					uom_reference = f"{quantity} {line.product_uom.name}"
	# 					box_quantity = quantity / line.product_uom.ratio
	# 					if box_quantity != line.product_uom_qty and line.product_uom_qty >= line.product_uom.ratio:
	# 						box_quantity = math.ceil(box_quantity / line.product_uom.ratio)
	# 					if line.product_uom_qty == line.product_uom.ratio or line.product_uom_qty == box_quantity:
	# 						box_quantity = line.product_uom_qty / line.product_uom.ratio
	# 						box_quantity = round(box_quantity, 2)
	# 						if line.product_uom.is_sqft:
	# 							box_quantity = math.ceil(box_quantity)
	# 							qty = box_quantity * line.product_uom.ratio
	# 							if line.id:
	# 								self.env.cr.execute("""
	# 									UPDATE sale_order_line
	# 									SET product_uom_qty = %s 
	# 									WHERE id = %s
	# 								""", (qty, line.id))
	# 							else:
	# 								self.sudo().update({'product_uom_qty': qty})
	# 					if line.product_uom_qty < line.product_uom.ratio:
	# 						sqft_per_box = line.product_uom.ratio
	# 						box_quantity = math.ceil(line.product_uom_qty / sqft_per_box)
	# 						if line.id:
	# 							self.env.cr.execute("""
	# 								UPDATE sale_order_line
	# 								SET product_uom_qty = %s 
	# 								WHERE id = %s
	# 							""", (line.product_uom.ratio, line.id))
	# 						else:
	# 							self.sudo().update({'product_uom_qty': line.product_uom.ratio})

	# 					box_quantity = math.ceil(box_quantity)
	# 					if float(box_quantity).is_integer():
	# 						box_quantity = int(box_quantity)
	# 					if box_lines:
	# 						uom_reference = f"{box_quantity} {box_lines.name}"
	# 			else:
	# 				uom_reference = ''
	# 		else:
	# 			uom_reference = ''

	# 		line.uom_reference = uom_reference
 
	@api.onchange('product_uom_qty')
	def _onchange_product_uom_qty(self):
		self._compute_soft_reserve_data()
		if self.product_uom_qty and self.product_uom:
			uom_category = self.env['uom.category'].search([('id', '=', self.product_uom.category_id.id)], limit=1)
			if self.product_uom.category_id:
				sqft_uom = uom_category.uom_ids.filtered(lambda u: u.is_sqft)
				if sqft_uom:
					ratio = sqft_uom[0].factor
					self.sqft = self.product_uom_qty * ratio
				else:
					pass

	@api.onchange('qty_delivered','self_collect_qty','product_uom_qty')
	def onchange_get_zero_delivery_fee(self):
		for data in self:
			default_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_fee_product_id'))
			if not default_product:
				raise ValidationError("Delivery product not define!")

			order_line = data._origin.order_id.order_line.filtered(lambda x: x.product_id.id == default_product)
			if data.product_uom_qty == data.self_collect_qty:
				default_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_fee_product_id'))
				if not default_product:
					raise ValidationError("Delivery product not define!")

				for line in order_line:
					line.write({'price_unit': 0})
			else:
				default_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_amount'))
				for line in order_line:
					line.write({'price_unit': default_amount})

	@api.onchange('self_collect_qty')
	def onchange_is_self_collect(self):
		for line in self:
			qty_delivered = line.qty_delivered
			if qty_delivered % 2 == 0:
				qty_delivered = int(qty_delivered)
			if line.self_collect_qty < line.qty_delivered:
				raise ValidationError('You cannot set self quantity less than '+ str(qty_delivered) + " Qty")
			
			if line.self_collect_qty > line.product_uom_qty:
				product_uom_qty = line.product_uom_qty
				if product_uom_qty % 2 == 0:
					product_uom_qty = int(product_uom_qty)
				raise ValidationError('You cannot set self quantity more than ' + str(product_uom_qty) + " Qty")

			if line.self_collect_qty > 0:
				if line.product_id.product_tmpl_id.type == 'service':
					raise ValidationError('Sorry, you cannot input self collect quantity on product service')

				if line.product_uom_qty == line.qty_delivered:
					raise ValidationError('This item is fully delivered.')

				line.is_self_collect = True
			else:
				line.is_self_collect = False

			if line.self_collect_qty < line.qty_delivered:
				raise ValidationError("Sorry, you cannot self collect less than delivered qty ("+str(line.qty_delivered)+")" )
			
			# line._update_material()

	def _update_material(self):
		if self.env.context.get('after_confirm'):
			for pick in self._origin.order_id.picking_ids:
				if pick.picking_type_code == 'outgoing' and pick.state not in ['cancel', 'done']:
					outgoing_moves = pick.move_ids_without_package.filtered(lambda x: x.product_id.id == self.product_id.id and x.sale_line_id.id == self._origin.id)
					move_orig_ids = self.env['stock.move']
					for out in outgoing_moves:
						move_orig_ids += out.move_orig_ids
						if self.self_collect_qty > 0:
							self_collect_qty = self.self_collect_qty - self.qty_delivered
							converted_qty = self.product_uom._compute_quantity(self_collect_qty, out.product_uom)
							out.write({'self_collect_qty': converted_qty, 'prepared_qty': converted_qty, 'quantity': converted_qty})
						else:
							out.write({'self_collect_qty': 0, 'prepared_qty': 0, 'quantity': 0})
					# else:
					# 	sol_self_collect = self.self_collect_qty - self.qty_delivered
					# 	remain_self_collect = sol_self_collect
					# 		move_orig_ids += out.move_orig_ids
					# 		print(remain_self_collect, 'remain_self_collect===============')
					# 		demand = out.product_uom_qty
					# 		self_collect_qty = 0
					# 		if remain_self_collect > demand:
					# 			print('CASE 11111111')
					# 			self_collect_qty = demand
					# 			remain_self_collect = remain_self_collect - demand
					# 		elif remain_self_collect == demand:
					# 			print('CASE 22222222222')
					# 			self_collect_qty = demand
					# 			remain_self_collect = remain_self_collect - demand
					# 		else:
					# 			print('CASE 3333333333')
					# 			self_collect_qty = remain_self_collect
					# 		converted_qty = self.product_uom._compute_quantity(self_collect_qty, out.product_uom)
					# 		out.write({'self_collect_qty': converted_qty, 'prepared_qty': converted_qty, 'quantity': converted_qty})


					for orig in move_orig_ids:
						orig = move_orig_ids
						if self.self_collect_qty > 0:
							self_collect_qty = self.self_collect_qty - self.qty_delivered
							converted_qty = self.product_uom._compute_quantity(self_collect_qty, orig.product_uom)
							orig.write({'self_collect_qty': converted_qty, 'prepared_qty': converted_qty, 'quantity': converted_qty})
						else:
							orig.write({'self_collect_qty': 0, 'prepared_qty': 0, 'quantity': 0})
					

		elif self.env.context.get('remove_after_confirm'):
			done_pickings = self._origin.order_id.picking_ids.filtered(lambda x: x.state == 'done' and x.picking_type_code == 'outgoing')
			done_moves = self.env['stock.move']
			for pick in done_pickings:
				done_moves += pick.move_ids_without_package.filtered(lambda x: x.product_id.id == self.product_id.id and x.sale_line_id.id == self._origin.id)
			if done_moves:
				raise ValidationError("Sorry, you cannot cancel self-collect, as the delivery order has already been validated.")

			for pick in self._origin.order_id.picking_ids:
				if pick.picking_type_code == 'outgoing' and pick.state not in ['cancel', 'done']:
					outgoing_moves = pick.move_ids_without_package.filtered(lambda x: x.product_id.id == self.product_id.id and x.sale_line_id.id == self._origin.id)
					move_orig_ids = self.env['stock.move']
					for out in outgoing_moves:
						move_orig_ids += out.move_orig_ids
						out.write({'self_collect_qty': 0, 'prepared_qty': 0, 'quantity': 0})

					if move_orig_ids:
						for orig in move_orig_ids:
							orig.write({'self_collect_qty': 0})
		else:
			for move in self._origin.move_ids:
				if move.picking_id.state != 'done' and not move.picking_id.backorder_id:
					ratio = 0
					if self.product_uom.uom_type != 'reference':
						ratio = self.product_uom.ratio
					self_collect_qty = self.self_collect_qty
					if ratio > 0:
						self_collect_qty = self.self_collect_qty * ratio
					move.self_collect_qty = self_collect_qty
					move.is_self_collect = True

			for pick in self._origin.order_id.picking_ids:
				if pick.picking_type_code == 'outgoing' and pick.state not in ['cancel', 'done']:
					outgoing_moves = pick.move_ids_without_package.filtered(lambda x: x.product_id.id == self.product_id.id and x.sale_line_id.id == self._origin.id)
					for out in outgoing_moves:
						if self.self_collect_qty > 0:
							self_collect_qty = self.self_collect_qty - self.qty_delivered
							converted_qty = self.product_uom._compute_quantity(self_collect_qty, out.product_uom)
							out.write({'self_collect_qty': converted_qty, 'prepared_qty': converted_qty, 'quantity': converted_qty})
						else:
							out.write({'self_collect_qty': 0, 'prepared_qty': 0, 'quantity': 0})

	@api.depends('order_id.picking_ids.move_ids_without_package.state', 
				'order_id.picking_ids.move_ids_without_package.product_uom_qty',
				'order_id.picking_ids.picking_type_code',
				'order_id.picking_ids.is_prepared',
				'order_id.picking_ids.move_ids_without_package.prepared_qty')
	def _compute_qty_prepared(self):
		for line in self:
			prepared_qty = 0.0
			self_collected = 0.0
			# Loop through pickings related to the SO
			has_internal = any(p.picking_type_code == 'internal' for p in line.order_id.picking_ids)
			if has_internal:
				for picking in line.order_id.picking_ids:
					# Filter for internal transfers
					if picking.picking_type_code == 'internal' and picking.state == 'done':
						# Sum up prepared quantities from stock moves
						for move in picking.move_ids_without_package:
							if move.product_id.id == line.product_id.id:
								prepared_qty += move.quantity
							if move.product_id.id == line.product_id.id and line.is_self_collect:
								self_collected += move.self_collect_qty
			else:
				for picking in line.order_id.picking_ids:
					if picking.picking_type_code == 'outgoing' and (picking.is_prepared or picking.state == 'done'):
						for move in picking.move_ids_without_package:
							if move.product_id.id == line.product_id.id:
								qty = move.quantity if picking.state == 'done' else move.prepared_qty
								prepared_qty += qty
							if move.product_id.id == line.product_id.id and line.is_self_collect:
								self_collected += move.self_collect_qty
			line.qty_prepared = prepared_qty
			line.qty_self_collected = self_collected

	@api.depends('installation_type_id', 'supply_type_id', 'supply_type_id.supply_type','installation_group_id')
	def _compute_installation_type(self):
		for line in self:
			if line.supply_type_id and line.supply_type_id.supply_type == 'service' and not line.installation_type_id:
				products = self.env['product.template'].search([('detailed_type','=','service')])
				line.product_ids = products
			elif line.installation_group_id:
				products = self.env['product.template'].search([('installation_group_ids','in',[line.installation_group_id.id])])
				line.product_ids = products
				
			# elif line.supply_type_id and line.supply_type_id.supply_type == 'service' and line.installation_type_id:
			# 	products = self.env['product.template'].search([('installation_type_ids','in',[line.installation_type_id.id]),('detailed_type','=','service')])
			# 	line.product_ids = products
			# elif line.installation_type_id:
			# 	products = self.env['product.template'].search([('installation_type_ids','in',[line.installation_type_id.id])])
			# 	line.product_ids = products

			# 	for product in products:
			# 		if len(product.pricelist_item_ids) > 1:
			# 			pricelist = product.pricelist_item_ids.filtered(
			# 				lambda x: x.supply_type_id.id == line.supply_type_id.id and 
			# 						  x.installation_type_id.id == line.installation_type_id.id
			# 			)[:1]
			# 			if pricelist:
			# 				top_pricelist = product.pricelist_item_ids[0]
			# 				if pricelist.id != top_pricelist.id:
			# 					last_pricelist = product.pricelist_item_ids[-1]  # Get the last item, not a recordset
			# 					top_sequence = top_pricelist.sequence
			# 					last_sequence = last_pricelist.sequence + 1
			# 					self.env.cr.execute("""
			# 						UPDATE product_pricelist_item
			# 						SET sequence = %s 
			# 						WHERE id = %s
			# 					""", (last_sequence, top_pricelist.id))

			# 					self.env.cr.execute("""
			# 						UPDATE product_pricelist_item
			# 						SET sequence = %s 
			# 						WHERE id = %s
			# 					""", (top_sequence, pricelist.id))
								# top_pricelist.sequence = last_sequence
								# pricelist.sequence = top_sequence


			else:
				products = self.env['product.template'].search([])
				line.product_ids = products

	@api.depends('product_template_id', 'optional_from_popover')
	def _compute_supply_install_ids(self):
		for line in self:
			if line.product_template_id and line.optional_from_popover:
				self.supply_install_ids2 = self.product_template_id.supply_install_ids + self.supply_install_ids2
				self.installation_groups = self.product_template_id.installation_group_ids
			elif line.product_template_id:
				self.supply_install_ids2 = self.product_template_id.supply_install_ids
				self.installation_groups = self.product_template_id.installation_group_ids
			else:
				supply_install_ids2 = self.env['xf.supply.and.installation.type'].search([])
				self.supply_install_ids2 = supply_install_ids2
				installation_groups = self.env['xf.installation.group'].search([])
				self.installation_groups = installation_groups


	@api.onchange('product_template_id', 'product_id')
	def onchange_product_template(self):
		if self.product_template_id:
			if not self.installation_type_id:
				if self.product_id.default_installation_type_id:
					self.installation_type_id = self.product_id.default_installation_type_id
				else:
					self.installation_type_id = self.product_template_id.default_installation_type_id

				if self.product_id.supply_install_type_id:
					self.supply_install_type_id = self.product_id.supply_install_type_id
				

			self.supply_install_ids = self.product_template_id.supply_install_ids
			self.installation_type_ids = self.product_template_id.installation_type_ids
		else:
			installation_types = self.env['xf.installation.type'].search([])
			self.installation_type_ids = installation_types

	@api.onchange('team_id')
	def onchange_team_id(self):
		for order in self:
			if order.team_id:
				return {'domain': {'supply_type_id': [('id', 'in', order.team_id.supply_type_ids.ids)]}}

	@api.depends('optional_from_popover', 'product_id', 'product_uom', 'product_uom_qty', 'supply_type_id')
	def _compute_price_unit(self):
		for line in self:
			if not line.id:
				print('1111111111111111')
				continue

			if line.qty_invoiced > 0 or (line.product_id.expense_policy == 'cost' and line.is_expense):
				print('22222222222222')
				continue

			# if not (line.supply_type_id.is_install and line.supply_type_id.is_supply):
			# 	line.optional_from_popover = False

			if not line.product_id:
				print('33333333333333')
				products = self.env['product.template'].sudo().search([
					('pricelist_item_ids.supply_type_id', '=', line.supply_type_id.id)
				])
				for product in products:
					if len(product.pricelist_item_ids) > 1:
						pricelist = product.pricelist_item_ids.filtered(
							lambda x: x.supply_type_id.id == line.supply_type_id.id
						)[:1]
						if pricelist:
							top_pricelist = product.pricelist_item_ids[0]
							if pricelist.id != top_pricelist.id:
								last_pricelist = product.pricelist_item_ids[-1]
								top_sequence = top_pricelist.sequence
								last_sequence = last_pricelist.sequence + 1
								self.env.cr.execute("""
									UPDATE product_pricelist_item
									SET sequence = %s 
									WHERE id = %s
								""", (last_sequence, top_pricelist.id))
								self.env.cr.execute("""
									UPDATE product_pricelist_item
									SET sequence = %s 
									WHERE id = %s
								""", (top_sequence, pricelist.id))

			xf_sales_auto_price_unit = self.env['ir.config_parameter'].sudo().get_param(
				'xingfloor_custom.xf_sales_auto_price_unit'
			)

				# self.action_confirm_lumpsum()

			print('444444444444')
			if xf_sales_auto_price_unit:
				print('555555555555555')
				super(SaleOrderLine, self)._compute_price_unit()
			else:
				print('6666666666666')
				if not getattr(line, 'price_unit_manual', False):
					print('7777777777777777')
					line.price_unit = 0

	@api.onchange('supply_type_id','installation_type_id','product_id')
	def onchange_installation_type(self):
		if not self.id:
			return
		else:
			if self.supply_type_id and self.installation_type_id and self.product_id:
				if self.supply_type_id and self.supply_type_id.supply_type in ['supply_install_a','supply_install_b'] and self.installation_type_id and self.product_id:
					installation_price = 0
					pricelists = self.product_id.product_tmpl_id.pricelist_item_ids.filtered(lambda x: x.installation_type_id.id == self.installation_type_id.id and x.supply_type_id.id == self.supply_type_id.id)
					for pricelist in pricelists:
						installation_price += pricelist.fixed_price
					self.price_unit = installation_price

				if self.supply_type_id and self.supply_type_id.supply_type in ['supply_only_a','supply_only_b'] and self.product_id:
					self.installation_type_id = False
					price_item = self.env['product.pricelist.item'].search([
						('product_tmpl_id','=',self.product_id.product_tmpl_id.id),
						('supply_type_id','=',self.supply_type_id.id),
						('installation_type_id','=',self.installation_type_id.id),
					], limit=1)
					price_unit = price_item.fixed_price
					self.price_unit = price_unit
					

	def _get_display_price(self):
		"""Compute the displayed unit price for a given line.

		Overridden in custom flows:
		* where the price is not specified by the pricelist
		* where the discount is not specified by the pricelist

		Note: self.ensure_one()
		"""
		self.ensure_one()
		pricelist_price = self._get_pricelist_price()

		if self.supply_type_id and self.supply_type_id.supply_type in ['supply_install_a','supply_install_b'] and self.installation_type_id and self.product_id:
			installation_price = 0
			pricelists = self.product_id.product_tmpl_id.pricelist_item_ids.filtered(lambda x: x.installation_type_id.id == self.installation_type_id.id and x.supply_type_id.id == self.supply_type_id.id)
			for pricelist in pricelists:
				installation_price += pricelist.fixed_price
			pricelist_price = installation_price

		if self.supply_type_id and self.supply_type_id.supply_type in ['supply_only_a','supply_only_b'] and self.product_id:
			price_item = self.env['product.pricelist.item'].search([
				('product_tmpl_id','=',self.product_id.product_tmpl_id.id),
				('supply_type_id','=',self.supply_type_id.id),
				('installation_type_id','=',self.installation_type_id.id),
			], limit=1)
			price_unit = price_item.fixed_price
			pricelist_price = price_unit

		if self.order_id.pricelist_id.discount_policy == 'with_discount':
			return pricelist_price

		if not self.pricelist_item_id:
			# No pricelist rule found => no discount from pricelist
			return pricelist_price

		base_price = self._get_pricelist_price_before_discount()

		# negative discounts (= surcharge) are included in the display price
		return max(base_price, pricelist_price)

	@api.onchange('price_unit')
	def onchange_price_unit(self):
		if self.price_unit:
			if not self.id:
				return
			else:
				product_price_unit = self._get_display_price()
				fixed_price_unit = product_price_unit / self.product_uom.factor
				fixed_price_unit = round(fixed_price_unit, 2)
				xf_base_price_supply_install_repair = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_base_price_supply_install_repair'))
				if self.supply_type_id.supply_type in ['supply_install_a','supply_install_b','repair'] and self.installation_type_id and self.product_id:
					price_item = self.env['product.pricelist.item'].search([
						('product_tmpl_id','=',self.product_id.product_tmpl_id.id),
						('supply_type_id','=',self.supply_type_id.id),
						('installation_type_id','=',self.installation_type_id.id),
					], limit=1)
					price_unit = price_item.fixed_price

					if self.supply_type_id.supply_type == 'repair' and self.price_unit < xf_base_price_supply_install_repair:
						self.is_less_pricelist = True
					elif self.price_unit < fixed_price_unit:
						self.is_less_pricelist = True
					elif self.price_unit >= fixed_price_unit:
						self.is_less_pricelist = False
					else:
						pass
				elif self.supply_type_id.supply_type in ['supply_only_a','supply_only_b','repair'] and self.product_id:
					price_item = self.env['product.pricelist.item'].search([
						('product_tmpl_id','=',self.product_id.product_tmpl_id.id),
						('supply_type_id','=',self.supply_type_id.id)
					], limit=1)
					price_unit = price_item.fixed_price
					if self.supply_type_id.supply_type == 'repair' and self.price_unit < xf_base_price_supply_install_repair:
						self.is_less_pricelist = True
					elif self.price_unit < fixed_price_unit:
						self.is_less_pricelist = True
					elif self.price_unit >= fixed_price_unit:
						self.is_less_pricelist = False
					else:
						pass
				else:
					pass

			if self.price_total_target > 0:
				self.price_total_target = 0
				self.is_include_tax_target = False

			if self.optional_from_popover:
				self.price_unit = 0

			if self.product_template_id.is_unit_price_zero:
				self.price_unit = 0

			self.price_unit = 0
   

	# def _prepare_invoice_line(self, **optional_values):
	# 	invoice_line_vals = super(SaleOrderLine, self)._prepare_invoice_line(**optional_values)
	# 	is_downpayment = False
	# 	down_payment_section = self.order_id.order_line.filtered(lambda x: x.is_downpayment)

	# 	if not down_payment_section:
	# 		if self.installation_type_id:
	# 			invoice_line_vals['quantity'] = self.used_qty
	# 		else:
	# 			invoice_line_vals['quantity'] = self.product_uom_qty


	# 	invoice_line_vals['is_lumpsump'] = True if self.price_total_target else False
	# 	invoice_line_vals['is_lumpsum_line'] = self.is_lumpsum_line
	# 	invoice_line_vals['installation_group_id'] = self.installation_group_id.id
	# 	invoice_line_vals['supply_install_id'] = self.supply_install_id.id
	# 	invoice_line_vals['area'] = self.area
	# 	invoice_line_vals['uom_reference'] = self.uom_reference

	# 	#this function is closed, cause use used qty, Because the used qty already covers this case.
	# 	# materials = self.env['xingfloor.project.task.material'].search([
	# 	# 	('project_task_id', 'in', self.order_id.tasks_ids.ids),
	# 	# 	('product_id', '=', self.product_id.id),
	# 	# 	('project_task_id.project_task_type', '=', 'installation')
	# 	# ])

	# 	# if materials:
	# 	# 	used_qty = 0
			
	# 	# 	for material in materials:
	# 	# 		used_qty += material.used_qty

	# 	# 	if used_qty > self.product_uom_qty:
	# 	# 		invoice_line_vals.update({'quantity': used_qty})

	# 	return invoice_line_vals


	@api.model
	def create(self, vals):
		if vals.get('product_template_id') and not vals.get('product_id'):
			template = self.env['product.template'].browse(vals['product_template_id'])
			if template.product_variant_ids:
				vals['product_id'] = template.product_variant_ids[0].id

		if not vals.get('price_unit_manual'):
			vals['price_unit_manual'] = True

		context = dict(self.env.context)

		if vals.get('supply_install_id'):
			supply_install_id = vals.get('supply_install_id')
			context.update({'supply_install_id': supply_install_id})
			
		context.update({'skip_tax_validation': True})
		self = self.with_context(context)	

		if vals.get('order_id'):
			order = self.env['sale.order'].browse(vals['order_id'])
			if order.is_warranty_order:
				vals['price_unit'] = 0

		res = super(SaleOrderLine, self).create(vals)
		for rec in res:
			if rec.is_self_collect and rec.self_collect_qty == 0:
				rec.self_collect_qty = rec.product_uom_qty

			should_create_reservation = (
				rec.order_id.state == 'sale' or 
				rec.order_id.so_state == 'waiting_admin_approval' or 
				rec.order_id.is_reserve_order
			)

			if should_create_reservation and not rec.reserve_date:
				rec.reserve_date = fields.Datetime.now()

			if should_create_reservation and rec.product_id and rec.product_id.detailed_type == 'product' and rec.reserve_date:
				reservations = self.env['xf.soft.reservation'].sudo().search([
					('product_id', '=', rec.product_id.id),
					('status', 'in', ['reserved', 'waiting', 'partial'])
				])
				total_reserved = sum(reservations.mapped('reserve_qty'))
				effective_qty = rec.product_id.qty_available - total_reserved
				
				order_qty = rec.product_uom._compute_quantity(rec.product_uom_qty, rec.product_id.uom_id) if rec.product_uom else rec.product_uom_qty
				
				if effective_qty < order_qty:
					status = 'partial' if effective_qty > 0 else 'waiting'
					shortage = order_qty - max(0, effective_qty)
					message = f"Added new product {rec.product_id.display_name}. Stock is not enough. {shortage} {rec.product_id.uom_id.name} added to queue."
					if rec.order_id.user_id and rec.order_id.user_id.partner_id:
						rec.order_id.message_post(body=message, partner_ids=[rec.order_id.user_id.partner_id.id])
					else:
						rec.order_id.message_post(body=message)
				else:
					status = 'reserved'
					
				line_data = [{
					'line': rec.id,
					'reserve_qty': order_qty,
					'effective_qty': effective_qty,
					'status': status,
					'sequence': False
				}]
				rec.order_id.with_context(status=status, wait_shipment=True)._confirmation_soft_reservation(line_data)

			context = self.env.context
			if context.get('supply_install_id'):
				supply_install_id = context.get('supply_install_id')
				supply_install = self.env['xf.supply.and.installation.type'].browse(supply_install_id)

			if rec.product_id and rec.supply_install_id and rec.supply_install_id.installation_type_id \
				and rec.order_id.tasks_ids \
				and rec.product_id.product_tmpl_id.categ_id.is_material_category:
				rec.reassign_product_materials(rec)
			if rec.product_id and rec.supply_install_id and rec.supply_install_id.installation_type_id \
				and rec.order_id.topup_sale_id and rec.order_id.state == 'sale' and not rec.material_id and rec.product_id.product_tmpl_id.categ_id.is_material_category:
				task = rec.order_id.topup_sale_id.tasks_ids.filtered(lambda x: x.state != '1_done')
				if task:
					task = task[0]
					rec.order_id.assign_materials_for_topup_order(rec.order_id, task, rec)

			if rec.order_id.state == 'sale':
				moves = self.env['stock.move'].sudo().search([
					('sale_line_id', '=', rec.id)
				])

				if not moves:
					moves = self.env['stock.move'].sudo().search([
						('origin', '=', rec.order_id.name),
						('product_id', '=', rec.product_id.id),
						('state', 'not in', ('done', 'cancel')),
					])

				all_moves = (moves | moves.mapped('move_dest_ids') | moves.mapped('move_orig_ids'))
				if all_moves:
					all_moves.sudo().write({'description_picking': rec.name})
		return res
	
	@api.depends('product_id')
	def _compute_name(self):
		for line in self:
			if not line.product_id:
				continue
			line.name = line._get_sale_order_line_multiline_description_sale(line.product_id)

	def _get_sale_order_line_multiline_description_sale(self, product):

		description = ""
		if product.description_sale:
			description = product.description_sale.strip()
		elif product.description and re.sub(r'<.*?>', '', product.description).strip():
			description = product.description.strip()
		else:
			description = product.name.strip()

		description = re.sub('<[^<]+?>', '', description).strip()

		variant_parts = []
		if product.product_template_attribute_value_ids:
			for ptav in product.product_template_attribute_value_ids:
				variant_parts.append(ptav.name)
		
		if variant_parts:
			variant_str = ", ".join(variant_parts)
			return f"{description} ({variant_str})"
		else:
			return description
		
	def reassign_product_materials(self, rec):
		context = self.env.context
		if rec.product_id and rec.supply_install_id and rec.supply_install_id.installation_type_id and rec.order_id.tasks_ids and rec.product_id.product_tmpl_id.categ_id.is_material_category == True:
			installation = rec.order_id.tasks_ids.filtered(lambda x: x.state != '1_done' and x.state != '1_canceled')[:1]
			if context.get('update_description') == True:
				exist_line = installation.xingfloor_project_task_materials_ids.filtered(lambda x: x.sale_line_id.id == rec.id)
				if exist_line:
					for l in exist_line:
						l.write({'name': rec.name})
				else:
					pass
						
			elif installation:
				exist_line = installation.xingfloor_project_task_materials_ids.filtered(lambda x: x.sale_line_id.id == rec.id)
				if not exist_line:
					self.env['xingfloor.project.task.material'].create({
						'project_task_id': installation.id,
						'installation_type_id': rec.installation_type_id.id,
						'product_id': rec.product_id.id,
						'name': rec.name,
						'sqft': rec.sqft,
						# 'quantity': sum(rec.move_ids.filtered(lambda x: x.picking_id.picking_type_code == 'outgoing').mapped('product_uom_qty')) if rec.move_ids else rec.product_uom_qty,
						'area': rec.area,
						'line_reason': rec.line_reason,
						'product_uom_qty': rec.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference').id,
						'sale_line_id': rec.id
					})
			else:
				task = rec.order_id.tasks_ids[0]
				new_task = task.copy({'state': '00_posted'})
				contractor = self.env['xf.contractor'].sudo().search([('is_default','=', True)], limit=1)
				new_task.write({
					'xf_contractor_id': rec.order_id.xf_contractor_id.id,
					'installer_ids': rec.order_id.installer_ids,
					'installation_date': rec.order_id.installation_date,
					'xingfloor_project_task_materials_ids': False,
				})
				self.env['xingfloor.project.task.material'].create({
					'project_task_id': new_task.id,
					'installation_type_id': rec.installation_type_id.id,
					'product_id': rec.product_id.id,
					'name': rec.name,
					'sqft': rec.sqft,
					# 'quantity': sum(rec.move_ids.filtered(lambda x: x.picking_id.picking_type_code == 'outgoing').mapped('product_uom_qty')) if rec.move_ids else rec.product_uom_qty,
					'area': rec.area,
					'line_reason': rec.line_reason,
					'product_uom_qty': rec.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference').id,
					'sale_line_id': rec.id
				})
		if context.get('update_description') == True and rec.product_id and rec.supply_install_id and rec.supply_install_id.installation_type_id and rec.material_id and rec.product_id.product_tmpl_id.categ_id.is_material_category == True:
			rec.material_id.write({'name': rec.name})


	def _regenerate_invoice_lines(self, sol, qty, price):
		#This code copying from default and modify for xingfloor
		invoice_vals_list = []
		invoice_item_sequence = 0
		invoices = sol.order_id.invoice_ids.filtered(lambda x: x.state != 'cancel')

		for inv in invoices:
			posted_before = False
			if inv.state == 'posted' or inv.payment_state in ['paid','in_payment','partial']:
				inv.button_cancel()
				inv.button_draft()
				posted_before = True

			downpayments = inv.invoice_line_ids.filtered(lambda x: x.is_downpayment)
			invoice_item_sequence = sol.sequence
			if downpayments:
				invoice_line_values = sol._prepare_invoice_line(sequence=invoice_item_sequence, move_id=inv.id, is_downpayment=True, quantity=qty, price_unit=price)
				new_invoice_line = self.env['account.move.line'].create(invoice_line_values)
			else:
				invoice_line_values = sol._prepare_invoice_line(sequence=invoice_item_sequence, move_id=inv.id, is_downpayment=False, quantity=qty, price_unit=price)
				new_invoice_line = self.env['account.move.line'].create(invoice_line_values)

			if posted_before:
				inv.action_post()
		return


	@api.model
	def write(self, values):
		self = self.with_context(skip_tax_validation=True)
		if 'product_id' in values:
			for line in self:
				if line.state == 'sale':
					print('move_ids: ', line.move_ids, '=================')
					move_orig_ids = line.move_ids.mapped('move_orig_ids')
					print('move_orig_ids: ', move_orig_ids, '=================')
					done_pickings = move_orig_ids.filtered(lambda x: x.state == 'done' or x.picking_id == 'done')
					print('done_pickings: ', done_pickings, '=================')
					if done_pickings or line.qty_delivered > 0:
						raise ValidationError(_("You cannot change the product on this line because one of the delivery steps (e.g. Picking) has already been completed. Please add a new line for the new product instead."))
					# Cancel old active stock moves
					active_moves = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
					if active_moves:
						active_moves._action_cancel()
		prior_subtasks_by_line = {}
		if 'xf_project_subtask_ids' in values:
			for line in self:
				prior_subtasks_by_line[line.id] = line.xf_project_subtask_ids
		if 'price_unit' in values:
			for line in self:
				if values['price_unit'] != line.price_unit:
					values['price_unit_manual'] = True

				if line.price_total_target > 0 and not self.env.context.get('confirm_lumpsum'):
					values['is_include_tax_target'] = False
				
		for line in self:
			context = self.env.context
			restricted_fields = {'product_id', 'product_uom_qty', 'price_unit', 'discount', 'tax_id', 'product_uom', 'name'}
			if (
				any(field in restricted_fields for field in values)
				and not context.get('default_move_type')
				and not context.get('lh_fully_downpayment')
				and not context.get('lh_downpayment')
				and not context.get('update_sqft')
				and line.order_id.state == 'sale'
				and line.from_quotation
				and (
					self.env.user.has_group("xingfloor_custom.xf_group_salesperson_1")
					or self.env.user.has_group("xingfloor_custom.xf_group_salesperson_2")
				)
				and not line.order_id.is_subscription
			):
				raise ValidationError("Sorry, you are not allowed to edit product that has been confirmed from quotation.")

			invoices = line.order_id.invoice_ids.filtered(lambda x: x.state != 'cancel')
			invoices = line.order_id.invoice_ids.filtered(lambda x: x.state != 'cancel')
			sol_lines = line._get_invoice_lines()
			if values.get('product_uom_qty') and values.get('product_uom_qty') > 0 and line.product_uom_qty == 0 and invoices and not sol_lines and line.product_state == 'cancel':
				product_uom_qty = values['product_uom_qty']
				price = values['price_unit'] if values.get('price_unit') else line.price_unit
				self._regenerate_invoice_lines(line, product_uom_qty, price)
				self.reassign_product_materials(line)

			changes = []
			for field, new_value in values.items():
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

			# if changes and line.order_id:
			# 	message = f"<p>Changes in Sales Order Line ID <b>{line.id}</b>:</p><ul>{''.join(changes)}</ul>"
			# 	line.order_id.message_post(body=Markup(message))

			if values.get('product_uom_qty') and line.is_self_collect:
				line.self_collect_qty = values.get('product_uom_qty')

		qty_changed_srs = []
		old_products_and_srs = []
		if 'product_id' in values:
			for line in self:
				resv = self.env['xf.soft.reservation'].sudo().search([('sale_line_id', '=', line.id)])
				if resv:
					old_products_and_srs.append((line, resv.product_id.id, resv.id, resv.reserve_date))
					values['reserve_date'] = fields.Datetime.now()
		elif 'product_uom_qty' in values:
			for line in self:
				resv = self.env['xf.soft.reservation'].sudo().search([('sale_line_id', '=', line.id)])
				if resv:
					qty_changed_srs.append((line, resv.id))

		res = super(SaleOrderLine, self).write(values)

		if 'product_id' in values:
			for line in self:
				if line.state == 'sale':
					line._action_launch_stock_rule()

		if old_products_and_srs:
			for line, old_product_id, resv_id, old_reserve_date in old_products_and_srs:
				resv = self.env['xf.soft.reservation'].sudo().browse(resv_id)
				if resv.exists():
					resv.unlink()
				
				# Re-sequence old product
				all_srs = self.env['xf.soft.reservation'].sudo().search([
					('product_id', '=', old_product_id),
				], order='sequence asc, id asc')
				for i, sr in enumerate(all_srs, 1):
					if sr.sequence != i:
						sr.sudo().write({'sequence': i})

				base_qty = line.original_quantity if line.original_quantity > 0 else line.product_uom_qty
				reserve_qty = line.product_uom._compute_quantity(base_qty, line.product_id.uom_id)
				reservations = self.env['xf.soft.reservation'].sudo().search([
					('product_id', '=', line.product_id.id),
					('status', 'in', ['reserved', 'waiting', 'partial'])
				])
				total_reserved = sum(reservations.mapped('reserve_qty'))
				effective_qty = line.product_id.qty_available - total_reserved

				line.write({
					'xf_soft_reserve_qty': reserve_qty,
					'effective_qty': effective_qty
				})

				if effective_qty < reserve_qty:
					status = 'partial' if effective_qty > 0 else 'waiting'
					shortage = reserve_qty - max(0, effective_qty)
					message = f"Product changed to {line.product_id.display_name}. Stock is not enough. {shortage} {line.product_id.uom_id.name} added to queue."
					if line.order_id.user_id and line.order_id.user_id.partner_id:
						line.order_id.message_post(body=message, partner_ids=[line.order_id.user_id.partner_id.id])
					else:
						line.order_id.message_post(body=message)
				else:
					status = 'reserved'

				lines_data = [{
					'line': line.id,
					'reserve_qty': reserve_qty,
					'effective_qty': effective_qty,
					'status': status,
					'sequence': False
				}]
				
				line.order_id.with_context(wait_shipment=True)._confirmation_soft_reservation(lines_data)
				
				# Reallocate old product stock freed from unlink
				line.order_id._reallocate_soft_reservations(self.env['product.product'].sudo().browse(old_product_id))

		if qty_changed_srs:
			for line, resv_id in qty_changed_srs:
				resv = self.env['xf.soft.reservation'].sudo().browse(resv_id)
				if not resv.exists():
					continue

				base_qty = line.original_quantity if line.original_quantity > 0 else line.product_uom_qty
				reserve_qty = line.product_uom._compute_quantity(base_qty, line.product_id.uom_id)
				reservations = self.env['xf.soft.reservation'].sudo().search([
					('product_id', '=', line.product_id.id),
					('status', 'in', ['reserved', 'waiting', 'partial']),
					('id', '!=', resv.id)
				])
				total_reserved = sum(reservations.mapped('reserve_qty'))
				effective_qty = line.product_id.qty_available - total_reserved
				
				line.write({
					'xf_soft_reserve_qty': reserve_qty,
					'effective_qty': effective_qty
				})

				if effective_qty < reserve_qty:
					status = 'partial' if effective_qty > 0 else 'waiting'
					shortage = reserve_qty - max(0, effective_qty)
					message = f"Quantity changed for {line.product_id.display_name}. Stock is not enough. {shortage} {line.product_id.uom_id.name} added to queue."
					if line.order_id.user_id and line.order_id.user_id.partner_id:
						line.order_id.message_post(body=message, partner_ids=[line.order_id.user_id.partner_id.id])
					else:
						line.order_id.message_post(body=message)
				else:
					status = 'reserved'

				lines_data = [{
					'line': line.id,
					'reserve_qty': reserve_qty,
					'effective_qty': effective_qty,
					'status': status,
					'sequence': resv.sequence
				}]
				
				line.order_id.with_context(wait_shipment=True)._confirmation_soft_reservation(lines_data)
				
				# Reallocate freed-up stock to other pending reservations in the queue!
				line.order_id._reallocate_soft_reservations(line.product_id)
		if prior_subtasks_by_line:
			orphan_candidates = self.env['xf.project.subtask']
			for line in self:
				old_subs = prior_subtasks_by_line.get(line.id)
				if not old_subs:
					continue
				removed = old_subs - line.xf_project_subtask_ids
				orphan_candidates |= removed
			for sub in orphan_candidates:
				if not sub.xf_sale_order_line_ids:
					sub.write({'is_bring_together': False})
		trigger_fields = ['product_uom_qty', 'original_quantity', 'product_uom_qty_alias']
		if any(field in values for field in trigger_fields):
			for line in self:
				if line.uom_reference:
					try:
						new_sqft = float(line.uom_reference.split(' ')[0])
						tasks = line.order_id.tasks_ids
						materials = tasks.mapped('xingfloor_project_task_materials_ids').filtered(
							lambda x: x.sale_line_id.id == line.id
						)
						
						if materials:
							materials.write({'sqft': new_sqft})
							
					except (ValueError, IndexError, Exception) as e:
						print(f"Failed to sync sqft to task: {e}")
						
		for line in self:
			if 'optional_from_popover' in values and not self.env.context.get('stop_sync_from_inv'):
				new_val = values['optional_from_popover']
				
				if line.invoice_lines:
					line.invoice_lines.with_context(stop_sync_from_so=True).write({
						'optional_from_popover': new_val
					})

				if line.order_id.is_lh_order and line.order_id.livinghut_reference:
					try:
						line._sync_optional_to_lh_rpc(new_val)
					except Exception as e:
						print(f"FAILED SYNC TO LH: {e}")

			if line.is_self_collect:
				is_same = True if line.product_uom_qty == line.self_collect_qty else False
				if values.get('self_collect_qty') != None:
					if line.order_id.state == 'sale' and values.get('self_collect_qty') > 0:
						line.with_context(after_confirm=True,is_same=is_same)._update_material()
					if line.order_id.state == 'sale' and values.get('self_collect_qty') == 0:
						line.with_context(remove_after_confirm=True,is_same=is_same)._update_material()
					if line.order_id.state == 'draft' and values.get('self_collect_qty') == 0:
						has_self_collect = line.order_id.order_line.filtered(lambda x: x.is_self_collect)
						if not has_self_collect:
							line.order_id.is_self_collect = False

				if is_same == True and line.order_id.state == 'sale':
					line.with_context(after_confirm=True,is_same=is_same)._update_material()


			if line.order_id.state == 'sale':
				xf_activate_stock_forecast_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_stock_forecast_validation')
				if line.product_id.free_qty <= 0 and line.scheduled_date and line.product_id.detailed_type == 'product':
					line.order_id.out_of_stock = True
					self.env.cr.execute("""
						UPDATE sale_order_line
						SET out_of_stock = %s 
						WHERE id = %s
					""", (True, line.id))
				if xf_activate_stock_forecast_validation and line.product_id.free_qty <= 0 and line.scheduled_date and line.product_id.detailed_type == 'product' and not line.order_id.bypass_stock:
					product_name = f"- {line.product_id.name}"
					raise ValidationError("Sorry, some product is not enough to confirm this order."+ '\n' + product_name)

			if values.get('supply_install_id'):
				line.reassign_product_materials(line)
			if values.get('name'):
				line.with_context(update_description=True).reassign_product_materials(line)

			tasks = line.order_id.tasks_ids.mapped('xingfloor_project_task_materials_ids')
			materials = tasks.filtered(lambda x: x.sale_line_id.id == line.id)
			if values.get('product_id') and materials:
				for mt in materials:
					mt.write({'product_id': line.product_id.id})

			if line.invoice_lines:
				if values.get('installation_group_id'):
					for move_line in line.invoice_lines:
						move_line.installation_group_id = line.installation_group_id

			if 'price_unit' in values:
				if line.order_id.is_warranty_order and line.price_unit != 0:
					raise UserError(_("Unit price cannot be changed on a warranty order."))

			if values.get('name') or values.get('self_collect_qty') or values.get('product_uom_qty'):
				moves = self.env['stock.move'].sudo().search([('sale_line_id', '=', line.id)])
				if not moves:

					moves = self.env['stock.move'].sudo().search([
						('origin', '=', line.order_id.name),
						('product_id', '=', line.product_id.id),
						('state', 'not in', ('done', 'cancel')),
					])

				all_moves = (moves | moves.mapped('move_dest_ids') | moves.mapped('move_orig_ids'))

				if all_moves:
					all_moves.sudo().write({'description_picking': line.name})


		return res

	def _sync_optional_to_lh_rpc(self, new_val):
		import xmlrpc.client
		import ssl
		
		company = self.order_id.company_id
		url = company.xf_url_data
		db = company.xf_database_name
		user = company.xf_username_key
		pwd = company.xf_password_key
		
		if not all([url, db, user, pwd]):
			return

		common = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/common', context=ssl._create_unverified_context())
		models = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/object', context=ssl._create_unverified_context())
		uid = common.authenticate(db, user, pwd, {})

		lh_line_ids = models.execute_kw(db, uid, pwd, 'account.move.line', 'search', [
			[
				('xingfloor_so_line_id', '=', self.id), 
				('move_id.move_type', '=', 'out_invoice'),
				('move_id.state', '!=', 'cancel')
			]
		])

		if lh_line_ids:
			models.execute_kw(db, uid, pwd, 'account.move.line', 'write', [
				lh_line_ids, {'optional_from_popover': new_val}
			])

	@api.model
	def sync_from_livinghut(self, line_id, vals):
		line = self.browse(line_id)
		if line.exists():
			return line.with_context(stop_sync_from_so=True).write(vals)
		return False

	def unlink(self):
		products_to_reallocate = self.env['product.product']
		for rec in self:
			sale = self.env['sale.order'].browse(rec.order_id.id)
			if sale:
				body = (
					f"<p>Task Materials deleted:<br/>"
					f"• <strong>Category:</strong> {rec.installation_group_id.name if rec.installation_group_id else '-'}.<br/>"
					f"• <strong>Product:</strong> {rec.product_id.display_name}.<br/>"
					f"• <strong>Service:</strong> {rec.supply_install_id.name if rec.supply_install_id else '-'}.<br/>"
					f"• <strong>Remarks:</strong> {rec.area}.<br/>"
					f"• <strong>Description:</strong> {rec.name}.<br/>"
					f"• <strong>Quantity:</strong> {rec.product_uom_qty} {rec.product_uom.name}.<br/>"
					f"• <strong>Unit Price:</strong> {rec.price_unit}.<br/>"
				)
				sale.message_post(body=Markup(body))
				
			resv = self.env['xf.soft.reservation'].sudo().search([('sale_line_id', '=', rec.id)])
			if resv:
				products_to_reallocate |= resv.product_id
				resv.unlink()
				
		res = super(SaleOrderLine, self).unlink()
		
		if products_to_reallocate:
			self.env['sale.order'].sudo()._reallocate_soft_reservations(products_to_reallocate)
			
		return res

	# def write(self, values):
	# 	# for line in self:
	# 	# 	sale = self.env['sale.order'].search([('id','=',line.order_id.id)],limit=1)
	# 	# 	if line.supply_type_id and vals.get('supply_type_id') and sale:
	# 	# 		supply_type = self.env['xf.supply.type'].browse(vals.get('supply_type_id'))
	# 	# 		old_supply_type = line.supply_type_id.name
	# 	# 		new_supply_type = supply_type.name
	# 	# 		if old_supply_type != new_supply_type:
	# 	# 			display_message = f"Supply Type: {old_supply_type} -> {new_supply_type}"
	# 	# 			sale.message_post(body=display_message)

	# 	# 	if line.installation_type_id and vals.get('installation_type_id') and sale:
	# 	# 		installation_type = self.env['xf.installation.type'].browse(vals.get('installation_type_id'))
	# 	# 		old_installation_type = line.installation_type_id.name
	# 	# 		new_installation_type = installation_type.name
	# 	# 		if old_installation_type != new_installation_type:
	# 	# 			display_message = f"Installation Type: {old_installation_type} -> {new_installation_type}"
	# 	# 			sale.message_post(body=display_message)

	# 	# 	if line.product_template_id and vals.get('product_template_id') and sale:
	# 	# 		product_template = self.env['product.template'].browse(vals.get('product_template_id'))
	# 	# 		old_product_template = line.product_template_id.name
	# 	# 		new_product_template = product_template.name
	# 	# 		if old_product_template != new_product_template:
	# 	# 			display_message = f"Product: {old_product_template} -> {new_product_template}"
	# 	# 			sale.message_post(body=display_message)

	# 	# 	if line.price_unit and vals.get('price_unit') and sale:
	# 	# 		old_price_unit = line.price_unit
	# 	# 		new_price_unit = vals.get('price_unit')
	# 	# 		if old_price_unit != new_price_unit:
	# 	# 			display_message = f"Unit Price: {old_price_unit} -> {new_price_unit}"
	# 	# 			sale.message_post(body=display_message)

	# 	# 	if line.product_uom_qty and vals.get('product_uom_qty') and sale:
	# 	# 		old_product_uom_qty = line.product_uom_qty
	# 	# 		new_product_uom_qty = vals.get('product_uom_qty')
	# 	# 		if old_product_uom_qty != new_product_uom_qty:
	# 	# 			display_message = f"Quantity: {old_product_uom_qty} -> {new_product_uom_qty}"
	# 	# 			sale.message_post(body=display_message)

	# 	result = super().write(values)
	# 	return result



	# GOT DUPLICATED
	# @api.depends('product_id', 'product_uom', 'product_uom_qty')
	# def _compute_price_unit(self):
	# 	xf_sales_auto_price_unit = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sales_auto_price_unit')

	# 	if xf_sales_auto_price_unit:
	# 		super(SaleOrderLine, self)._compute_price_unit()
	# 	else:
	# 		for line in self:
	# 			line.price_unit = 0

	def _convert_to_tax_base_line_dict(self, **kwargs):
		""" Convert the current record to a dictionary in order to use the generic taxes computation method
		defined on account.tax.

		:return: A python dictionary.
		"""
		self.ensure_one()
		return self.env['account.tax']._convert_to_tax_base_line_dict(
			self,
			partner=self.order_id.partner_id,
			currency=self.order_id.currency_id,
			product=self.product_id,
			taxes=self.tax_id,
			price_unit=self.price_unit,
			quantity=self.product_uom_qty_alias or self.product_uom_qty,
			discount=self.discount,
			price_subtotal=self.price_subtotal,
			**kwargs,
		)
	
	@api.depends('product_uom_qty', 'discount', 'price_unit', 'tax_id', 'product_uom_qty_alias')
	def _compute_amount(self):
		res = super(SaleOrderLine, self)._compute_amount()
		return res

	@api.depends('qty_invoiced', 'qty_delivered', 'product_uom_qty', 'state', 'product_uom_qty_alias')
	def _compute_qty_to_invoice(self):
		"""
		Compute the quantity to invoice. If the invoice policy is order, the quantity to invoice is
		calculated from the ordered quantity. Otherwise, the quantity delivered is used.
		"""
		for line in self:
			if line.state in ('sale', 'draft') and not line.display_type:
				if line.product_id.invoice_policy == 'order':
					line.qty_to_invoice = (line.product_uom_qty_alias or line.product_uom_qty) - line.qty_invoiced
				else:
					line.qty_to_invoice = line.qty_delivered - line.qty_invoiced
			else:
				line.qty_to_invoice = 0

	@api.depends('state', 'product_uom_qty', 'qty_delivered', 'qty_to_invoice', 'qty_invoiced')
	def _compute_invoice_status(self):
		"""
		Compute the invoice status of a SO line. Possible statuses:
		- no: if the SO is not in status 'sale', we consider that there is nothing to
		invoice. This is also the default value if the conditions of no other status is met.
		- to invoice: we refer to the quantity to invoice of the line. Refer to method
		`_compute_qty_to_invoice()` for more information on how this quantity is calculated.
		- upselling: this is possible only for a product invoiced on ordered quantities for which
		we delivered more than expected. The could arise if, for example, a project took more
		time than expected but we decided not to invoice the extra cost to the client. This
		occurs only in state 'sale', the upselling opportunity is removed from the list.
		- invoiced: the quantity invoiced is larger or equal to the quantity ordered.
		"""
		precision = self.env['decimal.precision'].precision_get('Product Unit of Measure')
		for line in self:
			if line.state not in ('sale', 'draft'):
				line.invoice_status = 'no'
			elif line.is_downpayment and line.untaxed_amount_to_invoice == 0:
				line.invoice_status = 'invoiced'
			elif not float_is_zero(line.qty_to_invoice, precision_digits=precision):
				line.invoice_status = 'to invoice'
			elif line.state == 'sale' and line.product_id.invoice_policy == 'order' and\
					line.product_uom_qty >= 0.0 and\
					float_compare(line.qty_delivered, line.product_uom_qty, precision_digits=precision) == 1:
				line.invoice_status = 'upselling'
			elif float_compare(line.qty_invoiced, line.product_uom_qty, precision_digits=precision) >= 0:
				line.invoice_status = 'invoiced'
			else:
				line.invoice_status = 'no'

	def _prepare_invoice_line(self, **optional_values):
		"""Prepare the values to create the new invoice line for a sales order line.

		:param optional_values: any parameter that should be added to the returned invoice line
		:rtype: dict
		"""
		self.ensure_one()
		# down_payment_section1 = self.order_id.order_line.filtered(lambda x: x.is_downpayment and x.qty_to_invoice == 1)
		# down_payment_section = self.order_id.order_line.filtered(lambda x: x.is_downpayment)

		# res = {}
		# if self.installation_type_id and self.used_qty == 0 and not down_payment_section2:
		# 	pass
		# else:

		# 	quantity = self.used_qty
		# 	if not down_payment_section:
		# 		if self.installation_type_id:
		# 			quantity = self.used_qty
		# 		else:
		# 			quantity = self.product_uom_qty
		# 	else:
		# 		if self.installation_type_id:
		# 			quantity = self.used_qty
		# 		else:
		# 			quantity = self.product_uom_qty

		item_qty = 0
		item_price_unit = 0
		down_payment_section2 = self.order_id.order_line.filtered(lambda x: x.is_downpayment and x.qty_to_invoice == 0)
		if down_payment_section2:
			item_qty = self.product_uom_qty
			item_price_unit = self.price_unit

		print('self.qty_to_invoice: ', self.qty_to_invoice, '==========')
		res = {
			'display_type': self.display_type or 'product',
			'sequence': self.sequence,
			'name': self.name,
			'product_id': self.product_id.id,
			'product_uom_id': self.product_uom.id,
			'quantity': self.qty_to_invoice,
			'discount': self.discount,
			'price_unit': self.price_unit,
			'tax_ids': [Command.set(self.tax_id.ids)],
			'sale_line_ids': [Command.link(self.id)],
			'is_downpayment': self.is_downpayment,
			'is_lumpsump': True if self.price_total_target else False,
			'is_lumpsum_line': self.is_lumpsum_line,
			'installation_group_id': self.installation_group_id.id,
			'supply_install_id': self.supply_install_id.id,
			'area': self.area,
			'uom_reference': self.uom_reference,
			'item_qty': item_qty,
			'item_price_unit': item_price_unit,
			'price_total_target': self.price_total_target,
			'optional_from_popover': self.optional_from_popover,
		}
		self._set_analytic_distribution(res, **optional_values)
		if optional_values:
			res.update(optional_values)
		if self.display_type:
			res['account_id'] = False
		return res

	@api.depends('order_id.is_touch_up_order','product_id','product_id.detailed_type','order_id.is_self_collect')
	def _compute_route(self):
		for line in self:
			route_delivery = self.env['stock.route'].sudo().search([('company_id','=',self.env.company.id),('touch_up_route','=',True)], limit=1)
			self_collect_route = self.env['stock.route'].sudo().search([('company_id','=',self.env.company.id),('is_self_collect','=',True)], limit=1)
			if line.product_id and line.product_id.detailed_type != 'service' and line.order_id.is_touch_up_order:
				line.route_id = route_delivery if route_delivery else False
			elif self_collect_route and line.order_id.is_self_collect and line.product_id.detailed_type != 'service':
				line.route_id = self_collect_route
			else:
				line.route_id = False