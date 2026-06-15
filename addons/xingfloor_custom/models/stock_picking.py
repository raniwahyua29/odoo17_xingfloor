from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta, date, time, timezone
from dateutil.relativedelta import relativedelta
from collections import Counter
from bs4 import BeautifulSoup
import json
import re
from collections import defaultdict
import logging
import pytz
_logger = logging.getLogger(__name__)
import string
class StockPicking(models.Model):
	_inherit = "stock.picking"

	sale_id = fields.Many2one('sale.order', 'Sale Order', tracking=True)
	sale_user_id = fields.Many2one('res.users', string='Salesperson', compute="_compute_partner_phone", store=True, readonly=True)
	sale_partner_phone = fields.Char(compute="_compute_partner_phone", store=True, tracking=True)
	contact_address = fields.Char(related="partner_id.contact_address", string="Contact Address", store=True)
	jobsite_address = fields.Text('Jobsite Address', tracking=True)
	delivery_address = fields.Text('Delivery Address', tracking=True)
	xf_contractor_id = fields.Many2one('xf.contractor', string="Contractor", tracking=True, domain=[('name', '!=', 'All')])
	contractor_id = fields.Many2one('res.company', string="Contractor (Company)", tracking=True)
	driver_id = fields.Many2one('res.users', string="Driver", tracking=True, default=lambda self: self._get_default_driver())
	helper_ids = fields.Many2many(
		"res.users",
		"stock_picking_helper_rel",
		"order_id",
		"user_id",
		string="Helpers",
		tracking=True,
	)
	driver_domain = fields.Many2many('res.users', compute="_compute_driver_domain", string="Available Driver")
	scheduled_date = fields.Datetime(
		'Scheduled Date', store=True,
		default=False,
		index=True, tracking=True, copy=True,
		compute='_compute_scheduled_date',
		help="Scheduled time for the first part of the shipment to be processed. Setting manually a value here would set it as expected date for all the stock moves.")
	scheduled_day = fields.Char('Scheduled Day', compute="_compute_scheduled_day", tracking=True)
	date_deadline = fields.Datetime(
		"Deadline", compute='_compute_date_deadline', store=True,
		help="Date Promise to the customer on the top level document (SO/PO)")
	move_ids_without_package = fields.One2many(
		'stock.move', 'picking_id', string="Stock move", domain=['|', ('package_level_id', '=', False), ('picking_type_entire_packs', '=', False), ('product_uom_qty', '!=', 0)])
	is_remarked = fields.Boolean('Remark')
	preparation_state = fields.Selection([
		('prepared', 'Prepared'),
		('unprepared', 'Unprepared'),
		('done', 'Done'),
		("", "")
	], string='Preparation Status', default="", compute="_compute_preparation_state")
	do_installation = fields.Selection([
		('yes', 'Yes'),
		('no', 'No'),
		], string="Installation", tracking=True
	)
	reason = fields.Text('Reason', tracking=True)
	is_prepare_type = fields.Boolean('Is Prepare Type', compute="_compute_is_prepare_type")
	show_prepare_buttons = fields.Boolean('Show Prepare Buttons', compute="_compute_show_prepare_buttons")
	is_prepared = fields.Boolean('Is Prepared')
	show_reschedule_button = fields.Boolean('Show Reschedule Button', compute="_compute_show_reschedule_button")
	show_assign_button = fields.Boolean('Show Assign Installer Button', compute="_compute_show_assign_button")
	has_self_collect = fields.Boolean('Has Self Collect', compute="_compute_has_self_collect", store=True, default=False)
	prepared_date = fields.Datetime('Prepared Date', compute="_compute_prepared_date", store=True)
	active = fields.Boolean("Active", default=True)
	combined_group_key = fields.Char(
		string='Group Key',
		compute='_compute_combined_group_key',
		store=True,
	)
	wo_details = fields.Html(string="Work Order Details") 
	installer_data = fields.Json('Installer Data')
	padlock_no = fields.Char('Lock Number', related="sale_id.padlock_no", tracking=True, store=True)
	unique_categ_ids = fields.Many2many('product.category', string="Unique Categories", compute="_compute_move_data", store=True)
	unique_areas = fields.Char(string="Unique Areas", compute="_compute_move_data", store=True)
	total_sqft = fields.Float(string="Total Sqft", compute="_compute_move_data", store=True)
	last_comment = fields.Text('Last Comment', compute="_compute_last_comment", store=True)
	is_touch_up_order = fields.Boolean(related='sale_id.is_touch_up_order', string="Is Touch Up Order")
	touch_up_reason = fields.Text('Touch Up Reason', related='sale_id.touch_up_reason')
	is_topup_order = fields.Boolean(related='sale_id.is_topup_order', string="Is Add On Order")
	is_repair_order = fields.Boolean(related='sale_id.is_repair_order', string="Is Repair Order")
	is_exchange_order = fields.Boolean(related='sale_id.is_exchange_order', string="Is Exchange Order")
	is_sponsor = fields.Boolean(related='sale_id.is_sponsor', string="Is Sponsor Order")
	is_other_order = fields.Boolean(related='sale_id.is_other_order', string="Is Other Order")
	is_today_and_tomorrow = fields.Boolean(
		string="Scheduled for Today Until Tomorrow",
		compute="_compute_is_today_and_tomorrow",
		search="_search_is_today_and_tomorrow", 
		store=False,
	)
	color = fields.Integer(string='Color Index')
	is_salesperson = fields.Boolean('Hide sensitive info for salesperson', compute="_compute_is_salesperson")
	hide_sensitive_info = fields.Boolean(compute="_compute_hide_sensitive_info")
	is_installer_data_empty = fields.Boolean(string='Is Installer Data Empty', compute="_compute_is_installer_data_empty")
	state = fields.Selection(
		selection_add=[
		('draft', 'Draft'),
		('waiting', 'Waiting Another Operation'),
		('confirmed', 'Waiting'),
		('assigned', 'Ready'),
		('done', 'Done'),
		('cancel', 'Cancelled'),
	], string='Status', compute='_compute_state',
		copy=False, index=True, readonly=True, store=True, tracking=True,
		help=" * Draft: The transfer is not confirmed yet. Reservation doesn't apply.\n"
			 " * Waiting another operation: This transfer is waiting for another operation before being ready.\n"
			 " * Waiting: The transfer is waiting for the availability of some products.\n(a) The shipping policy is \"As soon as possible\": no product could be reserved.\n(b) The shipping policy is \"When all products are ready\": not all the products could be reserved.\n"
			 " * Ready: The transfer is ready to be processed.\n(a) The shipping policy is \"As soon as possible\": at least one product has been reserved.\n(b) The shipping policy is \"When all products are ready\": all product have been reserved.\n"
			 " * Done: The transfer has been processed.\n"
			 " * Cancelled: The transfer has been cancelled.")
	postpone_reason = fields.Text(string="Postpone Reason", tracking=True)
	postpone_request_date = fields.Datetime(string="Postpone Requested Date")
	postpone_requestor = fields.Many2one('res.users', string="Requestor")
	is_postpone_date_red = fields.Boolean(string="Is Postpone Date Red", compute="_compute_is_postpone_date_red", store=False)
	previous_state = fields.Selection([
		('draft', 'Draft'),
		('waiting', 'Waiting Another Operation'),
		('postpone_requested', 'Requesting Postpone'),
		('postponed', 'Postponed'),
		('confirmed', 'Waiting'),
		('assigned', 'Ready'),
		('done', 'Done'),
		('cancel', 'Cancelled'),
	], string='Previous State Before Request Postpone')
	task_ids = fields.Many2many('project.task', string="Assigned Tasks", compute="_compute_task_ids", store=True)
	is_immediate_payment = fields.Boolean('Is Payment Term Immediate', compute="_compute_is_immediate_payment")
	is_reserve_order = fields.Boolean('Is Reserve Order', compute="_compute_is_reserve_order" )
	increase_reason = fields.Text('Increase Reason')
	attention = fields.Char('Attention', related="sale_id.attention")
	phone_attention = fields.Char('Phone Attention', related="sale_id.phone_attention")
	note_text = fields.Text('Note', compute="_compute_note_text", store=True, tracking=True)
	trip_move_id = fields.Many2one('account.move', 'Trip Journal Entry')
	currency_id = fields.Many2one('res.currency', related="company_id.currency_id")
	currency_rate = fields.Float('Rate', tracking=True, digits=(12, 12))
	currency_date = fields.Datetime('Currency Date', tracking=True)
	purchase_currency_id = fields.Many2one('res.currency', related="purchase_id.currency_id")
	is_dummy_driver = fields.Boolean(string="Dummy Driver")
	hide_sensitive_info = fields.Boolean(string="Hide Info")
	is_postpone = fields.Boolean(string="Is Postpone", tracking=True)
	is_bring_together = fields.Boolean(string="Is Bring Together", compute='_compute_is_bring_together', store=True, tracking=True,)

	commission_plan_frozen = fields.Boolean(
		'Freeze Plan', tracking=True,
		help="Whether the commission plan is frozen. When checked, the commission plan won't automatically be updated according to the partner level.")
	commission_plan_id = fields.Many2one(
		'commission.plan',
		'Commission Plan',
		compute='_compute_commission_plan',
		inverse='_set_commission_plan',
		store=True,
		tracking=True,
		help="Takes precedence over the Referrer's commission plan.")
	commission = fields.Monetary(string='Commission', compute="_compute_commission_amount", store=True)
	referrer_id = fields.Many2one('res.partner', 'Referrer', domain=lambda self: self._get_domain_referral(), tracking=True, compute="_compute_referral", store=True)
	xf_delivery_status  = fields.Selection([
		('no_action', 'No Action'),
		('ongoing', 'Today'),
		('delayed', 'Delayed'),
		('done', 'Done'),
	], string='Delivery Status', default='no_action', tracking=True)
	is_floor_uneven = fields.Boolean(string="Floor Uneven", tracking=True, related="sale_id.is_floor_uneven", store=True, readonly=False)
	task_id = fields.Many2one('project.task', 'Installation Ref')
	is_lh_order = fields.Boolean('LH Order')
	xf_prepare_state = fields.Selection([
		('self_collect', 'Self Collect'),
		('collected', 'Collected'),
		('prepared', 'Prepared'),
		('unprepared', 'Unprepared'),
	], string='XF Prepare State', compute="_compute_xf_prepare_state", store=True)
	xf_delivery_state = fields.Selection([
		('complete', 'Complete'),
		('prepared', 'Prepared'),
		('unprepared', 'Unprepared'),
		('postpone_requested', 'Postpone Requested'),
	], string='XF Delivery State', compute="_compute_xf_delivery_state", store=True)
	is_reserve_order = fields.Boolean('Is Reserve Order', related="sale_id.is_reserve_order", store=True)
	shipping_to = fields.Char(string="Ship To", store=True)
	show_shipping_to = fields.Boolean(string="Show Ship To", compute="_compute_show_shipping_to", store=False)
	reserve_date = fields.Datetime('Reservation Date')
	acknowledge = fields.Boolean('Acknowledge', default=False)
	planning_id = fields.Many2one('planning.slot', 'Planning')
	comment = fields.Text('Comment')
	bring_together_user_ids = fields.Many2many('res.users','stock_picking_bring_together_user_rel','picking_id','user_id',string='Bring Together Users',compute='_compute_bring_together_user_ids',store=True,)

	@api.depends('sale_id','sale_id.order_line.is_bring_together',)
	def _compute_is_bring_together(self):
		for picking in self:
			if picking.sale_id:
				picking.is_bring_together = any(
					sol.is_bring_together
					for sol in picking.sale_id.order_line
				)
			else:
				picking.is_bring_together = False

	@api.depends('sale_id','sale_id.order_line.is_bring_together','sale_id.order_line.xf_project_subtask_ids.is_bring_together','sale_id.order_line.xf_project_subtask_ids.user_ids','move_ids.is_bring_together',)
	def _compute_bring_together_user_ids(self):
		for picking in self:
			if not picking.sale_id:
				picking.bring_together_user_ids = False
				continue

			users = self.env['res.users']
			for sol in picking.sale_id.order_line.filtered('is_bring_together'):
				for subtask in sol.xf_project_subtask_ids.filtered('is_bring_together'):
					users |= subtask.user_ids

			picking.bring_together_user_ids = users

	def unlink(self):
		for pick in self:
			if pick.picking_type_code == 'outgoing' and pick.planning_id:
				pick.planning_id.with_context(cancel_delivery=True).unlink()
		return super().unlink()

	def action_to_acknowledge(self):
		for pick in self:
			pick.write({'acknowledge': True})
		return

	def action_to_unacknowledge(self):
		for pick in self:
			pick.write({'acknowledge': False})
		return

	# @api.model
	# def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
	# 	print(self.env.context, 'aaaaaaaaaa')
	# 	context = dict(self.env.context)
	# 	if context.get('default_partner_id') and context.get('active_model') == 'sale.order':
	# 		print('masuk???????????????????/')
	# 		context.update({"search_default_not_cancelled": 1})

	# 	print('context: ', context, '================')
		
	# 	records = self.search_fetch(domain, specification.keys(), offset=offset, limit=limit, order=order)
	# 	values_records = records.web_read(specification)
	# 	return self._format_web_search_read_results(domain, values_records, offset, limit, count_limit)

	# @api.model
	# def get_views(self, views, options=None):
	# 	print(self.env.context, '===================viewwww')
	# 	print('views: ', views, '==============')
	# 	res = super().get_views(views, options)
	# 	print(self.env.context, '===================viewwww2')
	
	# 	return res
	@api.depends('name')
	def _compute_show_shipping_to(self):
		for picking in self:
			name = (picking.name or "").upper()
			picking.show_shipping_to = any(x in name for x in ["XTFGRN", "XTF-GRN"])

	@api.depends('driver_id','driver_id.partner_id','driver_id.partner_id.commission_plan_id')
	def _compute_referral(self):
		for pick in self:
			if pick.driver_id and pick.driver_id.partner_id and pick.driver_id.partner_id.commission_plan_id:
				pick.referrer_id = pick.user_id.partner_id.id
			else:
				pick.referrer_id = False

	def _get_domain_referral(self):
		domain = [('grade_id', '!=', False)]
		salespersons = self.env['res.users'].search([])
		partners = []
		for user in salespersons:
			user_type = user.xf_user_type_ids.mapped('type')
			if user_type and 'salesperson' in user_type:
				partners.append(user.partner_id.id)

		if partners:
			domain = [('grade_id', '!=', False),('id','in',partners)]
		return domain


	@api.depends('referrer_id', 'referrer_id.commission_plan_id')
	def _compute_commission_plan(self):
		for pick in self:
			if pick.referrer_id and pick.referrer_id.commission_plan_id:
				pick.commission_plan_id = pick.referrer_id.commission_plan_id
			else:
				pick.commission_plan_id = False

	def _set_commission_plan(self):
		updated_plan_sale_order = self.filtered(lambda order: not order.commission_plan_frozen and order.referrer_id and order.referrer_id.commission_plan_id != order.commission_plan_id)
		updated_plan_sale_order.commission_plan_frozen = True


	def action_split_delivery(self):
		return {
			'name': 'Split Delivery',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.split.delivery.wizard',
			'view_mode': 'form',
			'target': 'new',
		}

	def action_combine_delivery(self):
		return {
			'name': 'Combine Delivery',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.combine.delivery.wizard',
			'view_mode': 'form',
			'target': 'new',
		}
  
	def action_split_delivery_transfer(self):
		is_picking = self.filtered(lambda x: x.picking_type_code == 'internal' and x.picking_type_id.sequence_code == 'PICK')
		if is_picking:
			raise ValidationError("Sorry, you cannot split from pick transaction. Please select the delivery transaction.")
		return {
			'name': 'Split Delivery Transfer',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.split.delivery.wizard.transfer',
			'view_mode': 'form',
			'target': 'new',
		}

	def action_combine_delivery_transfer(self):
		return {
			'name': 'Combine Delivery Transfer',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.combine.delivery.wizard.transfer',
			'view_mode': 'form',
			'target': 'new',
		}

	def _get_default_driver(self):
		driver_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_driver_user_id'))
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

	def _compute_is_reserve_order(self):
		for record in self:
			record.is_reserve_order = True if record.picking_type_id.sequence_code == 'RSV' else False

	def action_increase_quantity(self):
		xf_increase_prep_qty_line_wiz_ids = []
		for move in self.move_ids_without_package:
			xf_increase_prep_qty_multipleline_wiz_ids = []
			if len(move.move_dest_ids) > 1:
				for dest in move.move_dest_ids:
					if move.product_id.id == dest.product_id.id:
						mutiple_values = {
							'product_id': dest.product_id.id,
							'product_uom_qty': dest.product_uom_qty,
							'quantity': dest.product_uom_qty,
							'move_id': dest.id,
							'sale_line_id': dest.sale_line_id.id,
						}
						xf_increase_prep_qty_multipleline_wiz_ids.append((0,0,mutiple_values))

			values = {
				'product_id': move.product_id.id,
				'product_uom_qty': move.product_uom_qty,
				'quantity': move.quantity,
				'move_id': move.id,
				'sale_line_id': move.sale_line_id.id,
				'dest_move_ids': move.move_dest_ids,
				'xf_increase_prep_qty_multipleline_wiz_ids': xf_increase_prep_qty_multipleline_wiz_ids
			}
			xf_increase_prep_qty_line_wiz_ids.append((0,0,values))

		wiz = self.env['xf.increase.prepare.quantity.wizard'].create({
			'increase_reason': self.increase_reason, 
			'picking_id': self.id,
			'xf_increase_prep_qty_line_wiz_ids': xf_increase_prep_qty_line_wiz_ids
		})
		return {
			"name": "Increase Prepare Quantity",
			"type": "ir.actions.act_window",
			"res_model": "xf.increase.prepare.quantity.wizard",
			'view_mode': 'form',
			'res_id': wiz.id,
			'target': 'new',
		}

	def _check_red_date(self, delivery_date):
		if not delivery_date:
			delivery_date = (datetime.now() + timedelta(days=1)).date()
		default_max_delivery = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries'))
		schedule_config = self.env['xf.schedule.configuration'].sudo().search([('date', '=', delivery_date)], limit=1)
		max_delivery_limit = schedule_config.do_number_of_task if schedule_config else default_max_delivery
		start_of_day = datetime.combine(delivery_date, datetime.min.time())
		end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
		sale_orders = self.env['sale.order'].sudo().search_count([
			('delivery_date', '>=', start_of_day),
			('delivery_date', '<=', end_of_day),
			('state', '!=', 'cancel'),
		])
		if sale_orders > max_delivery_limit:
			return True
		return False

	@api.depends('postpone_request_date')
	def _compute_is_postpone_date_red(self):
		for record in self:
			record.is_postpone_date_red = False
			
			dt = record.postpone_request_date
			if not dt:
				continue 
			
			if isinstance(dt, str):
				dt = fields.Datetime.from_string(dt)

			default_max_delivery = int(record.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries', 0))
			schedule_config = record.env['xf.schedule.configuration'].sudo().search([('date', '=', dt.date())], limit=1)
			max_delivery_limit = schedule_config.do_number_of_task if schedule_config else default_max_delivery

			start_of_day = dt.replace(hour=0, minute=0, second=0, microsecond=0)
			end_of_day = dt.replace(hour=23, minute=59, second=59, microsecond=999999)

			sale_orders = record.env['sale.order'].sudo().search_count([
				('delivery_date', '>=', start_of_day),
				('delivery_date', '<=', end_of_day),
				('state', '!=', 'cancel'),
			])
			if sale_orders > max_delivery_limit:
				record.is_postpone_date_red = True

	@api.depends('sale_id.payment_term_id')
	def _compute_is_immediate_payment(self):
		for record in self:
			default_immediate_payment = int(record.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_immediate_payment_term_id'))
			current_payment_term = record.sale_id.payment_term_id.id
			if default_immediate_payment == current_payment_term:
				record.is_immediate_payment = True
			else:
				record.is_immediate_payment = False

	@api.depends('installer_data')
	def _compute_task_ids(self):
		for picking in self:
			if not picking.is_installer_data_empty:
				picking.task_ids = [(5, 0, [])] 
				continue
			
			try:
				data = json.loads(picking.installer_data)
				if "lines" in data:
					task_ids = [line["task_id"] for line in data["lines"] if "task_id" in line]
			except json.JSONDecodeError:
				pass
			picking.task_ids = [(6, 0, task_ids)]

	@api.depends("installer_data")
	def _compute_is_installer_data_empty(self):
		for record in self:
			record.is_installer_data_empty = False
			if record.installer_data:
				try:
					data = json.loads(record.installer_data)
					if isinstance(data, dict) and 'lines' in data:
						record.is_installer_data_empty = any('task_id' in line for line in data['lines'])
				except json.JSONDecodeError:
					pass
			

	@api.depends("sale_user_id")
	def _compute_hide_sensitive_info(self):
		current_user = self.env.user
		for record in self:
			is_salesperson = "salesperson" in current_user.xf_user_type_ids.mapped("type")
			record.hide_sensitive_info = is_salesperson and record.sale_user_id != current_user


	def _compute_is_salesperson(self):
		for record in self:
			user_type = self.env.user.xf_user_type_ids.mapped('type')
			if 'salesperson' in user_type:
				record.is_salesperson = True
			else:
				record.is_salesperson = False


	@api.depends("scheduled_date")
	def _compute_is_today_and_tomorrow(self):
		today = datetime.today() 
		for record in self:
			if record.scheduled_date:
				start_of_day = datetime.combine(today.date(), datetime.min.time())
				end_of_tomorrow = start_of_day + timedelta(days=2) - timedelta(seconds=1) 
				record.is_today_and_tomorrow = start_of_day <= record.scheduled_date <= end_of_tomorrow
			else:
				record.is_today_and_tomorrow = False

	@api.model
	def _search_is_today_and_tomorrow(self, operator, value):
		today = datetime.today().date()
		if operator == "=" and value is True:
			start_of_day = datetime.combine(today, datetime.min.time())
			end_of_tomorrow = start_of_day + timedelta(days=2) 
			return [('scheduled_date', '>=', start_of_day), ('scheduled_date', '<', end_of_tomorrow)]
		return []
	
	def action_view_delivery_list(self):
		return {
			'type': 'ir.actions.act_window',
			'name': 'Delivery Orders',
			'res_model': 'xf.reschedule.from.picking.wizard',
			'view_mode': 'form',
			'target': 'new',
		}
	
	def read(self, fields=None, load='_classic_read'):
		records = super(StockPicking, self).read(fields=fields, load=load)
		user_type = self.env.user.xf_user_type_ids.mapped('type')

		context = self.env.context
		active_model = context.get('active_model') if context.get('active_model') else False
		params = context.get('params') if context.get('params') else False
		model = ''
		if params and params.get('model'):
			model = params.get('model') if params.get('model') else ''
		if 'admin' not in user_type and len(self) == 1 and self.is_reserve_order and active_model != 'product.template' and active_model != 'product.product' and active_model != 'sale.order':
			if model == 'sale.order':
				pass
			else:
				raise ValidationError("Only admin allowed to do this operation.")
		return records
	
	@api.model
	def read_group(self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True):
		res = super(StockPicking, self).read_group(domain, fields, groupby, offset=offset, limit=limit, orderby=orderby, lazy=lazy)
		context = self.env.context
		if 'driver_id' in groupby:
			# Get all drivers
			all_drivers = self.env['res.users'].search([('xf_user_type_ids.type', 'in', ['driver'])])
			existing_driver_ids = {r['driver_id'][0] for r in res if r['driver_id']}

			for driver in all_drivers:
				if driver.id not in existing_driver_ids:
					res.append({
						'driver_id': (driver.id, driver.name),
						'activity_state': False,
						'__count': 0,
						'__domain': [
							'&', '&',
							('picking_type_code', '=', 'outgoing'),
							('driver_id', '=', driver.id),
							('activity_state', '=', False)
						]
					})
		return res

	@api.depends('message_ids','message_ids.message_type')
	def _compute_last_comment(self):
		for data in self:
			if data.message_ids:
				comment_lines = data.message_ids.filtered(lambda x: x.message_type == 'comment')
				last_three_comments = comment_lines.sorted(key=lambda x: x.id, reverse=True)[:3]
				last_comment = ''
				for comment in last_three_comments:
					author = comment.author_id.name
					comment_date = comment.date.strftime('%d/%m/%Y')
					clean_comment = BeautifulSoup(comment.body, "html.parser").get_text(strip=True)
					last_comment += f"{author} - {comment_date} {clean_comment}<br />"
				data.last_comment = last_comment
			else:
				data.last_comment = ''


	@api.depends('move_ids_without_package', 'move_ids_without_package.area', 'move_ids_without_package.sqft')
	def _compute_move_data(self):
		for picking in self:
			categ_ids_set = set()
			areas_set = set()
			total_sqft = 0.0
			
			for move in picking.move_ids_without_package:
				if move.categ_id:
					categ_ids_set.add(move.categ_id.id)
				if move.area:
					areas_set.add(move.area)

				total_sqft += move.sqft
				
			picking.unique_categ_ids = [(6, 0, sorted(categ_ids_set))]
			picking.unique_areas = ", ".join(sorted(areas_set)) if areas_set else "No Area"
			picking.total_sqft = total_sqft

	@api.depends('scheduled_date', 'driver_id', 'driver_id.xf_user_type_ids')
	def _compute_combined_group_key(self):
		for record in self:
			driver = record.driver_id
			is_driver = any(t.type == 'driver' for t in driver.xf_user_type_ids)
			if record.scheduled_date and is_driver:
				formatted_date = record.scheduled_date.strftime('%d-%m-%Y')
				record.combined_group_key = f"{formatted_date} - {driver.name}"
			else:
				record.combined_group_key = False
			
	@api.model
	def create(self, vals):
		picking_type = self.env['stock.picking.type'].browse(vals.get('picking_type_id'))
		
		sale = False
		
		if vals.get('sale_id'):
			sale = self.env['sale.order'].browse(vals.get('sale_id'))
		
		if not sale:
			origin = vals.get('origin') or self.env.context.get('origin')
			if origin:
				sale = self.env['sale.order'].search([
					'|',
					('name', '=', origin),
					('quotation_number', '=', origin)
				], limit=1)
		
		if sale:
			vals['origin'] = sale.name
			vals['sale_id'] = sale.id
		
		backorder_id = self.env['stock.picking'].browse(vals.get('backorder_id'))
		
		vals['scheduled_date'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
  
		date = datetime.strptime(str(vals.get('scheduled_date')), '%Y-%m-%d %H:%M:%S')
		year = date.strftime('%y')
		month = date.strftime('%m')

		sequence = False
		context = self.env.context
		is_combine = context.get('is_combine')

		if picking_type.code == 'outgoing' and picking_type.sequence_code == 'RSV':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.stock.reserve'),('company_id','=',self.env.company.id)], limit=1)
		elif picking_type.code == 'internal':
			if is_combine == True:
				sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.stock.sales.return'),('company_id','=',self.env.company.id)], limit=1)
			else:
				sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.stock.prepare'),('company_id','=',self.env.company.id)], limit=1)
		elif picking_type.code == 'outgoing':
			vals['prepared_date'] = datetime.now()
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.stock.picking'),('company_id','=',self.env.company.id)], limit=1)
		elif picking_type.code == 'incoming' and picking_type.sequence_code == 'IN':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.stock.receipt'),('company_id','=',self.env.company.id)], limit=1)
		elif picking_type.code == 'incoming' and picking_type.sequence_code == 'RET':
			vals['prepared_date'] = datetime.now()
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.stock.sales.return'),('company_id','=',self.env.company.id)], limit=1)

		is_split = context.get('is_split')
		
		context = self.env.context
		if context.get('origin'): 
			sale = self.env['sale.order'].search([('name','=',context.get('origin'))], limit=1)

		if sequence and not (
			sale.is_touch_up_order or sale.is_topup_order or sale.is_repair_order
			or sale.is_exchange_order or sale.is_other_order or sale.is_warranty_order
			or backorder_id.is_touch_up_order or backorder_id.is_topup_order
			or backorder_id.is_repair_order
		) or not (sale.sale_id or sale.exchange_sale_id or sale.topup_sale_id or sale.is_warranty_order):
			if is_split != True:
				prefix = sequence.prefix or ''
				if sale and not sale.is_reserve_order:
					so_number = sale.name.split('-')[-1]
					base_name = f"{prefix}{so_number}"

					Pick = self.env['stock.picking'].sudo()
					if vals.get('picking_type_id'):
						pickings = Pick.search([('sale_id','=',sale.id)])
						if pickings:
							pickings = pickings.filtered(lambda x: x.picking_type_id.id == vals.get('picking_type_id'))

						# loop huruf A-Z
						list_letter = []
						for letter in string.ascii_uppercase:

							for current_pick in pickings:
								if current_pick.name:
									split_name = current_pick.name.split('-')
									if len(split_name) >= 3:
										letter_name = split_name[2]
										if letter_name not in list_letter:
											list_letter.append(split_name[2])

						next_string = False
						for letter in string.ascii_uppercase:
							if letter not in list_letter:
								next_string = letter
								break


						max_loop = 5
						max_num = 0
						while True:
							max_num += 1
							# next_number = f"{prefix}{year}{month}{str(max_num).zfill(padding)}"
							next_number = f"{base_name}-{letter}"
							if not self.env['stock.picking'].search([('name', '=', next_number)], limit=1):
								vals['name'] = next_number
								break

							if max_num > max_loop:
								raise ValidationError("Sequence number for picking/delivery is not found. Please check with your administrator.")

				elif sale.is_reserve_order:
					pass
				else:
					prefix = sequence.prefix or ''
					padding = sequence.padding or 0
					last_pick = self.env['stock.picking'].sudo().search([('name', 'like', f"{prefix}{year}{month}%"),  ('is_touch_up_order', '=', False), ("is_topup_order", '=', False)], order='name desc', limit=1)
					
					number = sequence.number_next_actual
					if last_pick and prefix in last_pick.name and not number:
						last_number = last_pick.name.replace(f"{prefix}{year}{month}", '')
						if last_number.isdigit():
							number = int(last_number) + sequence.number_increment

					max_loop = 5
					max_num = 0
					while True:
						max_num += 1
						next_number = f"{prefix}{year}{month}{str(number).zfill(padding)}"
						if not self.env['stock.picking'].search([('name', '=', next_number)]):
							vals['name'] = next_number
							sequence.number_next_actual = number + sequence.number_increment
							break
						number += sequence.number_increment
						if max_num > max_loop:
							raise ValidationError("Sequence number for picking/delivery is not found. Please check with your administrator.")

		elif sequence and not sale.is_reserve_order and (sale.is_touch_up_order or sale.is_topup_order or sale.is_repair_order or sale.is_exchange_order or sale.is_other_order or sale.is_warranty_order or backorder_id.is_touch_up_order or backorder_id.sale_id.is_topup_order or backorder_id.is_repair_order) and (sale.is_warranty_order or sale.sale_id or sale.exchange_sale_id or sale.topup_sale_id):
			if is_split != True:

				prefix = sequence.prefix or ''
				padding = sequence.padding or 0
				current_year = str(fields.Date.today().year)
				if sale:
					so_number = sale.name.split('-')[-1]
					if sale.sale_id:
						if sale.is_repair_order:
							parts = sale.name.split('-')
							if len(parts) > 1:
								base_number = '-'.join(parts[1:])
								so_number = base_number if base_number.startswith(current_year) and '-R' in base_number else f"{base_number}-R"
							else:
								base_number = sale.name
								so_number = base_number if base_number.startswith(current_year) and '-R' in base_number else f"{base_number}-R"

							if '-R-' in so_number:
								so_number = so_number.replace('-R-', '-R')
				
						elif sale.is_touch_up_order:
							parts = sale.name.split('-')
							if len(parts) > 1:
								base_number = '-'.join(parts[1:])
								so_number = base_number if base_number.startswith(current_year) and '-T' in base_number else f"{base_number}-T"
							else:
								base_number = sale.name
								so_number = base_number if base_number.startswith(current_year) and '-T' in base_number else f"{base_number}-T"

							if '-T-' in so_number:
								so_number = so_number.replace('-T-', '-T')


						elif sale.is_other_order:
							parts = sale.name.split('-')
							if len(parts) > 1:
								base_number = '-'.join(parts[1:])
								so_number = base_number if base_number.startswith(current_year) and '-OR' in base_number else f"{base_number}-OR"
							else:
								base_number = sale.name
								so_number = base_number if base_number.startswith(current_year) and '-OR' in base_number else f"{base_number}-OR"

							if '-OR-' in so_number:
								so_number = so_number.replace('-OR-', '-OR')
						else:
							so_number = sale.name.split('-')[1]

					if sale.topup_sale_id:
						if '-' in sale.name:
							so_number = sale.name.split('-')[1] + '-TP'
						else:
							so_number = sale.name + '-TP'
					if sale.exchange_sale_id:
						if '-' in sale.name:
							so_number = sale.name.split('-')[1] + '-EO'
						else:
							so_number = sale.name

					if sale.is_warranty_order:
						warranty_seq = self.env['ir.sequence'].sudo().search([
							('code', '=', 'xf.warranty.order'),
							('company_id', '=', self.env.company.id)
						], limit=1)
						if not warranty_seq:
							raise UserError("Sequence 'xf.warranty.order' tidak ditemukan.")

						current_next = warranty_seq.number_next_actual
						so_num = current_next - 1

						full_num = f"20{str(so_num).zfill(warranty_seq.padding)}"

						vals['origin'] = f"SO-{full_num}-WRT"
						base_name = f"{prefix}{full_num}-WRT"

						existing_picks = self.env['stock.picking'].sudo().search([
							('name', 'like', f"{base_name}-%")
						], order='name desc')

						next_letter = 'A'
						if existing_picks:
							last_name = existing_picks[0].name
							last_suffix = last_name.split('-')[-1]
							if last_suffix.isalpha() and len(last_suffix) == 1:
								next_letter = chr(ord(last_suffix) + 1)

						vals['name'] = f"{base_name}-{next_letter}"


					else:
						base_name = f"{prefix}{so_number}"
						existing_picks = self.env['stock.picking'].sudo().search([
							('name', 'like', f"{base_name}-%")
						], order='name desc')

						next_letter = 'A'
						if existing_picks:
							last_name = existing_picks[0].name
							last_suffix = last_name.split('-')[-1]
							if last_suffix.isalpha() and len(last_suffix) == 1:
								next_letter = chr(ord(last_suffix) + 1)
						vals['name'] = f"{base_name}-{next_letter}"
				else:
					prefix = sequence.prefix or ''
					suffix = '-' + '-'.join(sale.name.split('-')[-2:])
					padding = sequence.padding or 0

					last_pick = self.env['stock.picking'].sudo().search([('name', 'like', f"{prefix}{year}{month}%"), ('name', 'like', f"%{suffix}")], order='name desc', limit=1)

					number = 1
					if last_pick and prefix in last_pick.name:
						last_number = last_pick.name.replace(f"{prefix}{year}{month}", "").replace(suffix, "")
						if last_number.isdigit():
							number = int(last_number) + 1

					max_loop = 5
					max_num = 0
					while True:
						max_num += 1
						next_number = f"{prefix}{year}{month}{str(number).zfill(padding)}{suffix}"
						if not self.env['stock.picking'].search([('name', '=', next_number)]):
							vals['name'] = next_number
							break
						number += 1
						if max_num > max_loop:
							raise ValidationError("Sequence number for picking/delivery is not found. Please check with your administrator.")

		if vals.get('origin'):
			if sale:
				vals['sale_id'] = sale.id
				vals['jobsite_address'] = sale.jobsite_address or sale.partner_shipping_id.contact_address_complete
				vals['delivery_address'] = sale.delivery_address or sale.partner_shipping_id.contact_address_complete
				vals['xf_contractor_id'] = sale.xf_contractor_id.id
				vals['driver_id'] = sale.driver_id.id
				vals['is_lh_order'] = sale.is_lh_order
				# if sale.reserve_date:
				# 	vals['reserve_date'] = sale.reserve_date
			if sale.helper_ids:
				vals['helper_ids'] = [(6, 0, sale.helper_ids.ids)]

				
		res = super(StockPicking, self).create(vals)
		for pick in res:
			if pick.driver_id and (pick.picking_type_code == 'outgoing' or (pick.picking_type_code == 'incoming' and pick.sale_id)):
				pick.send_notification(pick.driver_id, "Assign Driver", "You have been assigned to this delivery")
			elif pick.picking_type_code == 'internal':
				user_ids = self.env['res.users'].sudo().search([('xf_user_type_ids.type', '=', 'preparer')])
				pick.send_notification(user_ids, "Create Picking", "New Picking Created!")
				
			if pick.driver_id and pick.driver_id.partner_id and pick.driver_id.partner_id.commission_plan_id:
				pick.referrer_id = pick.driver_id.partner_id

			if res.scheduled_date:
				res._action_update_delivery_status()

			if pick and pick.padlock_no:
				message = f"Padlock No: {pick.padlock_no} from sales order {pick.name}"
				res.message_post(body=message)

		return res

	def _autodone_picking(self, delivery):
		self.ensure_one()
		delivery.button_validate()
		return


	def create_delivery_planning(self, pick, start_datetime, end_datetime):
		company = self.env.company
		resource = self.env['resource.resource'].sudo().search([('user_id','=',pick.driver_id.id)], limit=1)
		planning = self.env['planning.slot'].sudo().create({
			'start_datetime': start_datetime,
			'end_datetime': end_datetime,
			'user_id': pick.driver_id.id,
			'sale_id': pick.sale_id.id,
			'picking_id': pick.id,
			'is_delivery': True,
			'role_id': company.driver_role_id.id,
			'state': 'published',
			'date_type': 'delivery',
			'resource_id': resource.id,
		})
		planning.sudo().write({
			'customer_id': pick.partner_id.id,
			'role_id': company.driver_role_id.id
		})
		planning.sudo().onchange_picking()
		pick.sudo().write({'planning_id': planning.id})
		return

	def write(self, vals):
		for pick in self:

			sync_postpone_vals = {}
			if 'is_postpone' in vals:
				sync_postpone_vals['is_postpone'] = vals['is_postpone']
			if 'postpone_reason' in vals:
				sync_postpone_vals['postpone_reason'] = vals['postpone_reason']

			if sync_postpone_vals and pick.planning_id:
				pick.planning_id.sudo().with_context(skip_sync_subtask=True).write(sync_postpone_vals)
		
			if pick.is_reserve_order:
				pick.action_confirm()

			old_driver = pick.driver_id
			if vals.get('jobsite_address') and pick.sale_id and pick.sale_id.jobsite_address != vals.get('jobsite_address'):
				pick.sale_id.jobsite_address = vals.get('jobsite_address')
				if pick.sale_id.invoice_ids:
					for inv in pick.sale_id.invoice_ids:
						inv.jobsite_address = vals.get('jobsite_address')
			elif vals.get('jobsite_address') == False:
				vals['jobsite_address'] = pick.sale_id.partner_shipping_id.contact_address_complete
				if pick.sale_id.invoice_ids:
					for inv in pick.sale_id.invoice_ids:
						inv.jobsite_address = pick.sale_id.partner_shipping_id.contact_address_complete
			else:
				pass

			if vals.get('xf_contractor_id') and pick.sale_id and pick.sale_id.xf_contractor_id.id != vals.get('xf_contractor_id'):
				pick.sale_id.xf_contractor_id = vals.get('xf_contractor_id')
			else:
				pass

			if vals.get('do_installation') and vals.get('do_installation') != pick.do_installation:
				if pick.sale_id:
					if pick.sale_id.tasks_ids and vals.get('do_installation') == 'no':
						for task in pick.sale_id.tasks_ids:
							if task and task.project_task_type == 'installation':
								users = pick.sale_id.user_id | self.env['res.users'].search([('xf_user_type_ids.type', '=', 'admin')])
								summary = "Installation Notification"
								
								note = f"Not able to do installation - {task.name}"
								self.send_notification(users, summary, note)
			else:
				pass

			if vals.get('scheduled_date') and not pick.scheduled_date and not pick.planning_id and \
				not self.env.context.get('confirm_sales_order') and \
				not self.env.context.get('planning_from_split') and \
				not self.env.context.get('planning_from_combine') and \
				pick.picking_type_code == 'outgoing' and not pick.sale_id.is_self_collect:
				start_datetime = fields.Datetime.to_datetime(vals.get('scheduled_date'))
				end_datetime = start_datetime + relativedelta(hours=2)
				pick.create_delivery_planning(pick, start_datetime, end_datetime)

			if vals.get('scheduled_date') and pick.scheduled_date and vals['scheduled_date'] != pick.planning_id.start_datetime and pick.planning_id:
				print('masukkkkkkk...')
				pick.planning_id.with_context(skip_reschedule_wizard=True).sudo().write({'start_datetime': vals['scheduled_date'], 'end_datetime': vals['scheduled_date'] + relativedelta(hours=2)})

		res = super(StockPicking, self).write(vals)

		for pick in self:
			if vals.get('scheduled_date') and pick.sale_id and pick.state not in ['done', 'cancel']:
				if self.env.context.get('reschedule_reason'):
					reason = self.env.context.get('reschedule_reason')
					new_date = vals.get('scheduled_date')

					if pick.picking_type_code == 'outgoing':
						pick.sale_id.delivery_date = new_date

						users = pick.sale_id.user_id | pick.driver_id
						summary = "Reschedule Delivery Date"
						note = f"{pick.name} rescheduled to {new_date}. Reason: {reason}"
						self.send_notification(users, summary, note)
						pick.sale_id.message_post(body=f"{pick.name} rescheduled to {new_date}. Reason: {reason}")

					elif pick.picking_type_code == 'internal':
						summary = "Reschedule Picking Date"
						note = f"{pick.name} rescheduled to {new_date}. Reason: {reason}"
						self.send_notification(pick.sale_id.user_id, summary, note)
						pick.sale_id.message_post(body=note)


			print('vals: ', vals, '==============')
			if vals.get('driver_id'):
				if pick.picking_type_code == 'outgoing':
					if pick.sale_id:
						driver_id = self.get_most_common('outgoing', 'driver_id')
						pick.sale_id.driver_id = driver_id
						for prepare in pick.sale_id.picking_ids:
							if prepare.picking_type_code == 'internal' and prepare.driver_id.id != vals.get('driver_id') and prepare.state not in ['state', 'done']:
								prepare.driver_id = driver_id

						summary = "Reassign Driver"
						
						note = f"You have been replaced with {pick.driver_id.name} as the driver for this pick."
						self.send_notification(old_driver, summary, note)
						
						note = "You have been assigned as the driver for this pick."
						self.send_notification(pick.driver_id, summary, note)

						note = f"Driver changed from {old_driver.name if old_driver else 'None'} to {pick.driver_id.name}."
						self.send_notification(pick.sale_id.user_id, summary, note)

					if pick.planning_id:
						if not pick.planning_id.user_id:
							pick.planning_id.sudo().action_send()
						resource = self.env['resource.resource'].sudo().search([('user_id','=',pick.driver_id.id)], limit=1)
						if resource:
							pick.planning_id.resource_id = resource
						pick.planning_id.user_id = pick.driver_id

			if vals.get('helper_ids') and pick.picking_type_code == 'outgoing' and pick.planning_id:
				pick.planning_id.helper_ids = False
				pick.planning_id.helper_ids = pick.helper_ids


			if vals.get('note') and pick.driver_id:
				summary = f"Note: {pick.name}"
				note = f"{vals.get('note')}"

				try:
					if note:
						note = re.match(r"<(\w+)(?:\s[^>]*)?>(.*?)<\/\1>", note, re.DOTALL).group(2)
				except AttributeError:
					pass
 
				if not self.env.context.get('instruction'):
					if self.picking_type_code == 'internal':
						preparers = self.env['res.users'].sudo().search([('xf_user_type_ids.type', '=', 'preparer')])
						self.send_notification(preparers, summary, note)
					elif self.picking_type_code == 'outgoing':
						self.send_notification(pick.driver_id, summary, note)

			if vals.get('scheduled_date'):
				pick._action_update_delivery_status()

			# if 'is_floor_uneven' in vals:
			# 	if pick.sale_id:
			# 		pick.sale_id._update_is_floor_uneven()
					
			if pick.planning_id:
				pick.planning_id.sudo().onchange_picking()
		return res

	@api.depends('move_ids_without_package.product_id','move_ids_without_package.product_id.categ_id','commission_plan_id','state')
	def _compute_commission_amount(self):
		for pick in self:
			amount = 0
			if pick.commission_plan_id and pick.state == 'done':
				for move in pick.move_ids_without_package:
					rule = pick.commission_plan_id.commission_rule_ids.filtered(lambda x: x.category_id.id == move.product_id.categ_id.id)
					if rule:
						rule = rule[0]
						amount += rule.amount * move.quantity
			pick.commission = amount
	
	def generate_commission_amount(self):
		for pick in self:
			amount = 0
			for move in pick.move_ids_without_package:
				rule = pick.commission_plan_id.commission_rule_ids.filtered(lambda x: x.category_id.id == move.product_id.categ_id.id)
				if rule:
					rule = rule[0]
					amount += rule.amount
			pick.commission = amount
		return

	def _create_trip_entries(self, move_have_stock_valuation, pick):
		move_have_stock_valuation = move_have_stock_valuation[0]
		stj = move_have_stock_valuation.stock_valuation_layer_ids[0].account_move_id
		# trip_fee = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_trip_fee'))
		# touchup_trip_fee = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_trip_fee'))
		# xf_trip_fee_account_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_trip_fee_account_id'))
		# xf_trip_fee_cogs_account_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_trip_fee_cogs_account_id'))
		# xf_default_journal_entry_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_journal_entry_id'))

		trip_fee = self.env.company.xf_trip_fee
		touchup_trip_fee = self.env.company.xf_touchup_trip_fee
		xf_trip_fee_account_id = self.env.company.xf_trip_fee_account_id.id
		xf_trip_fee_cogs_account_id = self.env.company.xf_trip_fee_cogs_account_id.id
		xf_default_journal_entry_id = self.env.company.xf_default_journal_entry_id.id

		if not xf_trip_fee_account_id:
			raise ValidationError("Please setup default account for trip fee journal first!")
		if not xf_trip_fee_cogs_account_id:
			raise ValidationError("Please setup default COGS account for trip fee journal first!")
		if not xf_default_journal_entry_id:
			raise ValidationError("Please setup default journal for trip fee journal first!")

		analytic_account_id = self.env['account.analytic.account'].sudo().search([('is_lh_order','=',True)], limit=1)
		analytic_distribution = {analytic_account_id.id: 100.0} if analytic_account_id else {}
		if stj:
			journal_entries = stj.sudo().copy({'state': 'draft', 'line_ids': [], 'ref': pick.name})
			trip_account = self.env['account.account'].browse(xf_trip_fee_account_id)
			trip_cogs_account = self.env['account.account'].browse(xf_trip_fee_cogs_account_id)

			line_ids = []
			trip_val = {
				'account_id': trip_account.id,
				'name': trip_account.name,
				'debit': 0,
				'credit': trip_fee if not pick.sale_id.is_touch_up_order else touchup_trip_fee,
				'invoice_date': stj.date,
				'date': stj.date,
				'move_id': journal_entries.id,
				'move_type': 'entry'
			}
			line_ids.append((0, 0, trip_val))

			debit_val = {
				'account_id': trip_cogs_account.id,
				'name': trip_cogs_account.name,
				'debit': trip_fee if not pick.sale_id.is_touch_up_order else touchup_trip_fee,
				'credit': 0,
				'invoice_date': stj.date,
				'date': stj.date,
				'move_id': journal_entries.id,
				'move_type': 'entry'
			}
			line_ids.append((0, 0, debit_val))
			journal_entries.update({'journal_id': xf_default_journal_entry_id, 'line_ids': line_ids})
			journal_entries.action_post()
			pick.write({'trip_move_id': journal_entries.id})
			move_ids_without_package = pick.mapped('move_ids_without_package')
			stock_valuation_layer_ids = move_ids_without_package.mapped('stock_valuation_layer_ids')
			stock_journals = stock_valuation_layer_ids.mapped('account_move_id')
			for am in stock_journals:
				am.write({'trip_account_move_id': journal_entries.id})
				if pick.sale_id.is_lh_order:
					for item in am.line_ids:
						item.write({'analytic_account_id': analytic_account_id.id, 'analytic_distribution': analytic_distribution})
		return
	

	@api.depends('scheduled_date')
	def _compute_scheduled_day(self):
		for record in self:
			if record.scheduled_date:
				record.scheduled_day = record.scheduled_date.strftime('%A')
			else:
				record.scheduled_day = False

	@api.depends('move_ids.date_deadline', 'move_type')
	def _compute_date_deadline(self):
		for picking in self:
			if picking.sale_id and picking.picking_type_code != 'incoming':
				picking.date_deadline = picking.sale_id.delivery_date
			else:
				picking.date_deadline = datetime.now()

	def _set_scheduled_date(self):
		for picking in self:
			if picking.state in ('done', 'cancel'):
				raise UserError(_("You cannot change the Scheduled Date on a done or cancelled transfer."))
			picking.move_ids.write({'date': picking.scheduled_date})
	
	@api.depends('sale_id', 'sale_id.user_id', 'partner_id', 'partner_id.phone')
	def _compute_partner_phone(self):
		for record in self:
			if record.sale_id and record.sale_id.user_id:
				record.sale_user_id = record.sale_id.user_id
			else:
				record.sale_user_id = False

			if record.partner_id and record.partner_id.phone:
				record.sale_partner_phone = record.partner_id.phone
			else:
				record.sale_partner_phone = False
	
	def _compute_show_reschedule_button(self):
		for record in self:
			if record.sale_id:
				record.show_reschedule_button = record.sale_id.show_reschedule_button
			else:
				record.show_reschedule_button = False

	def _compute_show_assign_button(self):
		for record in self:
			user_type = self.env.user.xf_user_type_ids.mapped('type')
			if 'admin' not in user_type:
				record.show_assign_button = False
			else:
				record.show_assign_button = True


	@api.depends('sale_id.order_line', 'move_ids_without_package.is_self_collect')
	def _compute_has_self_collect(self):
		for record in self:
			if any(move.is_self_collect for move in record.move_ids):
				record.has_self_collect = True
			else:
				record.has_self_collect = False
	
	def _create_backorder(self):
		backorder = super(StockPicking, self)._create_backorder()
		users = self.env['res.users'].sudo().search([('xf_user_type_ids.type', '=', 'admin')])
		if backorder:
			for pick in backorder:
				if pick.picking_type_code in ['internal', 'outgoing']:
					for move in pick.move_ids_without_package:
						demand_self_collect = self.env['sale.order.line'].search([('order_id', '=', pick.sale_id.id), ('product_id', '=', move.product_id.id)])
						demand_self_collect = sum(demand_self_collect.mapped('self_collect_qty'))
						done_qty = 0.0
						
						for picking in pick.sale_id.picking_ids.filtered(lambda p: p.state == 'done' and p.picking_type_code == move.picking_id.picking_type_code):
							done_moves = picking.move_ids_without_package.filtered(lambda m: m.product_id.id == move.product_id.id)
							done_qty += sum(done_moves.mapped('quantity'))

						self_collect_qty = max(demand_self_collect - done_qty, 0)

						if self_collect_qty > 0:
							move.write({'self_collect_qty': self_collect_qty, 'prepared_qty': self_collect_qty, 'quantity': self_collect_qty})
						else:
							move.write({'self_collect_qty': 0})

					for move in pick.backorder_id.move_ids_without_package:
						move.write({'self_collect_qty': min(move.self_collect_qty, move.quantity)})

					pick.is_prepared = False

					summary = "Create Backorder"
					note = f"New Backorder has been created from {backorder.backorder_id.name}"
					pick.send_notification(users, summary, note)

				for move in pick.move_ids_without_package:
					move.prepared_qty = move.quantity
				
		return backorder

	def _compute_is_prepare_type(self):
		for picking in self:
			picking.is_prepare_type = picking.picking_type_code == 'internal'

	@api.depends('picking_type_id.code', 'sale_id.picking_ids', 'sale_id.picking_ids.picking_type_id.code')
	def _compute_show_prepare_buttons(self):
		for picking in self:
			if picking.picking_type_code == 'internal':
				picking.show_prepare_buttons = True
			elif picking.picking_type_code == 'outgoing':
				has_internal = any(p.picking_type_code == 'internal' for p in picking.sale_id.picking_ids) if picking.sale_id else False
				picking.show_prepare_buttons = not has_internal
			else:
				picking.show_prepare_buttons = False

	@api.depends('scheduled_date')
	def _compute_driver_domain(self):
		for rec in self:
			rec.driver_domain = self.get_available_users('driver', rec.scheduled_date)

	def get_available_users(self, user_type, new_date):
		leave_ids = self.env['hr.leave'].search([
			('state', '=', 'validate'),
			('date_from', '<=', new_date),
			('date_to', '>=', new_date),
		], limit=1)

		user_ids = self.env['res.users'].sudo().search([('xf_user_type_ids.type', '=', user_type)])

		users = user_ids.filtered(
			lambda user: not leave_ids.filtered(
				lambda leave: leave.employee_id.user_id.id == user.id
			)
		)
		return users.ids
	
	def get_most_common(self, picking_type_code, field_name):
		filtered_picking = self.sale_id.picking_ids.filtered(lambda p: p.picking_type_code == picking_type_code and p.state not in ['done', 'cancel'])

		field_values = []
		for picking in filtered_picking:
			field_value = getattr(picking, field_name, None)
			if field_value:
				# If field Many2many or One2many or Many2one
				if isinstance(field_value, models.BaseModel):
					field_values.append(tuple(field_value.ids))
				else:
					field_values.append(field_value)
			
		if field_values:
			# Count the frequency using Counter
			value_counts = Counter(field_values)
			# Find the most frequently
			most_common_value = value_counts.most_common(1)[0][0]
			return most_common_value
		else:
			return False

	def get_earliest_date(self, picking_type_code, field_name):
		filtered_picking = self.sale_id.picking_ids.filtered(
			lambda p: p.picking_type_code == picking_type_code 
			and p.state not in ['done', 'cancel']
		)

		field_values = [
			getattr(picking, field_name, None)
			for picking in filtered_picking
			if getattr(picking, field_name, None)
		]

		if field_values and isinstance(field_values[0], (date, datetime)):
			return min(field_values)
		
		return False

	def action_reschedule(self):
		return {
			"type": "ir.actions.act_window",
			"name": 'Reschedule',
			"res_model": "xf.reschedule.reason.wizard",
			"view_mode": "form",
			"target": "new",
		}
	
	def action_reassign(self):
		return {
			"type": "ir.actions.act_window",
			"name": 'Reassign',
			"res_model": "xf.reassign.wizard",
			"view_mode": "form",
			"target": "new",
		}
	
	def action_reassign_helper(self):
		return {
			"type": "ir.actions.act_window",
			"name": 'Reassign',
			"res_model": "xf.reassign.helper.wizard",
			"view_mode": "form",
			"target": "new",
		}

	def _unready_product_validation_message(self):
		return "Some product is not ready to prepare/deliver."
	
	def _auto_adjust_stock_for_old_order(self, product, location, qty_to_adjust):
		if qty_to_adjust <= 0:
			return
		quants = self.env['stock.quant'].search([
			('product_id', '=', product.id),
			('location_id', '=', location.id)
		])
		current_qty = sum(quants.mapped('quantity'))
		quant = self.env['stock.quant'].sudo().with_context(inventory_mode=True).create({
			'product_id': product.id,
			'location_id': location.id,
			'inventory_quantity': current_qty + qty_to_adjust,
		})
		quant.action_apply_inventory()

	def button_validate(self):
		for pick in self:
			if pick.picking_type_code == 'outgoing' and pick.sale_id:
				has_internal = any(p.picking_type_code == 'internal' for p in pick.sale_id.picking_ids)
				if not has_internal and not pick.is_prepared:
					raise ValidationError("Cannot validate delivery! This delivery has not been prepared yet. Please click 'Prepared' first.")

			if (pick.do_installation == 'no' or not pick.do_installation and not pick.has_self_collect) and pick.picking_type_code == 'outgoing' and pick.sale_id and not pick.reason:
				raise ValidationError("Please fill the reason before validate the picking.")
			elif pick.is_postpone and not pick.postpone_reason:
				raise ValidationError("Please fill the postpone reason before validate the picking.")

			if pick.has_self_collect:
				for move in pick.move_ids_without_package:
					move.write({'quantity': move.product_uom_qty})

			if pick.picking_type_code in ['outgoing', 'internal']:
				product_quantities = {}
				for move in pick.move_ids_without_package:
					if move.product_id.detailed_type == 'product':
						product_quantities[move.product_id] = product_quantities.get(move.product_id, 0) + move.quantity
				
				for product, validate_qty in product_quantities.items():
					if validate_qty > 0:
						domain = [
							('product_id', '=', product.id),
							('status', 'in', ['reserved', 'waiting', 'partial'])
						]
						if pick.sale_id:
							domain.append(('order_id', '!=', pick.sale_id.id))
							
						other_reservations = self.env['xf.soft.reservation'].sudo().search(domain)
						other_reserved_qty = sum(other_reservations.mapped('reserve_qty'))
						
						safe_qty = product.qty_available - other_reserved_qty
						if safe_qty % 2 == 0:
							safe_qty = int(safe_qty)
						if validate_qty % 2 == 0:
							validate_qty = int(validate_qty)
							
						my_reserve_qty = 0
						if pick.sale_id:
							my_reservations = self.env['xf.soft.reservation'].sudo().search([
								('order_id', '=', pick.sale_id.id),
								('product_id', '=', product.id),
								('status', 'in', ['reserved', 'waiting', 'partial'])
							])
							my_reserve_qty = sum(my_reservations.mapped('reserve_qty'))

						cutoff_date_str = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_soft_reservation_cutoff_date')
						cutoff_date = fields.Date.from_string(cutoff_date_str) if cutoff_date_str else False
						is_old_order = cutoff_date and pick.create_date.date() < cutoff_date

						if validate_qty > safe_qty:
							if is_old_order and my_reserve_qty == 0:
								stolen_qty = validate_qty - max(0, safe_qty)
								self._auto_adjust_stock_for_old_order(product, pick.location_id, stolen_qty)
							else:
								raise ValidationError(
									f"Cannot validate picking! You are trying to ship {validate_qty} of {product.name}, "
									f"but {other_reserved_qty} are currently soft-reserved for other orders. "
									f"(Safe quantity to ship: {max(0, safe_qty)})"
								)
								
						if pick.sale_id:
							if pick.picking_type_code == 'internal':
								lines = pick.sale_id.order_line.filtered(lambda l: l.product_id == product)
								outgoing_done_qty = sum(lines.mapped('qty_delivered'))
								
								done_internal_moves = self.env['stock.move'].search([
									('picking_id.sale_id', '=', pick.sale_id.id),
									('picking_id.picking_type_code', '=', 'internal'),
									('product_id', '=', product.id),
									('state', '=', 'done')
								])
								internal_done_qty = 0
								for m in done_internal_moves:
									if m.origin_returned_move_id:
										internal_done_qty -= m.quantity
									else:
										internal_done_qty += m.quantity
								
								total_reservation = my_reserve_qty + outgoing_done_qty
								total_picked = internal_done_qty + validate_qty
								
								if total_picked > total_reservation:
									if is_old_order and my_reserve_qty == 0:
										pass
									else:
										raise ValidationError(
											f"Cannot validate picking! You are trying to pick {validate_qty} of {product.name}, "
											f"but you already picked {internal_done_qty}. "
											f"Your total allowed reservation is {total_reservation} (the rest is in queue)."
										)
							elif pick.picking_type_code == 'outgoing':
								if validate_qty > my_reserve_qty:
									if is_old_order and my_reserve_qty == 0:
										pass
									else:
										raise ValidationError(
											f"Cannot validate delivery! Your remaining soft reservation for {product.name} is only {my_reserve_qty} (the rest is in queue)."
										)

			if pick.currency_id.id != pick.purchase_currency_id.id and pick.currency_date and pick.picking_type_id.sequence_code != 'RET':
				if pick.currency_rate == 0:
					raise UserError("Please fill in the currency date and rate!")

				unit_cost = pick.currency_rate
				new_currency_date = pick.currency_date.date()
				current_currency_rate = pick.purchase_currency_id.rate_ids.filtered(lambda x: x.name == new_currency_date)
				if current_currency_rate:
					current_currency_rate.write({'inverse_company_rate': unit_cost})
				else: 
					new_currency_line = self.env['res.currency.rate'].create({
						'name': new_currency_date,
						'company_id': self.env.company.id, 
						'inverse_company_rate': unit_cost,
						'currency_id': pick.purchase_currency_id.id
					})

		res = super(StockPicking, self).button_validate()
		for pick in self:
			has_account_move_ids = pick.move_ids_without_package.filtered(lambda x: x.account_move_ids)
			if has_account_move_ids and pick.sale_id.is_lh_order:
				analytic_account_id = self.env['account.analytic.account'].sudo().search([('is_lh_order','=',True)], limit=1)
				analytic_distribution = {analytic_account_id.id: 100.0} if analytic_account_id else {}
				for move in has_account_move_ids:
					account_move_ids = move.mapped('account_move_ids')
					for entry in account_move_ids:
						for item in entry.line_ids:
							item.write({'analytic_account_id': analytic_account_id.id, 'analytic_distribution': analytic_distribution})

			if not pick.has_self_collect and pick.picking_type_code != 'incoming':
				unready_product = pick.move_ids_without_package.filtered(lambda x: x.quantity < x.product_uom_qty)
				print(unready_product.product_id.name, '=================')
				print(unready_product.quantity, unready_product.product_uom_qty, '////////////')
				if unready_product:
					raise ValidationError(self._unready_product_validation_message())

			if pick.picking_type_code == 'incoming' and not pick.currency_date and pick.currency_id.id != pick.purchase_currency_id.id and pick.picking_type_id.sequence_code != 'RET':
				raise ValidationError("Please fill the currency date first!")

			if not pick.do_installation and pick.picking_type_code == 'outgoing' and pick.sale_id and not pick.has_self_collect:
				raise ValidationError(_("Installation must be filled before Validate"))
					
			uploaded_files = self.env['sgeede.amazon.object'].sudo().search([
					('res_model', '=', 'stock.picking'), 
					('res_id', '=', pick.id),
					'|',
					('mime_type', 'ilike', 'image/'),
					('mime_type', 'ilike', 'video/'),
			])

			uploaded_files += self.env['sgeede.amazon.object'].sudo().env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id('sale.order', pick.sale_id.id, isDict=False)

			user_type = self.env.user.xf_user_type_ids.mapped('type')
			pick_type = pick.picking_type_code
			paid_invoice_state = all(invoice.payment_state == "paid" for invoice in pick.sale_id.invoice_ids) if pick.sale_id.invoice_ids else False

			if ('salesperson' in user_type and 'admin' not in user_type) and (pick_type == 'outgoing' or pick_type == 'internal'):
				raise ValidationError("Salesperson don't have access right to validate prepare and delivery, please contact admin")

			if pick.state == 'done' and pick.picking_type_code == 'incoming' and pick.return_id:
				for move in pick.move_ids_without_package.filtered(
					lambda m: any(m.product_id == x.product_id for x in pick.move_ids_without_package)
				):
					return_qty = 0
					for move_sale in move.sale_line_id.move_ids:
						if move_sale.picking_id.picking_type_code == 'incoming' and move.picking_id.return_id and move.picking_id.state == 'done':
							return_qty += move.quantity
					balance_qty = move.sale_line_id.product_uom_qty - return_qty
					if move.sale_line_id.qty_delivered != balance_qty:
						move.sale_line_id.qty_delivered = balance_qty

			if pick.state == 'done' and pick.picking_type_code == 'incoming':
				for move in pick.move_ids_without_package:
					if move.product_id.detailed_type == 'product' and move.quantity > 0:
						available_to_allocate = move.quantity
						
						queued_reservations = self.env['xf.soft.reservation'].sudo().search([
							('product_id', '=', move.product_id.id),
							('queue_qty', '>', 0)
						], order='sequence asc')
						
						for reservation in queued_reservations:
							if available_to_allocate <= 0:
								break
								
							fulfill_qty = min(available_to_allocate, reservation.queue_qty)
							
							new_queue = reservation.queue_qty - fulfill_qty
							update_vals = {
								'reserve_qty': reservation.reserve_qty + fulfill_qty,
								'queue_qty': new_queue
							}
							if new_queue <= 0:
								update_vals['eta_date'] = False
								update_vals['po_details'] = False

							reservation.sudo().write(update_vals)
							
							self.env['xf.soft.reservation.history'].sudo().create({
								'reservation_id': reservation.id,
								'action_type': 'updated',
								'description': f"Automatically allocated {fulfill_qty} {move.product_uom.name} from incoming receipt {pick.name}.",
								'user_id': self.env.user.id
							})
							
							available_to_allocate -= fulfill_qty

						# Now update ETA for ALL remaining queued reservations for this product
						remaining_queued = self.env['xf.soft.reservation'].sudo().search([
							('product_id', '=', move.product_id.id),
							('queue_qty', '>', 0)
						], order='sequence asc')
						
						if remaining_queued:
							incoming_pos = self.env['purchase.order.line'].sudo().search([
								('product_id', '=', move.product_id.id),
								('state', 'in', ['purchase', 'done'])
							], order='date_planned asc')
							incoming_po = incoming_pos.filtered(lambda p: p.qty_received < p.product_qty)
							
							total_incoming = sum(p.product_qty - p.qty_received for p in incoming_po)
							
							for req in remaining_queued:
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
								
								req.sudo().write({
									'eta_date': eta_date,
									'po_details': po_details
								})

			if pick.state == 'done' and pick.picking_type_code == 'outgoing':
				for move in pick.move_ids_without_package:
					if move.sale_line_id and move.quantity > 0:
						reservation = self.env['xf.soft.reservation'].sudo().search([
							('sale_line_id', '=', move.sale_line_id.id),
							('product_id', '=', move.product_id.id)
						], limit=1)
						if reservation:
							deduct_qty = move.quantity
							if reservation.reserve_qty >= deduct_qty:
								reservation.reserve_qty -= deduct_qty
							else:
								rem = deduct_qty - reservation.reserve_qty
								reservation.reserve_qty = 0
								reservation.queue_qty = max(0, reservation.queue_qty - rem)
							
							if reservation.reserve_qty <= 0 and reservation.queue_qty <= 0:
								product_id = reservation.product_id.id
								reservation.sudo().unlink()
								
								remaining_reservations = self.env['xf.soft.reservation'].sudo().search([
									('product_id', '=', product_id)
								])
								for i, rem_res in enumerate(remaining_reservations, 1):
									if rem_res.sequence != i:
										rem_res.sudo().write({'sequence': i})

			move_have_stock_valuation = pick.move_ids_without_package.filtered(lambda x: x.stock_valuation_layer_ids)
			if pick.picking_type_code == 'outgoing' and pick.state == 'done' and move_have_stock_valuation:
				self._create_trip_entries(move_have_stock_valuation, pick)

			if pick.picking_type_code == 'internal' and pick.sale_id:

				# Update prepared qty untuk PICK yang sedang divalidasi
				for move in pick.move_ids_without_package:
					move.write({
						'prepared_qty': move.product_uom_qty,
						'quantity': move.product_uom_qty,
					})
					for move_line in move.move_line_ids:
						move_line.write({'quantity': move.product_uom_qty})

				# === FIX: hanya ambil DO yang berhubungan dengan PICK ini ===
				related_do_ids = pick.move_ids_without_package.mapped('move_dest_ids.picking_id').ids
				if not related_do_ids:
					_logger.warning(f"[Validate PICK] No related DO found for {pick.name}, skipping prepared update.")
					continue

				delivery = self.env['stock.picking'].browse(related_do_ids).filtered(
					lambda p: p.state not in ['cancel', 'done']
				)

				for delivery_pick in delivery:
					picking_product_ids = pick.move_ids_without_package.mapped('product_id')

					for move in delivery_pick.move_ids_without_package.filtered(lambda m: m.product_id in picking_product_ids):
						all_internal_picks = pick.sale_id.picking_ids.filtered(
							lambda p: p.picking_type_code == 'internal' and p.state == 'done'
						)
						related_pick_moves = all_internal_picks.mapped('move_ids_without_package').filtered(
							lambda m: m.product_id == move.product_id and m.move_dest_ids.mapped('picking_id') == delivery_pick
						)

						qty = sum(related_pick_moves.mapped('prepared_qty'))
						if qty <= 0:
							_logger.warning(f"[DO Update] Qty total dari PICK untuk {move.product_id.name} = 0, fallback ke product_uom_qty")
							qty = move.product_uom_qty
						elif qty > move.product_uom_qty:
							_logger.warning(f"[DO Update] Capping qty {move.product_id.name} ke product_uom_qty: {move.product_uom_qty}")
							qty = move.product_uom_qty

						_logger.info(f"[DO Update] {delivery_pick.name} - {move.product_id.name} → prepared_qty = {qty}, quantity = {qty}")

						# Skip self collect rules
						if delivery_pick.has_self_collect and not move.is_self_collect:
							continue

						# if delivery_pick.has_self_collect and move.is_self_collect:
						# 	continue

						move.write({
							'prepared_qty': qty,
							'quantity': qty,
						})
						for line in move.move_line_ids:
							line.write({'quantity': qty})
			# if pick.commission_plan_id:
			# 	self.generate_commission_amount()

			if pick.state == 'done':
				pick.xf_delivery_status = 'done'

			#Commission
			# if pick.picking_type_code == 'outgoing' and pick.state == 'done' and pick.commission_plan_id and pick.referrer_id and pick.commission > 0:
			# 	self._make_commission()
		return res

	def _get_commission_rule(self):
		self.ensure_one()
		template = self.env['sale.order.template']
		sale_order = self.subscription_id or self.sale_line_ids.order_id
		if len(sale_order) == 1:
			template = sale_order.sale_order_template_id
		# check whether the product is part of the subscription template
		template_products = template.sale_order_template_line_ids.product_id.mapped('product_tmpl_id')
		template_id = template.id if template and self.product_id.product_tmpl_id.id in template_products.ids else None
		sub_pricelist = self.subscription_id.pricelist_id
		pricelist_id = sub_pricelist and sub_pricelist.id or self.sale_line_ids.mapped('order_id.pricelist_id')[:1].id

		# In order of precedence, the commission plan can be one of:
		# 1. the commission plan set on the subscription
		# 2. the commission plan set on the sale order
		# 3. the referrer's commission plan
		plan = self.sale_line_ids.order_id.commission_plan_id or self.move_id.referrer_id.commission_plan_id
		if self.subscription_id:
			plan = self.subscription_id.commission_plan_id

		if not plan:
			return self.env['commission.rule']

		return plan._match_rules(self.product_id, template_id, pricelist_id)


	def _make_commission(self):
		# This code is taken from the default and adjusted based on the conditions for the driver’s commission.
		for pick in self:
			sign = 1
			total = pick.commission

			# build description lines
			desc = _(
				'Commission on %(invoice)s, %(partner)s, %(amount)s',
				invoice=pick.name,
				partner=pick.driver_id.name,
				amount=formatLang(self.env, total, currency_obj=pick.sale_id.currency_id),
			)
			product = None
			order = None
			desc_lines = ""
			category_list = pick.commission_plan_id
			for line in pick.move_ids_without_package:
				rule = line._get_commission_rule()
				if not product:
					product = pick.commission_plan_id.product_id

				if not order and pick.sale_line_id.subscription_id:
					order = pick.sale_line_id.subscription_id
					desc_lines += _("\n%s: from %s to %s", line.product_id.name, format_date(self.env, line.deferred_start_date),
						 format_date(self.env, line.deferred_end_date))

			desc += f"\n{pick.name}, {desc_lines}"
			# extend the description to show the number of months to defer the expense over
			end_date_list = move.invoice_line_ids.mapped('deferred_end_date')
			start_date_list = move.invoice_line_ids.mapped('deferred_start_date')
			date_to = max([ed for ed in end_date_list if ed])
			date_from = min([sd for sd in start_date_list if sd])
			# we calculate the delta according to the whole range to avoid 11 month and 29 days= 11 months
			delta = relativedelta(date_to + relativedelta(days=1), date_from)
			n_months = delta.years * 12 + delta.months + delta.days // 30
			if n_months:
				desc += _(' (%d month(s))', n_months)

			purchase = move._get_commission_purchase_order()

			line = self.env['purchase.order.line'].sudo().create({
				'name': desc,
				'product_id': product.id,
				'product_qty': 1,
				'price_unit': total * sign,
				'product_uom': product.uom_id.id,
				'date_planned': fields.Datetime.now(),
				'order_id': purchase.id,
				'qty_received': 1,
			})

			if move.move_type in ['out_invoice', 'in_invoice']:
				# link the purchase order line to the invoice
				move.commission_po_line_id = line
				msg_body = _('New commission. Invoice: %s. Amount: %s.',
					move._get_html_link(),
					formatLang(self.env, total, currency_obj=move.currency_id))
			else:
				msg_body = _('Commission refunded. Invoice: %s. Amount: %s.',
					move._get_html_link(),
					formatLang(self.env, total, currency_obj=move.currency_id))
			purchase.message_post(body=msg_body)


	def _get_commission_purchase_order(self):
		self.ensure_one()
		purchase = self.env['purchase.order'].sudo().search(self._get_commission_purchase_order_domain(), limit=1)

		if not purchase:
			sales_rep = self._get_sales_representative()
			purchase = self.env['purchase.order'].with_context(mail_create_nosubscribe=True).sudo().create({
				'partner_id': self.referrer_id.id,
				'currency_id': self.currency_id.id,
				'company_id': self.company_id.id,
				'fiscal_position_id': self.env['account.fiscal.position'].with_company(self.company_id)._get_fiscal_position(self.referrer_id).id,
				'payment_term_id': self.referrer_id.with_company(self.company_id).property_supplier_payment_term_id.id,
				'user_id': sales_rep and sales_rep.id or False,
				'dest_address_id': self.referrer_id.id,
				'origin': self.name,
				'purchase_type': 'commission',
			})

		return purchase

	def _get_sales_representative(self):
		self.ensure_one()

		# The subscription's Salesperson should be the Purchase Representative.
		sub = self.invoice_line_ids.mapped('subscription_id')[:1]
		sales_rep = sub and sub.user_id or False

		# No subscription: check the sale order's Salesperson.
		if not sales_rep:
			so = self.invoice_line_ids.mapped('sale_line_ids.order_id')[:1]
			sales_rep = so and so.user_id or False

		return sales_rep

	def _get_commission_purchase_order_domain(self):
		self.ensure_one()

		domain = [
			('partner_id', '=', self.referrer_id.id),
			('company_id', '=', self.company_id.id),
			('state', '=', 'draft'),
			('currency_id', '=', self.currency_id.id),
			('purchase_type', '=', 'commission'),
		]

		sales_rep = self._get_sales_representative()
		if sales_rep:
			domain += [('user_id', '=', sales_rep.id)]

		return domain
	
	def action_prepare(self):
		for pick in self:
			user_type = self.env.user.xf_user_type_ids.mapped('type')
			if pick.picking_type_code == 'internal' and user_type and ('preparer' not in user_type and 'admin' not in user_type):
				raise ValidationError("Sorry, you are not allowed to change this prepare transfer")
			elif pick.picking_type_code == 'internal':
				# moves = pick.move_ids.filtered(lambda x: x.prepared_qty <= 0 or x.prepared_qty > x.product_uom_qty)
				# if moves:
				# 	raise ValidationError(_("Prepared Quantity cant be 0"))		
				pick.is_prepared = True
				for move in pick.move_ids:
					if move.quantity > 0:
						self.env.cr.execute("""
							UPDATE stock_move
							SET prepared_qty = %s
							WHERE id = %s
						""", (move.quantity, move.id))


					if move.picking_id.state == 'done' and move.move_dest_ids:
						dest_open = move.move_dest_ids.filtered(lambda x: x.picking_id.state != 'done')
						for dest in dest_open:
							if move.quantity > 0:
								self.env.cr.execute("""
									UPDATE stock_move
									SET prepared_qty = %s
									WHERE id = %s
								""", (move.quantity, dest.id))

								self.env.cr.execute("""
									UPDATE stock_move
									SET quantity = %s
									WHERE id = %s
								""", (move.quantity, dest.id))
							dest._action_assign()
	  
				if pick.has_self_collect:
					delivery = pick.sale_id.picking_ids.filtered(lambda x: x.picking_type_code == 'outgoing' and x.state not in ['cancel','done'])[:1]
					delivery.is_prepared = True


			if pick.picking_type_code =='outgoing' and user_type and ('driver' not in user_type and 'admin' not in user_type and 'preparer' not in user_type):
				raise ValidationError("Sorry, you are not allowed to change this delivery transfer")
			elif pick.picking_type_code == 'outgoing':
				print('BBBBBBBBBB')
				# moves = pick.move_ids.filtered(lambda x: (x.prepared_qty > 0 and x.quantity <= 0))
				# if moves:
				# 	raise ValidationError(_("Delivery Quantity cant be 0"))	
				pick.is_prepared = True
				has_internal = any(p.picking_type_code == 'internal' for p in pick.sale_id.picking_ids) if pick.sale_id else False
				if not has_internal:
					for move in pick.move_ids:
						if move.quantity > 0:
							self.env.cr.execute("""
								UPDATE stock_move
								SET prepared_qty = %s
								WHERE id = %s
							""", (move.quantity, move.id))

		return True

	def action_unprepare(self):
		for pick in self:
			if pick.state == 'done':
				for move in pick.move_ids_without_package:
					dest_open = False
					dest_done = False
					if move.move_dest_ids:
						dest_open = move.move_dest_ids.filtered(lambda x: x.picking_id.state != 'done')
						dest_done = move.move_dest_ids.filtered(lambda x: x.picking_id.state == 'done')
					if dest_open:
						for dest in dest_open:
							dest.with_context(unprepared=True).write({'prepared_qty': 0, 'quantity': 0})
						move.with_context(unprepared=True).write({'prepared_qty': 0})
						
						if pick.is_prepared:
							pick.is_prepared = False
					else:
						if dest_done:
							raise ValidationError("Sorry, this preparation has a completed delivery.")
			else:
				user_type = self.env.user.xf_user_type_ids.mapped('type')
				if pick.picking_type_code == 'internal' and user_type and ('preparer' not in user_type and 'admin' not in user_type):
					raise ValidationError("Sorry, you are not allowed to change this prepare transfer")
				else:
					pick.is_prepared = False
					has_internal = any(p.picking_type_code == 'internal' for p in pick.sale_id.picking_ids) if pick.sale_id else False
					if not has_internal and pick.picking_type_code == 'outgoing':
						for move in pick.move_ids_without_package:
							move.with_context(unprepared=True).write({'prepared_qty': 0})
		return True
	
	def action_cancel(self):
		for pick in self:
			if pick.picking_type_code in ['outgoing', 'internal']:
				products_to_reallocate = self.env['product.product']
				for move in pick.move_ids_without_package:
					move.prepared_qty = 0
					
					sale_line = move.sale_line_id
					if not sale_line and move.move_dest_ids:
						sale_line = move.move_dest_ids.mapped('sale_line_id')[:1]
						
					if pick.picking_type_code in ['internal', 'outgoing'] and sale_line and move.product_uom_qty > 0:
						reservation = self.env['xf.soft.reservation'].sudo().search([
							('sale_line_id', '=', sale_line.id),
							('product_id', '=', move.product_id.id)
						], limit=1)
						if reservation:
							deduct_qty = move.product_uom_qty
							if reservation.reserve_qty >= deduct_qty:
								reservation.reserve_qty -= deduct_qty
							else:
								rem = deduct_qty - reservation.reserve_qty
								reservation.reserve_qty = 0
								reservation.queue_qty = max(0, reservation.queue_qty - rem)
							
							if reservation.reserve_qty <= 0 and reservation.queue_qty <= 0:
								reservation.sudo().unlink()
								
							products_to_reallocate |= move.product_id
							
				if pick.sale_id and products_to_reallocate:
					pick.sale_id._reallocate_soft_reservations(products_to_reallocate)
			else:
				pass

			mail_activities = self.env['mail.activity'].sudo().search([('res_id', '=', pick.id), ('res_model', '=', 'stock.picking')])
			mail_activities.with_context(force_unlink=True).unlink()
			pick.xf_delivery_status = 'no_action'

			if pick.planning_id and pick.picking_type_code == 'outgoing':
				pick.planning_id.with_context(cancel_delivery=True).unlink()
		return super(StockPicking, self).action_cancel()
	
	def action_create_so(self):
		reserve = self.env['stock.picking'].browse(self.id)
		if not reserve.move_ids_without_package:
			raise ValidationError(_('Please insert atleast 1 product before creating sale order.'))
		
		wizard = self.env['xf.create.sale.wizard'].create({
			'reserve_id': self.id,
			'partner_id': reserve.partner_id.id,
			'driver_id': reserve.driver_id.id,
			'delivery_date': reserve.scheduled_date,
		})
		return {
			'type': 'ir.actions.act_window',
			'name': 'Create Sale Order',
			'res_model': 'xf.create.sale.wizard',
			'view_mode': 'form',
			'target': 'new',
			'res_id': wizard.id,
		}
	
	@api.depends('state', 'is_prepared', 'picking_type_id.code', 'sale_id.picking_ids', 'sale_id.picking_ids.picking_type_id.code')
	def _compute_preparation_state(self):
		for record in self:
			if record.state == 'done':
				if record.picking_type_code == 'outgoing':
					record.preparation_state = 'done'
				elif record.picking_type_code == 'internal':
					have_unprepare_qty = record.move_ids_without_package.filtered(lambda x: x.prepared_qty == 0)
					if have_unprepare_qty:
						record.is_prepared = False
						record.preparation_state = 'unprepared'
					else:
						record.is_prepared = True
						record.preparation_state = 'prepared'
				else:
					record.preparation_state = ''
			else:
				if record.picking_type_code == 'outgoing':
					has_internal = any(p.picking_type_code == 'internal' for p in record.sale_id.picking_ids) if record.sale_id else False
					if has_internal:
						record.preparation_state = 'prepared'
					else:
						record.preparation_state = 'prepared' if record.is_prepared else 'unprepared'
				elif record.picking_type_code == 'internal':
					record.preparation_state = 'prepared' if record.is_prepared else 'unprepared'
				else:
					record.preparation_state = ''
	
	def action_request_postpone(self):
		return {
			"type": "ir.actions.act_window",
			"name": "Request Postpone",
			"res_model": "xf.request.postpone.wizard",
			"view_mode": "form",
			"target": "new",
			"context": {
				"default_picking_id": self.id,
			}
		}

	def action_approve_postpone(self):
		if self.is_postpone_date_red:
			raise ValidationError("The submitted postpone date exceeds the maximum daily deliveries. Please overwrite maximum daily deliveries before approve.")
		self.write({'state': 'postponed',})
		postpone_request_date = self.postpone_request_date
		if postpone_request_date:
			self.write({'scheduled_date': postpone_request_date,})


		requestor = self.postpone_requestor
		summary = "Postpone Request Accepted"
		note = f"Your postpone request has been accepted. Reason : {self.postpone_reason}"
		self.send_notification(requestor, summary, note)

		users = self.driver_id + self.sale_user_id - self.postpone_requestor
		summary = "Delivery Order Postponed"
		note = f"Delivery Order is postponed by {self.postpone_requestor.name}. Reason: {self.postpone_reason}"
		self.send_notification(users, summary, note)

		self.write({
			'installer_data': '',
			'wo_details': ''
			})
		
		return {
			'type': 'ir.actions.act_window',
			'name': 'Xingfloor DO Postpone Approval Overview',
			'res_model': 'stock.picking',
			'view_mode': 'kanban',
			'view_id': self.env.ref('xingfloor_custom.xf_stock_picking_kanban').id,
			'target': 'main',
			'context': {'group_by': ['scheduled_date']},
			'domain': [('state', '=', 'postpone_requested')]
		}
			
	def action_reject_postpone(self):
		self.write({
			'state': self.previous_state,
			'postpone_request_date': '',
			'postpone_reason': '',
			})
		salesperson = self.sale_user_id
		summary = "Postpone Request Rejected"
		note = f"Your request to postpone, or that of your installer/driver, has not been approved. You may request a new one - {self.name}"
		self.send_notification(salesperson, summary, note)
		
		return {
			'type': 'ir.actions.act_window',
			'name': 'Xingfloor DO Postpone Approval Overview',
			'res_model': 'stock.picking',
			'view_mode': 'kanban',
			'view_id': self.env.ref('xingfloor_custom.xf_stock_picking_kanban').id,
			'target': 'main',
			'context': {'group_by': ['scheduled_date']},
			'domain': [('state', '=', 'postpone_requested')]
		}
  
	def action_send_instruction(self, instruction):
		for pick in self:
			summary = ""
			users = False
			if pick.picking_type_code == 'internal':
				summary = "Instruction for Preparer"
				users = self.env['res.users'].sudo().search([('xf_user_type_ids.type', '=', 'preparer')])
			elif pick.picking_type_code == 'outgoing':
				summary = "Instruction for Driver"
				users = pick.driver_id
				
			pick.send_notification(users, summary, "New Instruction Received! Please review and take action.")
			pick.with_context(instruction=True).write({'note' : instruction, 'is_remarked': True})
			
	@api.depends('state')
	def _compute_prepared_date(self):
		for record in self:
			if record.state == 'done':
				if record.picking_type_code == 'outgoing':
					record.prepared_date = record.prepared_date or datetime.now()
				elif record.picking_type_code == 'internal':
					have_unprepare_qty = record.move_ids_without_package.filtered(lambda x: x.prepared_qty == 0)
					if have_unprepare_qty:
						record.is_prepared = False
						record.preparation_state = 'unprepared'
						record.prepared_date = False
					else:
						record.is_prepared = True
						record.preparation_state = 'prepared'
						record.prepared_date = datetime.now()
				else:
					record.preparation_state = ''
					record.prepared_date = False
			elif record.state == 'assigned':
				if record.picking_type_code == 'outgoing':
					has_internal = any(p.picking_type_code == 'internal' for p in record.sale_id.picking_ids) if record.sale_id else False
					if has_internal:
						record.preparation_state = 'prepared'
						record.prepared_date = record.prepared_date or datetime.now()
					else:
						record.preparation_state = 'prepared' if record.is_prepared else 'unprepared'
						record.prepared_date = record.prepared_date or datetime.now() if record.is_prepared else False
				elif record.picking_type_code == 'internal':
					record.preparation_state = 'prepared' if record.is_prepared else 'unprepared'
				else:
					record.preparation_state = ''
			else:
				record.preparation_state = ''
				record.prepared_date = False
	
	@api.depends('move_type', 'move_ids.state', 'move_ids.picking_id')
	def _compute_state(self):
		picking_moves_state_map = defaultdict(dict)
		picking_move_lines = defaultdict(set)
		for move in self.env['stock.move'].search([('picking_id', 'in', self.ids)]):
			picking_id = move.picking_id
			move_state = move.state
			picking_moves_state_map[picking_id.id].update({
				'any_draft': picking_moves_state_map[picking_id.id].get('any_draft', False) or move_state == 'draft',
				'all_cancel': picking_moves_state_map[picking_id.id].get('all_cancel', True) and move_state == 'cancel',
				'all_cancel_done': picking_moves_state_map[picking_id.id].get('all_cancel_done', True) and move_state in ('cancel', 'done'),
				'all_done_are_scrapped': picking_moves_state_map[picking_id.id].get('all_done_are_scrapped', True) and (move.scrapped if move_state == 'done' else True),
				'any_cancel_and_not_scrapped': picking_moves_state_map[picking_id.id].get('any_cancel_and_not_scrapped', False) or (move_state == 'cancel' and not move.scrapped),
			})
			picking_move_lines[picking_id.id].add(move.id)
		for picking in self:
			picking_id = (picking.ids and picking.ids[0]) or picking.id
			if not picking_moves_state_map[picking_id] or picking_moves_state_map[picking_id]['any_draft']:
				picking.state = 'draft'
			elif picking_moves_state_map[picking_id]['all_cancel']:
				picking.state = 'cancel'
			elif picking_moves_state_map[picking_id]['all_cancel_done']:
				if picking_moves_state_map[picking_id]['all_done_are_scrapped'] and picking_moves_state_map[picking_id]['any_cancel_and_not_scrapped']:
					picking.state = 'cancel'
				else:
					picking.state = 'done'
			else:
				if picking.location_id.should_bypass_reservation() and all(m.procure_method == 'make_to_stock' for m in picking.move_ids):
					picking.state = 'assigned'
				else:
					relevant_move_state = self.env['stock.move'].browse(picking_move_lines[picking_id])._get_relevant_state_among_moves()
					if relevant_move_state == 'partially_available':
						picking.state = 'assigned'
					else:
						picking.state = relevant_move_state
	
	@api.depends('note')
	def _compute_note_text(self):
		for record in self:
			if record.note:
				soup = BeautifulSoup(record.note, "html.parser")
				record.note_text = soup.get_text(separator=" ", strip=True)
			else:
				record.note_text = ""
				
	def send_notification(self, recipients, summary, message):
		if recipients:
			for recipient in recipients:
				self.sudo().activity_schedule(
					"mail.mail_activity_data_todo",
					summary=summary,
					note=f"{self.name}. {message}",
					user_id=recipient.id,
				)
			recipient.firebase_fcm_send(title=summary, body=message)
		else:
			pass
		
	def action_assign_installer(self):
		scheduled_date = self.scheduled_date
		return {
			'name': 'Assign Installer',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.assign.installer.wizard',
			'view_mode': 'form',
			'target': 'new',
			'context': {
				'default_picking_id': self.id,
				'default_scheduled_date': scheduled_date,
			}
		}
	
	def action_reassign_installer(self):
		picking = self.env['stock.picking'].browse(self.id)
		installer_data =json.loads(picking.installer_data) if picking.installer_data else {"lines": []}

		lines = []

		for line_data in installer_data.get('lines', []):
			lines.append((0,0, {
				'task_id': line_data.get('task_id'),
				'installer_ids': [(6, 0, line_data.get('installers', []))],
				'sqft': line_data.get('sqft', 0.0),
				'area': line_data.get('area', 'No Areas'),
				'installation_type_id': line_data.get('installation_type_id'),
				'is_touchup_topup_order': line_data.get('is_touchup_topup_order'),
				'last_comment': line_data.get('last_comment')
			}))
		
		wizard = self.env['xf.reassign.installer.wizard'].create({
			'picking_id': self.id,
			'xf_reassign_installer_ids': lines,
		})

		return {
			'name': 'Reassign Installer',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.reassign.installer.wizard',
			'view_mode': 'form',
			'target': 'new',
			'res_id': wizard.id,
		}
	
	def action_view_form(self):
		picking_id = self.env['stock.picking'].browse(self.id)
		if picking_id.exists():
			return {
				'type': 'ir.actions.act_window',
				'name': 'Stock Picking Form', 
				'res_model': 'stock.picking', 
				'view_mode': 'form',
				'view_id': False, 
				'res_id': picking_id.id, 
				'target': 'current',  
			}
	
	def action_reschedule_wo(self):
		return {
			"type": "ir.actions.act_window",
			'name': 'Reschedule WO',
			"res_model": "xf.reschedule.wo.from.picking.wizard",
			"view_mode": "form",
			"target": "new",
		}
		
	def linked_sale_order_id(self):
		return {
			"type": "ir.actions.act_window",
			"name": "Sale Order",
			"res_model": "sale.order",
			"view_mode": "form",
			"res_id": self.sale_id.id,
			"target": "current",
		}
	@api.model
	def search_pickings_for_today_and_tomorrow(self):
		today = fields.Date.today()
		tomorrow = today + timedelta(days=1)
		
		domain = [
			('scheduled_date', '>=', today),
			('scheduled_date', '<', tomorrow + timedelta(days=1))
		]
		
		return self.search(domain)
	
	def _action_update_delivery_status(self):
		"""
		- This method is used to update the delivery status of stock pickings.
		- It checks the scheduled date of each stock picking and updates the status based on the current date.
		- If the scheduled date is today and the status is 'no_action', it sets the status to 'ongoing'.
		- If the scheduled date is in the past and the status is 'ongoing', it sets the status to 'delayed'.
		"""

		for rec in self:
			if rec.xf_delivery_status == 'done':
				continue
			if not rec.scheduled_date:
				continue

			tz_name = (
				rec.driver_id.tz
				or rec.sale_user_id.tz
				or rec.env.company.partner_id.tz
				or 'Asia/Singapore'
			)
			tz = pytz.timezone(tz_name)
			today_date = datetime.now(timezone.utc).astimezone(tz).date()
			scheduled_local_date = (
				pytz.utc.localize(fields.Datetime.to_datetime(rec.scheduled_date))
				.astimezone(tz)
				.date()
			)

			if scheduled_local_date == today_date and rec.xf_delivery_status != 'ongoing':
				rec.sudo().with_user(rec.driver_id.id).xf_delivery_status = 'ongoing'
			elif scheduled_local_date < today_date and rec.xf_delivery_status != 'delayed':
				rec.sudo().with_user(rec.driver_id.id).xf_delivery_status = 'delayed'
			elif scheduled_local_date > today_date and rec.xf_delivery_status != 'no_action':
				rec.sudo().with_user(rec.driver_id.id).xf_delivery_status = 'no_action'

	def cron_update_delivery_status(self):
		self.search([
			('picking_type_id.code', 'in', ['outgoing', 'internal', 'mrp_operation']),
			('state', 'not in', ['done', 'cancel']),
			('scheduled_date', '!=', False),
		])._action_update_delivery_status()

	def _prepare_xf_prepare_state(self):
		if self.has_self_collect and self.picking_type_code in ['internal', 'outgoing'] and self.state != 'done':
			state = 'self_collect'
		elif self.has_self_collect and self.picking_type_code in ['internal', 'outgoing'] and self.state == 'done':
			state = 'collected'
		elif self.is_prepared:
			state = 'prepared'
		else:
			state = 'unprepared'

		if self.origin and 'Return Balance' in self.origin and state == 'unprepared':
			state = 'prepared'

		return state
	
	@api.depends('is_prepared', 'has_self_collect', 'picking_type_id', 'state')
	def _compute_xf_prepare_state(self):
		for record in self:
			record.xf_prepare_state = record._prepare_xf_prepare_state()

	def _prepare_delivery_state(self):
		if self.state == 'done':
			state = "complete"
		elif self.state == 'assigned':
			state = "prepared"
		elif self.state == 'postpone_requested':
			state = "postpone_requested"
		else:
			state = "unprepared"
			
		return state
	
	@api.depends('state')
	def _compute_xf_delivery_state(self):
		for record in self:
			record.xf_delivery_state = record._prepare_delivery_state()

	@api.depends('date_deadline', 'scheduled_date')
	def _compute_has_deadline_issue(self):
		for picking in self:
			picking.has_deadline_issue = picking.date_deadline and (picking.date_deadline < picking.scheduled_date) if picking.scheduled_date and picking.date_deadline else False or False
	
	@api.depends('move_ids.state', 'move_ids.date', 'move_type')
	def _compute_scheduled_date(self):
		for picking in self:
			moves_dates = picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel') and move.date).mapped('date')

			if picking.move_type == 'direct':
				if picking.state != 'done':
					picking.scheduled_date = min(moves_dates, default=picking.scheduled_date)
				else:
					picking.scheduled_date = min(moves_dates, default=picking.scheduled_date or fields.Datetime.now())
			else:
				if picking.state != 'done':
					picking.scheduled_date = max(moves_dates, default=picking.scheduled_date)
				else:
					picking.scheduled_date = max(moves_dates, default=picking.scheduled_date or fields.Datetime.now())


# class PickingType(models.Model):
# 	_inherit = "stock.picking.type"


# 	def get_action_picking_tree_ready(self):
# 		if self.sequence_code == 'RSV':
# 			return self._get_action('xingfloor_custom.xf_reserve_view_picking_action')
# 		return self._get_action('stock.action_picking_tree_ready')
	
# 	def get_stock_picking_action_picking_type(self):
# 		if self.sequence_code == 'RSV':
# 			# return self.env.ref('xingfloor_custom.xf_reserve_view_picking_action')
# 			return self._get_action('xingfloor_custom.xf_reserve_view_picking_action')
		
# 		return self._get_action('stock.stock_picking_action_picking_type')