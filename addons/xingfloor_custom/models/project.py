import ast
import logging
import uuid
import urllib.request
import os
import re
from math import floor
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from markupsafe import Markup
from datetime import datetime, timedelta, date
from collections import Counter
from bs4 import BeautifulSoup

import base64
from odoo import api, fields, models, tools, _
from odoo.addons.http_routing.models.ir_http import slug, unslug
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.osv import expression
from odoo.tools import is_html_empty
from bs4 import BeautifulSoup

CLOSED_STATES = {
	'1_done': 'Done',
	'1_canceled': 'Canceled',
}

class ProjectTask(models.Model):
	_inherit = 'project.task'

	xingfloor_project_task_materials_ids = fields.One2many('xingfloor.project.task.material','project_task_id',string="Xingfloor Project Task Materials Ids")
	user_ids_domain = fields.Many2many('res.users',string="User IDS Domain", compute="add_domain_user_ids")
	jobsite_address = fields.Text('Jobsite Address', tracking=True)
	delivery_address = fields.Text('Delivery Address', tracking=True)
	comment = fields.Text('Comment')
	
	def _get_default_company(self):
		company = self.env['res.company'].sudo().search([('is_contractor','=',True)], limit=1)
		return company
	
	def _get_default_contractor(self):
		contractor = self.env['xf.contractor'].sudo().search([('is_default','=', True)], limit=1)
		return contractor
	
	xf_contractor_id = fields.Many2one('xf.contractor', string="Contractor", default=_get_default_contractor, tracking=True, domain=[('name', '!=', 'All')], compute="_compute_installer_ids", store=True)
	contractor_id = fields.Many2one('res.company', string="Contractor (Company)", default=_get_default_company, tracking=True)
	salesperson_id = fields.Many2one('res.users', string="Salesperson", tracking=True)
	task_type = fields.Char("Task Type", default=False, tracking=True)
	driver_id = fields.Many2one('res.users', "Driver", tracking=True)
	driver_ids = fields.Many2many(
		'res.users',
		'driver_user_rel',
		'task_id',
		'user_id',
		string='Drivers'
	)
	installer_ids = fields.Many2many(
		'res.users',
		'installer_task_user_rel',
		'task_id',
		'user_id',
		string='Installer',
		tracking=True,
		compute="_compute_installer_ids",
		store=True
	)
	delivery_date = fields.Datetime('Delivery Date', tracking=True)
	installation_date = fields.Datetime('Installation Date', tracking=True)
	installation_day = fields.Char('Installation Day', compute="_compute_installation_day", store=True, tracking=True)
	driver_domain = fields.Many2many('res.users', compute="_compute_driver_domain", string="Available Driver")
	installer_domain = fields.Many2many('res.users', compute="_compute_installer_domain", string="Available Installer")
	do_installation = fields.Selection([
		('yes', 'Yes'),
		('no', 'No'),
		], string="Installation", tracking=True
	)
	is_approved = fields.Selection([
		('draft', 'No Need To Approve'),
		('to_approve', 'To Approve'),
		('approved', 'Approved'),
	], string="Is Approved", default='draft')

	project_task_type = fields.Selection([
		('delivery', 'Delivery'),
		('installation', 'Installation'),
		('other', 'Other'),
	], string="Type", tracking=True, compute="_compute_project_task_type", store=True)
	is_remarked = fields.Boolean('Remark', tracking=True) 
	state = fields.Selection([
		('00_posted', 'Posted'),
		('01_in_progress', 'In Progress'),
		('02_changes_requested', 'Changes Requested'),
		('03_approved', 'Approved'),
		*CLOSED_STATES.items(),
		('04_waiting_normal', 'Waiting'),
		('05_postpone', 'Postponed'),
		('06_postpone_requested', 'Postpone Requested'),
		('07_continue_next_time', 'Continue Next Time'),
		('08_continue_next_time_requested', "Continue Next Time Requested"),
	], string='State', copy=True, default='00_posted', required=True, compute='_compute_state', inverse='_inverse_state', readonly=False, store=True, index=True, recursive=True, tracking=True)
	show_reschedule_button = fields.Boolean('Show Reschedule Button', compute="_compute_show_reschedule_button")
	is_split_installation = fields.Boolean('Is Split Installation')
	parent_project_task_id = fields.Many2one('project.task', 'Project Task')
	is_touchup_order = fields.Boolean(related='sale_order_id.is_touch_up_order')
	touch_up_reason = fields.Text('Touch Up Reason', related='sale_order_id.touch_up_reason')
	is_repair_order = fields.Boolean(related='sale_order_id.is_repair_order')
	is_topup_order = fields.Boolean(related='sale_order_id.is_topup_order')
	padlock_no = fields.Char('Lock Number', related='sale_order_id.padlock_no')
	unique_categ_ids = fields.Many2many('product.category', string="Unique Categories", compute="_compute_categ_id", store=True)
	last_comment = fields.Text('Last Comment', compute="_compute_last_comment", store=True)
	is_salesperson = fields.Boolean('Is Salesperson', compute="_compute_is_salesperson")
	is_installer = fields.Boolean("Is Installer", compute="_compute_is_installer")
	postpone_reason = fields.Text(string="Postpone Reason", tracking=True)
	continue_next_time_reason = fields.Text(string="Continue Next Time Reason")
	postpone_request_date = fields.Datetime(string="Postponed Requested Date")
	continue_next_time_request_date = fields.Datetime(string="Requested Installation Date")
	postpone_requestor = fields.Many2one('res.users', string="Requestor")
	continue_next_time_requestor = fields.Many2one('res.users', string="Requestor")
	is_rejected_work_permit = fields.Boolean('Is Rejected Work Permit')
	is_postpone_date_red = fields.Boolean(string="Is Postpone Date Red", compute="_compute_is_postpone_date_red", store=False)
	previous_state = fields.Selection([
		('00_posted', 'Posted'),
		('01_in_progress', 'In Progress'),
		('02_changes_requested', 'Changes Requested'),
		('03_approved', 'Approved'),
		*CLOSED_STATES.items(),
		('04_waiting_normal', 'Waiting'),
		('05_postpone', 'Postponed'),
		('06_postpone_requested', 'Postpone Requested'),
		('07_continue_next_time', 'Continue Next Time'),
		('08_continue_next_time_requested', "Continue Next Time Requested"),
	], string='Previous State Before Request Postpone')
	hide_sensitive_info = fields.Boolean(compute="_compute_hide_sensitive_info")
	padlock_no = fields.Char('Lock Number', related="sale_line_id.order_id.padlock_no", tracking=True, store=True)
	is_immediate_payment = fields.Boolean('Is Payment Term Immediate', compute="_compute_is_immediate_payment")
	floor_plan_image_ids = fields.Many2many('xf.image.gallery', string="Floor Plan Images", compute="_compute_floor_plan_image_ids")
	description_text = fields.Text(compute="_compute_description_text", store=True, tracking=True)
	attention = fields.Char('Attention', related='sale_order_id.attention', tracking=True)
	partners = fields.Many2many('res.partner', compute="_compute_partners", store=True)
	labour_move_id = fields.Many2one('account.move', 'Labour Journal Entries')
	installation_date_to = fields.Datetime('Installation Date To', tracking=True)
	cement_date = fields.Datetime('Cement Date', tracking=True)
	leveling_date = fields.Datetime('Leveling Date', tracking=True)
	clear_rubbish_date = fields.Datetime('Clear Rubbish Date', tracking=True)
	screeding_date = fields.Datetime('Screeding Date', tracking=True)
	xf_project_subtask_ids = fields.One2many('xf.project.subtask', 'project_task_id', string="Sub-tasks")
	have_installation_date = fields.Boolean('Have Installation Date', compute="_compute_have_installation_date", store=True)
	dismantle_date = fields.Datetime('Dismantle Date')
	xf_project_task_remarks_ids = fields.One2many('xf.project.task.remarks', 'task_id', string="Remarks")
	is_floor_uneven = fields.Boolean('Floor Uneven', tracking=True, related="sale_order_id.is_floor_uneven", store=True, readonly=False)
	laying_direction = fields.Char(string='Laying Direction', tracking=True, related='sale_order_id.laying_direction')
	origin_sale_order_id = fields.Many2one(
		"sale.order",
		string="Origin Sale Order",
		help="Original SO that generated this task",
		index=True,
	)
	return_balance_ids = fields.One2many('stock.picking', 'task_id')
	return_balance_count = fields.Integer('Return Count', compute="_compute_return_balance_count", store=True)
	is_reserve_order = fields.Boolean('Is Reserve Order', related="sale_order_id.is_reserve_order", store=True)
	is_postpone = fields.Boolean(string="Is Postpone", tracking=True)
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
	commission_plan_frozen = fields.Boolean(
		'Freeze Plan', tracking=True,
		help="Whether the commission plan is frozen. When checked, the commission plan won't automatically be updated according to the partner level.")
	is_continue_next_time = fields.Boolean('Continue Next Time?', compute="_compute_project_is_continue_next_time", store=True)
	is_bring_together = fields.Boolean('Bring Together', tracking=True)
	bring_together_reason = fields.Text('Bring Together Reason', tracking=True)
	is_done_self_leveling_or_cement_screed = fields.Boolean('Done Self Leveling / Cement Screed', tracking=True)

	def unlink(self):
		for rec in self:
			have_schedules = self.env['planning.slot'].sudo().search([('task_id','=',rec.id)])
			if have_schedules and not self.env.context.get('special_unlink'):
				for schedule in have_schedules:
					schedule.sudo().with_context(delete_from_task=True).unlink()

		return super().unlink()


	@api.depends('xf_project_subtask_ids','xf_project_subtask_ids.is_continue_next_time')
	def _compute_project_is_continue_next_time(self):
		for task in self:
			continue_tasks = task.xf_project_subtask_ids.filtered(lambda x: x.is_continue_next_time)
			if continue_tasks:
				task.is_continue_next_time = True
			else:
				task.is_continue_next_time = False


	
	@api.depends('referrer_id', 'referrer_id.commission_plan_id')
	def _compute_commission_plan(self):
		for task in self:
			if task.referrer_id and task.referrer_id.commission_plan_id:
				task.commission_plan_id = task.referrer_id.commission_plan_id
			else:
				task.commission_plan_id = False

	def _set_commission_plan(self):
		updated_plan_sale_order = self.filtered(lambda order: not order.commission_plan_frozen and order.referrer_id and order.referrer_id.commission_plan_id != order.commission_plan_id)
		updated_plan_sale_order.commission_plan_frozen = True

	@api.depends('xingfloor_project_task_materials_ids.product_id', 'xingfloor_project_task_materials_ids.quantity', 'commission_plan_id', 'state')
	def _compute_commission_amount(self):
		for task in self:
			total = 0.0
			plan = task.commission_plan_id

			if not plan or task.state != '1_done':
				task.commission = 0.0
				continue

			if plan.commission_type != 'installer':
				task.commission = 0.0
				continue

			materials = task.xingfloor_project_task_materials_ids

			for rule in plan.commission_rule_ids:
				if rule.commission_type and rule.commission_type != 'installer':
					continue

				matched_qty = 0.0

				for line in materials:
					prod = line.product_id

					if rule.supply_install_id and line.supply_install_id and rule.supply_install_id.id == line.supply_install_id.id:
						matched_qty += line.quantity
					elif rule.product_id and rule.product_id.id == prod.id:
						matched_qty += line.quantity
					elif rule.category_id and prod.categ_id and rule.category_id.id == prod.categ_id.id:
						matched_qty += line.quantity

				if rule.min_qty and matched_qty >= rule.min_qty:
					multiples = int(floor(matched_qty / rule.min_qty))
					total += rule.amount * multiples

			task.commission = total

	def _get_domain_referral(self):
		domain = [('grade_id', '!=', False)]
		users = self.env['res.users'].search([])
		partners = []

		for user in users:
			user_type = user.xf_user_type_ids.mapped('type')
			if user_type and 'installer' in user_type:
				partners.append(user.partner_id.id)

		if partners:
			domain = [('grade_id', '!=', False), ('id', 'in', partners)]

		return domain

	@api.depends('installer_ids.partner_id', 'installer_ids.partner_id.commission_plan_id')
	def _compute_referral(self):
		for task in self:
			ref = False

			# Ambil installer pertama yang punya commission plan
			for installer in task.installer_ids:
				partner = installer.partner_id
				if partner and partner.commission_plan_id:
					ref = partner
					break
			
			task.referrer_id = ref

	@api.depends('return_balance_ids')
	def _compute_return_balance_count(self):
		for order in self:
			return_balance_ids = order.return_balance_ids.filtered(lambda x: x.task_id.id == order.id)
			order.return_balance_count = len(return_balance_ids)


	@api.depends('xf_project_subtask_ids.date_deadline_to')
	def _compute_have_installation_date(self):
		for task in self:
			have_installation_date = task.xf_project_subtask_ids.filtered(lambda x: x.date_deadline_to != False)
			if have_installation_date:
				task.have_installation_date = True
			else:
				task.have_installation_date = False


	@api.depends('salesperson_id')
	def _compute_partners(self):
		for task in self:
			if task.salesperson_id:
				user_type = self.env.user.xf_user_type_ids.mapped('type')
				partners = self.env['res.partner'].sudo().search([('parent_id', '=', False)])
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
				partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
				task.partners = partners
			else:
				task.partners = False
	
	def _compute_floor_plan_image_ids(self):
		for task in self:
			task.floor_plan_image_ids = task.sale_order_id.survey_id.floor_plan_image_ids or task.sale_order_id.floor_plan_image_ids
	
	def _check_red_installation_date(self, installation_date):
		if not installation_date:
			return False
		
		default_max_installation = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_installations'))
		schedule_config = self.env['xf.schedule.configuration'].sudo().search([('date', '=', installation_date)], limit=1)
		max_installation_limit = schedule_config.do_number_of_task if schedule_config else default_max_installation
		start_of_day = datetime.combine(installation_date, datetime.min.time())
		end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
		sale_orders = self.env['sale.order'].sudo().search_count([
			('installation_date', '>=', start_of_day),
			('installation_date', '<=', end_of_day),
			('state', '!=', 'cancel'),
		])
		if sale_orders > max_installation_limit:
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

	@api.depends('sale_order_id.payment_term_id')
	def _compute_is_immediate_payment(self):
		for record in self:
			default_immediate_payment = int(record.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_immediate_payment_term_id'))
			current_payment_term = record.sale_order_id.payment_term_id.id
			if default_immediate_payment == current_payment_term:
				record.is_immediate_payment = True
			else:
				record.is_immediate_payment = False

	@api.depends("salesperson_id")
	def _compute_hide_sensitive_info(self):
		current_user = self.env.user
		for record in self:
			is_salesperson = "salesperson" in current_user.xf_user_type_ids.mapped("type")
			record.hide_sensitive_info = is_salesperson and record.salesperson_id != current_user

	def _compute_is_salesperson(self):
		for record in self:
			user_type = self.env.user.xf_user_type_ids.mapped('type')
			if 'salesperson' in user_type:
				record.is_salesperson = True
			else:
				record.is_salesperson = False
	
	def _compute_is_installer(self):
		for record in self:
			user_type = self.env.user.xf_user_type_ids.mapped('type')
			if 'installer' in user_type:
				record.is_installer = True
			else:
				record.is_installer = False
	
	@api.depends('installation_date')
	def _compute_installation_day(self):
		for record in self:
			if record.installation_date:
				record.installation_day = record.installation_date.strftime('%A')
			else:
				record.installation_day = False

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

	@api.depends('xingfloor_project_task_materials_ids')
	def _compute_categ_id(self):
		for task in self:
			categ_ids_set = set()
			
			for move in task.xingfloor_project_task_materials_ids:
				if move.categ_id:
					categ_ids_set.add(move.categ_id.id)
				
			task.unique_categ_ids = [(6, 0, sorted(categ_ids_set))]

	@api.model
	def _search(self, domain, offset=0, limit=None, order=None, access_rights_uid=None):
		context = dict(self._context or {})
		current_user = self.env.user

		return super()._search(domain, offset, limit, order, access_rights_uid)
	
	# @api.model
	# def _get_view(self, view_id=None, view_type='form', **options):
	# 	task_id = options.get('task_id')

	# 	if task_id:
	# 		record = self.env['project.task'].browse(task_id)
	# 	else:
	# 	arch, view = super()._get_view(view_id, view_type, **options)
	# 	arch = self.env['account.analytic.line'].sudo()._apply_timesheet_label(arch)
	# 	if view_type in ['tree', 'pivot', 'graph', 'form'] and self.env.company.timesheet_encode_uom_id == self.env.ref('uom.product_uom_day'):
	# 		arch = self.env['account.analytic.line']._apply_time_label(arch, related_model=self._name)
	# 	return arch, view

	# @api.model
	# def copy(self, default=None):
	# 	if default is None:
	# 		default = {}
		
	# 	next_number = self.env['ir.sequence'].next_by_code('task.workorder')
	# 	default['name'] = next_number

	# 	return super(ProjectTask, self).copy(default)

	def action_fsm_validate(self):
		for task in self:
			uploaded_files = self.env['sgeede.amazon.object'].sudo().search([
					('res_model', '=', 'project.task'), 
					('res_id', '=', task.id),
					'|',
					('mime_type', 'ilike', 'image/'),
					('mime_type', 'ilike', 'video/'),
				])

			uploaded_files += self.env['sgeede.amazon.object'].sudo().env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id('sale.order', task.sale_order_id.id, isDict=False)
			paid_payment_state = all(invoice.payment_state == 'paid' for invoice in task.sale_order_id.invoice_ids)
			
			if task.is_immediate_payment:
				if not paid_payment_state:
					raise ValidationError("All invoice need to be fully paid before start working.")
			
			if len(uploaded_files) == 0 :
				raise ValidationError("Submit photo/video first before Mark as Done.")
			
			# Check if user in used qty is greater than quantity (remarks is required)
			required_user_add_remark = []
			installer_ids = task.installer_ids

			greater_used_qty_material_ids = task.xingfloor_project_task_materials_ids.filtered(lambda x: x.used_qty > x.quantity)

			if greater_used_qty_material_ids:
				for installer in installer_ids:
					if installer.id not in task.xf_project_task_remarks_ids.mapped('user_id.id'):
						required_user_add_remark.append(installer.name)

				if required_user_add_remark:
					raise ValidationError(f"Please add remark for {', '.join(required_user_add_remark)} before Mark as Done.")
				
		res = super(ProjectTask, self).action_fsm_validate()
		for task in self:
			material_have_use_qty = task.xingfloor_project_task_materials_ids.filtered(lambda x: x.used_qty > 0)
			if task.state == '1_done' and material_have_use_qty and not task.sale_line_id.order_id.is_touch_up_order:
				self._create_labour_entries(task)
		return res

	def _create_labour_entries(self, task):
		# xf_activate_labour_fee_by_uom = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_labour_fee_by_uom')
		# xf_default_journal_entry_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_journal_entry_id'))
		# xf_labour_fee_cogs_account_id =  int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_labour_fee_cogs_account_id'))
		# xf_labour_fee_account_id =  int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_labour_fee_account_id'))
		
		xf_activate_labour_fee_by_uom = self.env.company.xf_activate_labour_fee_by_uom
		xf_default_journal_entry_id = self.env.company.xf_default_journal_entry_id.id
		xf_labour_fee_cogs_account_id =  self.env.company.xf_labour_fee_cogs_account_id.id
		xf_labour_fee_account_id =  self.env.company.xf_labour_fee_account_id.id

		if not xf_default_journal_entry_id:
			raise ValidationError("Please setup default journal for labour journal entry first!")
		if not xf_labour_fee_cogs_account_id:
			raise ValidationError("Please setup default COGS account for labour journal entry first!")
		if not xf_labour_fee_account_id:
			raise ValidationError("Please setup default account for labour journal entry first!")

		today = datetime.now()
		date = today.strftime('%Y-%m-%d')
		journal_entries = self.env['account.move'].create({
			'journal_id': xf_default_journal_entry_id,
			'ref': task.name,
			'date': date,
			'invoice_date': date,
			'move_type': 'entry'
		})

		labour_fee = 0
		for material in task.xingfloor_project_task_materials_ids:
			if xf_activate_labour_fee_by_uom:
				amount_by_config = 0
				labour_config = material.product_id.xf_labour_fee_config_ids.filtered(lambda x: x.uom_id.id == material.product_uom_qty.id)[:1]
				if labour_config:
					amount_by_config = labour_config.price
				else:
					amount_by_config = material.product_id.categ_id.labour_fee
				amount = material.used_qty * amount_by_config
				labour_fee += amount
			else:
				amount_by_config = 0
				labour_config = material.product_id.categ_id.xf_contractor_labour_config_ids.filtered(lambda x: x.contractor_id.id == task.xf_contractor_id.id)
				if labour_config:
					amount_by_config = labour_config.labour_fee
				else:
					amount_by_config = material.product_id.categ_id.labour_fee
				amount = material.used_qty * amount_by_config
				labour_fee += amount

		line_ids = []
		labour_account = self.env['account.account'].browse(xf_labour_fee_account_id)
		labour_cogs_account = self.env['account.account'].browse(xf_labour_fee_cogs_account_id)
		labour_val = {
			'account_id': labour_account.id,
			'name': labour_account.name,
			'debit': 0,
			'credit': labour_fee,
			'invoice_date': date,
			'move_id': journal_entries.id,
			'move_type': 'entry'
		}
		line_ids.append((0, 0, labour_val))

		debit_val = {
			'account_id': labour_cogs_account.id,
			'name': labour_cogs_account.name,
			'debit': labour_fee,
			'credit': 0,
			'invoice_date': date,
			'move_id': journal_entries.id,
			'move_type': 'entry'
		}
		line_ids.append((0, 0, debit_val))
		journal_entries.update({'line_ids': line_ids})
		journal_entries.action_post()
		task.write({'labour_move_id': journal_entries.id})
		return

	@api.onchange('project_id')
	def _onchange_project_id(self):
		if self.state not in ['04_waiting_normal', '05_postpone', '06_postpone_requested']:
			self.state = '00_posted'

	def _compute_state(self):
		for task in self:
			print('KE SINIIIIIIIIIIIIII')
			dependent_open_tasks = []
			if task.allow_task_dependencies:
				dependent_open_tasks = [dependent_task for dependent_task in task.depend_on_ids if dependent_task.state not in CLOSED_STATES]
			# if one of the blocking task is in a blocking state
			if dependent_open_tasks:
				# here we check that the blocked task is not already in a closed state (if the task is already done we don't put it in waiting state)
				if task.state not in CLOSED_STATES:
					task.state = '04_waiting_normal'
			# if the task as no blocking dependencies and is in waiting_normal, the task goes back to in progress
			elif task.state not in CLOSED_STATES:
				task.state = '00_posted'


	def action_open_top_up_product(self):
		sale = False
		for task in self:
			if task.sale_line_id.order_id:
				sale = self.env['sale.order'].browse(task.sale_line_id.order_id.id)

		if not sale:
			raise ValidationError("Sale Order not define.")

		wiz = self.env['xf.top.up.product.wizard'].create({'sale_id': sale.id})
		return {
			'type': 'ir.actions.act_window',
			'name': 'Add On Product',
			'res_model': 'xf.top.up.product.wizard',
			'res_id': wiz.id,
			'view_mode': 'form',
			'target': 'new',
		}
	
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

		xf_touchup_order_line_ids = []
		for line in self.sale_line_id.order_id.order_line:
			if line.product_id.type == 'product':
				values = {
					'product_id': line.product_id.id,
					'quantity': line.product_uom_qty,
					'price_unit': line.price_unit,
					'product_uom': line.product_uom.id,
					'supply_type_id': line.supply_type_id.id,
					'installation_type_id': line.installation_type_id.id,
				}
				xf_touchup_order_line_ids.append((0,0,values))


		wiz = self.env['xf.touch.up.order.wizard'].create({
			'sale_id': self.sale_line_id.order_id.id, 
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

	@api.depends('sale_line_id','sale_line_id.product_id')
	def _compute_project_task_type(self):
		for task in self:
			install_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id'))
			supply_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_supply_product_tmpl_id'))
			if task.sale_line_id and task.sale_line_id.product_id.id == install_product:
				task.project_task_type = 'installation'
			elif task.sale_line_id and task.sale_line_id.product_id.id == supply_product:
				task.project_task_type = 'delivery'
			else:
				task.project_task_type = 'installation'
	
	@api.depends('description')
	def _compute_description_text(self):
		for record in self:
			if record.description:
				soup = BeautifulSoup(record.description, "html.parser")
				record.description_text = soup.get_text(separator=" ", strip=True)
			else:
				record.description_text = ""

	def action_view_return_balance(self):
		return {
			'type': 'ir.actions.act_window',
			'name': 'Installation',
			'res_model': 'stock.picking',
			'view_mode': 'tree,form',
			'target': 'current',
			'domain': [('task_id','=',self.id)]
		}

	def action_open_return_balance(self):
		# installer_data = self._get_installer_data()

		# admin_id = False
		# installer_id = False
		# if installer_data.get('is_installer', False):
		# 	installer_id = self.env.user.id
		# if installer_data.get('is_admin', False):
		# 	admin_id = self.env.user.id

		_get_return_material = self._prepare_return_material()
		materials = _get_return_material.get('xf_return_balance_material_ids')

		return_balance_wiz = self.env['xf.return.balance.wizard'].create({
			'project_task_id': self.id,
			'xf_return_balance_material_ids': materials,
			'driver_id': self.driver_id.id,
			'jobsite_address': self.jobsite_address,
			'delivery_address': self.delivery_address,
		})

		return {
			'type': 'ir.actions.act_window',
			'name': 'Return Balance',
			'res_model': 'xf.return.balance.wizard',
			'view_mode': 'form',
			'target': 'new',
			'res_id': return_balance_wiz.id,
		}

	def action_create_return_balance(self, materials, driver, reason):
		self.ensure_one()

		include_local_orders = materials.filtered(lambda x: x.material_id.is_local)
		if include_local_orders:
			local_material_desc = ''
			for local in include_local_orders:
				local_material_desc += f"- {local.material_id.product_id.name}\n"

			local_desc = f"Sorry, you cannot return a product that used local uom. Please remove product below: \n{local_material_desc}"
			raise ValidationError(local_desc)

		material_to_returns = materials.filtered(lambda x: x.product_uom_qty > x.used_qty)
		if not material_to_returns:
			raise ValidationError("Sorry, this work order done have material to return")

		warehouse = self.env['stock.warehouse'].sudo().search([('code','=','WH'),('company_id','=',self.env.company.id)], limit=1)
		# if not warehouse:
		# 	raise ValidationError("Sorry, warehouse for "+ str(self.env.company.name) +" not found.")

		if warehouse:
			out_type_id = warehouse.out_type_id
			return_picking = out_type_id.return_picking_type_id
			location_id = return_picking.default_location_src_id
			location_dest_id = return_picking.default_location_dest_id

			if not return_picking:
				raise ValidationError("Sorry, the return type is not found. Please check your configuration.")
			if not location_id:
				raise ValidationError("Sorry, the source location from "+ str(return_picking.name) +" is not found. Please check your configuration.")
			if not location_id:
				raise ValidationError("Sorry, the destination location from "+ str(return_picking.name) +" is not found. Please check your configuration.")
			
			return_balance = self.env['stock.picking'].create({
				'partner_id': self.sale_line_id.order_id.partner_id.id,
				'origin' : f"Return Balance from {self.name}",
				'company_id' : self.env.company.id,
				'picking_type_id': return_picking.id,
				'driver_id': self.sale_line_id.order_id.driver_id.id,
				'location_id': location_id.id,
				'location_dest_id': location_dest_id.id,
				'picking_type_code': 'incoming',
				'task_id': self.id,
				'sale_id': self.sale_line_id.order_id.id,
				'driver_id': driver.id,
				'jobsite_address': self.jobsite_address,
				'delivery_address': self.delivery_address,
			})

			stock_moves = []
			for line in material_to_returns:
				return_qty = line.product_uom_qty - line.used_qty
				values = {
					'name': line.product_id.name,
					'product_id': line.product_id.id,
					'location_id': location_id.id,
					'location_dest_id': location_dest_id.id,
					'sale_line_id': line.sale_line_id.id,
					'material_line_id': line.material_id.id,
					'product_uom_qty': return_qty,
					'prepared_qty': return_qty,
					'quantity': return_qty,
				}
				stock_moves.append((0,0,values))
				line.material_id.write({'return_balance_date': datetime.now(), 'return_ids': return_balance.ids, 'line_reason': reason})

			return_balance.update({'move_ids_without_package': stock_moves})
			return_balance.action_confirm()

			today = datetime.now()
			formatted_date = today.strftime('%d-%m-%Y %H:%M')
			body = f"The return balance successfully created by {self.env.user.name} at {formatted_date}"
			self.message_post(body=body)

			message = 'Succesfully create return balance'
			return {
				'type': 'ir.actions.act_window',
				'name': 'Installation',
				'res_model': 'stock.picking',
				'view_mode': 'tree,form',
				'target': 'current',
				'res_id': return_balance.id,
				'domain': [('id','=',return_balance.id)]
			}


	#OLD FUNCTION, DONT DELETE
	# def action_return_balance(self, xf_return_balance_material_ids, installer_id, admin_id, driver_id):
	# 	zero_lines = xf_return_balance_material_ids.filtered(lambda x: x.used_qty == 0)
	# 	if zero_lines:
	# 		raise ValidationError("Please input the used quantity")

	# 	grouped_data = {}
	# 	for line in xf_return_balance_material_ids:
	# 		if line.used_qty > line.product_uom_qty:
	# 			raise ValidationError("You cannot assign the used qty more than the demand quantity.")

	# 		material_qty = line.material_id.used_qty
	# 		user_type = self.env.user.xf_user_type_ids.mapped('type')
	# 		# if 'admin' not in user_type and line.material_id.return_ids and line.used_qty > line.material_id.used_qty:
	# 		# 	raise ValidationError("Sorry, you cannot assign used qty more than "+ str(line.material_id.used_qty) +". Please contact the admin to change.")

	# 		if line.material_id.return_ids and line.used_qty == line.material_id.used_qty:
	# 			raise ValidationError(str(int(line.material_id.used_qty)) +" used qty has returned.")

	# 		line.material_id.write({'used_qty': line.used_qty})
	# 		if line.product_uom_qty == line.used_qty:
	# 			pass
	# 		else:
	# 			do_qty = 0
	# 			return_qty = line.product_uom_qty - line.used_qty
	# 			if line.material_id.return_ids:
	# 				if line.used_qty > material_qty:
	# 					do_qty = line.used_qty - material_qty
	# 				elif line.used_qty < material_qty:
	# 					return_qty = material_qty - line.used_qty
	# 				else:
	# 					return_qty = line.product_uom_qty - line.used_qty

	# 			sale = self.env['sale.order'].search([('id','=', self.sale_line_id.order_id.id)], limit=1)
	# 			not_done = False
	# 			for pick in sale.picking_ids:
	# 				if pick.state not in ['cancel','done'] and pick.picking_type_code == 'outgoing' and not pick.return_id:
	# 					not_done = True
	# 					break

	# 			if not_done:
	# 				raise ValidationError("Delivery Order still open, Please validate first to proceed this return balance.")

	# 			if sale and sale.picking_ids:
	# 				picking_id = sale.picking_ids.filtered(lambda pick: pick.state == 'done' and pick.picking_type_code == 'outgoing')[0]
	# 				picking_type_id = picking_id.picking_type_id.return_picking_type_id.id
	# 				if picking_type_id and picking_id and do_qty == 0:
	# 					return_wiz = self.env['stock.return.picking'].sudo().create({
	# 						'location_id': picking_id.sale_id.warehouse_id.lot_stock_id.id, 
	# 						'picking_id': picking_id.id
	# 					})
	# 					for move_line in picking_id.move_ids_without_package:
	# 						if line.product_id.id == move_line.product_id.id:
	# 							product_uom = line.product_uom_id
	# 							ratio = 0
	# 							if line.product_uom_id.uom_type != 'reference':
	# 								product_uom = line.product_uom_id.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')
	# 								ratio = line.product_uom_id.ratio

	# 							if ratio > 0:
	# 								return_qty = return_qty * ratio

	# 							self.env['stock.return.picking.line'].create({
	# 								'product_id': line.product_id.id,
	# 								'quantity': return_qty,
	# 								'uom_id': product_uom.id,
	# 								'move_id': move_line.id,
	# 								'wizard_id': return_wiz.id
	# 							})
	# 					return_values = return_wiz.create_returns()
	# 					res_id = return_values.get('res_id')
	# 					return_picking = self.env['stock.picking'].sudo().browse(res_id)
	# 					if return_picking:
	# 						# return_picking.write({'picking_type_id': picking_type_id})
	# 						return_picking.action_confirm()
	# 						line.material_id.write({'return_balance_date': datetime.now(), 'return_ids': [(4, return_picking.id)]})

	# 						assigner = installer_id.name or admin_id.name
	# 						if assigner:
	# 							get_date = datetime.now()
	# 							assign_date = get_date.strftime('%d %b %Y')
	# 							display_message = "Return Balance assigned by: "+ assigner +" on "+ assign_date + '\n' + ". Return reference: "+ return_picking.name
	# 							project_task = self.env['project.task'].browse(self.id)
	# 							if project_task:
	# 								project_task.message_post(body=display_message)
								
	# 				elif picking_id and do_qty > 0:
	# 					new_picking = self.env['stock.picking'].create({
	# 						'partner_id': picking_id.partner_id.id,
	# 						'origin' : picking_id.sale_id.name,
	# 						'company_id' : picking_id.company_id.id,
	# 						'picking_type_id': picking_id.picking_type_id.id,
	# 						'driver_id': picking_id.driver_id.id,
	# 						'location_id': picking_id.location_id.id,
	# 						'location_dest_id': picking_id.sale_id.warehouse_id.lot_stock_id.id,
	# 						'picking_type_code': 'outgoing',
	# 					})
						
	# 					for move_line in picking_id.move_ids_without_package:
	# 						product_uom = line.product_uom_id
	# 						ratio = 0
	# 						if line.product_uom_id.uom_type != 'reference':
	# 							product_uom = line.product_uom_id.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')
	# 							ratio = line.product_uom_id.ratio

	# 						if ratio > 0:
	# 							do_qty = do_qty * ratio

	# 						if line.product_id.id == move_line.product_id.id:
	# 							qty = move_line.quantity
	# 							new_stock_move = move_line.copy({
	# 								'product_id': line.product_id.id,
	# 								'product_uom_qty': do_qty,
	# 								'quantity': do_qty,
	# 								'name': line.product_id.name,
	# 								'product_uom': product_uom.id,
	# 								'location_id': picking_id.location_id.id,
	# 								'location_dest_id': picking_id.sale_id.warehouse_id.lot_stock_id.id,
	# 								'picking_id' : new_picking.id,
	# 								'date' : datetime.now(),
	# 								'product_delivery_date': datetime.now(),
	# 								'move_line_ids': move_line.move_line_ids,
	# 							})
	# 							line.sale_line_id.move_ids += new_stock_move

	# 							quant_id = self.env['stock.quant'].search([('product_id','=',new_stock_move.product_id.id),('location_id','=',new_stock_move.location_id.id)], limit=1)
	# 							for mvline in new_stock_move.move_line_ids:
	# 								if not mvline.quant_id:
	# 									mvline.write({'quant_id': quant_id.id})

	# 							if move_line.quantity == 0:
	# 								move_line.write({'quantity': qty})

	# 					new_picking.action_confirm()
	# 					line.material_id.write({'return_balance_date': datetime.now(), 'return_ids': [(4, new_picking.id)]})

	# 					assigner = installer_id.name or admin_id.name
	# 					if assigner:
	# 						get_date = datetime.now()
	# 						assign_date = get_date.strftime('%d %b %Y')
	# 						display_message = "Return Balance assigned by: "+ assigner +" on "+ assign_date + '\n' + ". DO reference: "+ new_picking.name
	# 						project_task = self.env['project.task'].browse(self.id)
	# 						if project_task:
	# 							project_task.message_post(body=display_message)
	# 				else:
	# 					pass
	# 	return

	def action_rejected_work_permit(self):
		self.ensure_one()

		xf_rejected_work_permit_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rejected_work_permit_product_id'))
		xf_rejected_work_permit_product_amount = float(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rejected_work_permit_amount'))

		if not xf_rejected_work_permit_product:
			raise ValidationError("Please define default rejected work permit product first!, Please contact your administrator.")
		
		product_id = self.env['product.product'].sudo().browse(xf_rejected_work_permit_product)
		
		values = {
			'product_id': xf_rejected_work_permit_product,
			'name': product_id.name,
			'price_unit': xf_rejected_work_permit_product_amount,
			'order_id': self.sale_order_id.id,
		}

		self.env['sale.order.line'].create(values)
	
	def _prepare_return_material(self):
		self.ensure_one()
		material_to_returns = self.xingfloor_project_task_materials_ids.filtered(lambda x: x.quantity > x.used_qty and not x.return_ids)
		if not material_to_returns:
			raise ValidationError("Sorry, this work order done have material to return")

		materials = []
		return_balance_date = False
		for material in material_to_returns:
			if not material.is_self_collect:
				lines = {
					'product_id': material.product_id.id,
					'product_uom_qty': material.quantity,
					'used_qty': material.used_qty,
					'product_uom_id': material.product_uom_qty.id,
					'material_id': material.id,
					'return_balance_date': material.return_balance_date,
					'return_ids': material.return_ids,
					'sale_line_id': material.sale_line_id.id,
					'balance_qty': material.quantity - material.used_qty
				}
				materials.append((0,0,lines))

		return {
			'xf_return_balance_material_ids': materials,
			'xf_return_balance_material_ids_list': materials,
		}
	
	def _get_installer_data(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		is_admin = 'admin' in user_type
		is_installer = self.env.user.id in self.installer_ids.ids
		if not (is_installer or is_admin):
			raise ValidationError("Sorry, you are not allowed to do return balance.")

		if not self.xingfloor_project_task_materials_ids:
			raise ValidationError("No material product defined!")

		selfcollect_materials = self.xingfloor_project_task_materials_ids.filtered(lambda x: x.is_self_collect == True)
		if len(selfcollect_materials) == len(self.xingfloor_project_task_materials_ids):
			raise ValidationError("All material has been collected.")
		
		return {
			'is_installer': is_installer,
			'is_admin': is_admin,
		}
		
	#OLD FUNCTION DONT DELETE
	# def action_open_return_balance(self):
	# 	installer_data = self._get_installer_data()

	# 	admin_id = False
	# 	installer_id = False
	# 	if installer_data.get('is_installer', False):
	# 		installer_id = self.env.user.id
	# 	if installer_data.get('is_admin', False):
	# 		admin_id = self.env.user.id

	# 	_get_return_material = self._prepare_return_material()
	# 	materials = _get_return_material.get('xf_return_balance_material_ids')
	# 	return_balance_date = _get_return_material.get('return_balance_date')

	# 	today = datetime.now()
	# 	if today and return_balance_date and today.strftime('%Y-%m-%d') > return_balance_date.strftime('%Y-%m-%d'):
	# 		confirm_date = return_balance_date.strftime('%d %b %Y')
	# 		raise ValidationError("This return balance has confirmed by installer on "+ str(confirm_date))

	# 	return_balance_wiz = self.env['xf.return.balance.wizard'].create({
	# 		'project_task_id': self.id,
	# 		'installer_id': installer_id,
	# 		'admin_id': admin_id,
	# 		'xf_return_balance_material_ids': materials,
	# 		'driver_id': self.driver_id.id,
	# 	})

	# 	return {
	# 		'type': 'ir.actions.act_window',
	# 		'name': 'Return Balance',
	# 		'res_model': 'xf.return.balance.wizard',
	# 		'view_mode': 'form',
	# 		'target': 'new',
	# 		'res_id': return_balance_wiz.id,
	# 	}
	
	def read(self, fields=None, load='_classic_read'):
		self = self.with_context(read_orders=True)
		records = super(ProjectTask, self).read(fields=fields, load=load)
		context = self.env.context
		user = self.env.user.id
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if 'salesperson' in user_type:
			if context.get('from_worker_calendar_view') and self and len(self) == 1 and self.salesperson_id.id != user and not context.get('default_installer_ids'):
				raise ValidationError("Sorry, you are not allowed to access this record!")
		return records

	# 	# if context.get('from_worker_calendar_view') and self and len(self) == 1 and self.salesperson_id.id != user:
	# 	# 	raise ValidationError("Sorry, you are not allowed to access this record!")
	# 	return records

	def generate_work_order_sequence(self, sale, origin):
		next_number = ''
		sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.task.workorder'),('company_id','=',self.env.company.id)], limit=1)
		if sequence and not (sale.is_touch_up_order or sale.is_topup_order or sale.is_repair_order) or not (sale.sale_id or sale.exchange_sale_id or sale.topup_sale_id):
			so_number = origin
			if so_number.startswith('SO-'):
				work_order_number = so_number.replace('SO-', 'XTF-WO-')
			else:
				work_order_number = f"XTF-WO-{so_number}"

			counter = 1
			original_work_order_number = work_order_number
			while self.env['project.task'].search([('name', '=', work_order_number)]):
				work_order_number = f"{original_work_order_number}-{counter:02d}"
				counter += 1
			next_number = work_order_number
		elif sequence and (sale.is_touch_up_order or sale.is_topup_order or sale.is_repair_order or sale.is_exchange_order or sale.is_other_order) and (sale.exchange_sale_id or sale.topup_sale_id or sale.sale_id):
			so_number = origin
			if so_number.startswith('SO-'):
				so_number = so_number.replace('SO-', '')
			base_work_order = f"XTF-WO-{so_number}"

			suffix_parts = so_number.split('-')
			if len(suffix_parts) >= 3:
				suffix = '-' + '-'.join(suffix_parts[-2:])
			else:
				suffix = ''

			work_order_number = base_work_order

			counter = 1
			original_work_order_number = work_order_number
			while self.env['project.task'].search([('name', '=', work_order_number)]):
				if suffix:
					base_part = '-'.join(suffix_parts[:-2])  # the part without suffix
					work_order_number = f"XTF-WO-{base_part}-{counter:02d}{suffix}"
				else:
					work_order_number = f"{original_work_order_number}-{counter:02d}"
				counter += 1
			next_number = work_order_number
		else:
			next_number = self.env['ir.sequence'].sudo().next_by_code('xf.task.workorder') or 'New'

		return next_number


	@api.model
	def create(self, vals):
		if vals.get('sale_line_id'):
			sale = self.env['sale.order'].search([('id','=',vals.get('sale_order_id'))], limit=1)
			sale_line = self.env['sale.order.line'].search([('id', '=', vals.get('sale_line_id'))], limit=1)
			install_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id'))
			supply_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_supply_product_tmpl_id'))

			if sale_line.product_template_id.id == install_product:
				sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.task.workorder'),('company_id','=',self.env.company.id)], limit=1)

				if sequence and not (sale.is_touch_up_order or sale.is_topup_order or sale.is_repair_order) or not (sale.sale_id or sale.exchange_sale_id or sale.topup_sale_id):

					if sale and sale.name:
						so_number = sale.name
						if so_number.startswith('SO-'):
							work_order_number = so_number.replace('SO-', 'XTF-WO-')
						else:
							work_order_number = f"XTF-WO-{so_number}"

						counter = 1
						original_work_order_number = work_order_number
						while self.env['project.task'].search([('name', '=', work_order_number)]):
							work_order_number = f"{original_work_order_number}-{counter:02d}"
							counter += 1
						
						vals['name'] = work_order_number
						
				elif sequence and (sale.is_touch_up_order or sale.is_topup_order or sale.is_repair_order or sale.is_exchange_order or sale.is_other_order) and (sale.exchange_sale_id or sale.topup_sale_id or sale.sale_id):
					if sale and sale.name:
						so_number = sale.name
						if so_number.startswith('SO-'):
							so_number = so_number.replace('SO-', '')
						base_work_order = f"XTF-WO-{so_number}"

						suffix_parts = so_number.split('-')
						if len(suffix_parts) >= 3:
							suffix = '-' + '-'.join(suffix_parts[-2:])
						else:
							suffix = ''

						work_order_number = base_work_order

						counter = 1
						original_work_order_number = work_order_number
						while self.env['project.task'].search([('name', '=', work_order_number)]):
							if suffix:
								base_part = '-'.join(suffix_parts[:-2])  # the part without suffix
								work_order_number = f"XTF-WO-{base_part}-{counter:02d}{suffix}"
							else:
								work_order_number = f"{original_work_order_number}-{counter:02d}"
							counter += 1

						vals['name'] = work_order_number

					# old condition, dont delete
					# if sale and sale.name:
					# 	so_number = sale.name
					# 	if so_number.startswith('SO-'):
					# 		base_work_order = so_number.replace('SO-', 'XTF-WO-')
					# 	else:
					# 		base_work_order = f"XTF-WO-{so_number}"
						

					# 	suffix_parts = sale.name.split('-')
					# 	if len(suffix_parts) >= 3:
					# 		suffix = '-' + '-'.join(suffix_parts[-2:])
					# 		work_order_number = base_work_order + suffix
					# 	else:
					# 		work_order_number = base_work_order
						

					# 	counter = 1
					# 	original_work_order_number = work_order_number
					# 	while self.env['project.task'].search([('name', '=', work_order_number)]):
					# 		if suffix_parts and len(suffix_parts) >= 3:

					# 			base_part = base_work_order.split('-')[:-2]
					# 			suffix = '-' + '-'.join(suffix_parts[-2:])
					# 			work_order_number = '-'.join(base_part) + f"-{counter:02d}" + suffix
					# 		else:
					# 			work_order_number = f"{original_work_order_number}-{counter:02d}"
					# 		counter += 1
						
					# 	vals['name'] = work_order_number
				
			vals['xf_contractor_id'] = sale.xf_contractor_id.id
			vals['driver_id'] = sale.driver_id.id
			vals['installer_ids'] = sale.installer_ids
			vals['installation_date'] = sale.installation_date
			vals['installation_date_to'] = sale.installation_date_to
			vals['cement_date'] = sale.cement_date
			vals['leveling_date'] = sale.leveling_date
			vals['screeding_date'] = sale.screeding_date
			vals['salesperson_id'] = sale.user_id.id
			vals['dismantle_date'] = sale.dismantle_date
			vals['clear_rubbish_date'] = sale.clear_rubbish_date
			vals['laying_direction'] = sale.laying_direction
			vals['touch_up_reason'] = sale.touch_up_reason
					
			if sale and sale.jobsite_address:
				vals['jobsite_address'] = sale.jobsite_address
				vals['delivery_address'] = sale.delivery_address
			# else:
			# 	vals['jobsite_address'] = sale.partner_shipping_id.contact_address_complete
			if sale:
				xingfloor_project_task_materials_ids = []
				supply_install_lines = sale.order_line.filtered(lambda x: (x.supply_type_id.supply_type == 'supply_install_a' or x.supply_type_id.supply_type == 'supply_install_b' or x.supply_type_id.is_install == True) and x.product_id.product_tmpl_id.categ_id.is_material_category == True)
				service_install = sale.order_line.filtered(lambda x: x.product_id.product_tmpl_id.detailed_type == 'service' and x.product_id.id != sale_line.product_id.id and x.product_id.product_tmpl_id.categ_id.is_material_category == True and x.supply_install_id)
				supply_install_lines = (supply_install_lines | service_install).sorted('sequence')
				if supply_install_lines:
					for supply_install in supply_install_lines:
						sale_line = sale.order_line.filtered(lambda x: x.product_id.id == supply_install.product_id.id)[:1]
						
						sqft = supply_install.sqft
						if supply_install.original_quantity > 0 and supply_install.product_uom.is_sqft:
							sqft = supply_install.original_quantity
						elif supply_install.product_uom.is_sqft:
							sqft = supply_install.product_uom_qty
						elif not supply_install.product_uom.is_sqft:
							sqft_uom = supply_install.product_uom.category_id.uom_ids.filtered(lambda x: x.is_sqft)[:1]
							if sqft_uom:
								if supply_install.original_quantity > 0:
									sqft = supply_install.product_uom._compute_quantity(supply_install.original_quantity, sqft_uom)
								else:
									sqft = supply_install.product_uom._compute_quantity(supply_install.product_uom_qty, sqft_uom)
							else:
								sqft = 0
							
						ref_uom = supply_install.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
						product_uom_qty = supply_install.product_uom_qty
						if supply_install.original_quantity > 0 and supply_install.product_uom.is_sqft:
							product_uom_qty = supply_install.original_quantity

						converted_qty = product_uom_qty
						if supply_install.product_uom.uom_type != 'reference':
							converted_qty = supply_install.product_uom._compute_quantity(product_uom_qty, ref_uom)
							
						lines = {
							'installation_type_id': supply_install.installation_type_id.id,
							'product_id': supply_install.product_id.id,
							'name': supply_install.name,
							'sqft': sqft,
							# 'quantity': sum(supply_install.move_ids.filtered(lambda x: x.picking_id.picking_type_code == 'outgoing').mapped('product_uom_qty')) if supply_install.move_ids else supply_install.product_uom_qty,
							'quantity': converted_qty,
							'area': supply_install.area,
							'line_reason': supply_install.line_reason,
							# 'product_uom_qty': supply_install.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference').id,
							'product_uom_qty': ref_uom.id,
							'sale_line_id': supply_install.id,
							'is_self_collect': supply_install.is_self_collect,

						}
						xingfloor_project_task_materials_ids.append((0,0,lines))

				if sale_line.product_id.product_tmpl_id.id == supply_product:
					supply_only_lines = sale.order_line.filtered(lambda x: (x.supply_type_id.supply_type == 'supply_only_a' or x.supply_type_id.supply_type == 'supply_only_b') and x.product_id.product_tmpl_id.categ_id.is_material_category == True).sorted('sequence')
					if supply_only_lines:
						for supply_only in supply_only_lines:
							sale_line = sale.order_line.filtered(lambda x: x.product_id.id == supply_only.product_id.id)[:1]
							lines = {
								'product_id': supply_only.product_id.id,
								'name': supply_only.name,
								'sqft': supply_only.sqft,
								'quantity': sum(supply_only.move_ids.filtered(lambda x: x.picking_id.picking_type_code == 'outgoing').mapped('product_uom_qty')) if supply_only.move_ids else supply_only.product_uom_qty,
								'area': supply_only.area,
								'line_reason': supply_only.line_reason,
								'product_uom_qty': supply_only.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference').id,
								'sale_line_id': supply_only.id,
								'is_self_collect': supply_install.is_self_collect,
							}
							xingfloor_project_task_materials_ids.append((0,0,lines))

				if xingfloor_project_task_materials_ids:
					vals['xingfloor_project_task_materials_ids'] = xingfloor_project_task_materials_ids

		res = super(ProjectTask, self).create(vals)
		
		install_product = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id'))
		if res and res != False and len(res) == 1 and res.sale_line_id and res.sale_order_id and res.sale_line_id.product_template_id.id == install_product:
			if res.sale_order_id.is_floor_uneven:
				note = f"The floor is uneven. Need approval from Salesperson - {sale.user_id.name}"
				res.activity_schedule(
					'xingfloor_custom.xf_mail_activity_installation_approve',
					note=note,
					user_id=sale.user_id.id,
				)
				sale.user_id.firebase_fcm_send(body=note)
				res.is_approved = 'to_approve'
	
			if res.installer_ids:
				res.send_notification(res.installer_ids, "Assign Installer", "You have been assigned to this installation")

		if not res.origin_sale_order_id and res.sale_order_id:
			res.origin_sale_order_id = res.sale_order_id.id
   
		if res.sale_order_id and res.sale_order_id.padlock_no:
			print('create projct==========')
			message = f"Padlock No: {res.sale_order_id.padlock_no} added."
			res.message_post(body=message)
		return res

	def write(self, vals):
		print('WRITE projct==========')
		for task in self:
			old_installers = task.installer_ids

			if vals.get('jobsite_address') and task.sale_order_id and task.sale_order_id.jobsite_address != vals.get('jobsite_address'):
				task.sale_order_id.jobsite_address = vals.get('jobsite_address')
				if task.sale_order_id.invoice_ids:
					for inv in task.sale_order_id.invoice_ids:
						inv.jobsite_address = vals.get('jobsite_address')
			# elif vals.get('jobsite_address') == False:
			# 	vals['jobsite_address'] = task.sale_order_id.partner_shipping_id.contact_address_complete
			# 	task.sale_order_id.jobsite_address = task.sale_order_id.partner_shipping_id.contact_address_complete
			# 	if task.sale_order_id.invoice_ids:
			# 		for inv in task.sale_order_id.invoice_ids:
			# 			inv.jobsite_address = task.sale_order_id.partner_shipping_id.contact_address_complete
			else:
				pass

			if vals.get('xf_contractor_id') and task.sale_order_id and task.sale_order_id.xf_contractor_id.id != vals.get('xf_contractor_id'):
				task.sale_order_id.xf_contractor_id = vals.get('xf_contractor_id')
			if vals.get('salesperson_id') and task.sale_order_id and task.sale_order_id.user_id.id != vals.get('salesperson_id'):
				task.sale_order_id.user_id = vals.get('salesperson_id')

			for material in task.xingfloor_project_task_materials_ids:
				if material.sale_line_id and material.sale_line_id.is_self_collect == True and not material.is_self_collect:
					material.is_self_collect = True

		res = super(ProjectTask, self).write(vals)
		
		if 'is_postpone' in vals and 'xf_project_subtask_ids' not in vals:
			if not self.env.context.get('skip_sync'):
				self.with_context(skip_sync=True).xf_project_subtask_ids.write({
					'is_postpone': vals['is_postpone']
				})
				
		for task in self:
			if vals.get('installer_ids') and task.project_task_type == 'installation':
				if old_installers:
					new_installers = (task.installer_ids - old_installers)
					removed_installers = old_installers - task.installer_ids
					existing_installers = task.installer_ids.filtered(lambda existing: existing not in new_installers and existing not in removed_installers) | task.sale_order_id.user_id

					if new_installers or removed_installers:
						if task.sale_order_id:
							task.sale_order_id.installer_ids = task.get_most_common('installation', 'installer_ids')

						summary = "Reassign Installer"
						
						note = "You have been replaced by a new installer."
						task.send_notification(removed_installers, summary, note)

						note = "You have been assigned to this task."
						task.send_notification(new_installers, summary, note)

						note = f"Installer changed from {', '.join(old_installers.mapped('name')) if old_installers else 'None'} to {', '.join((task.installer_ids).mapped('name')) if task.installer_ids else 'None'}."
						task.send_notification(existing_installers, summary, note)

			if vals.get('installation_date'):
				if self.env.context.get('reschedule_reason'):
					if task.sale_order_id:
						new_installation_date = self.get_most_common('installation', 'installation_date')
						new_installation_date_to = self.get_most_common('installation', 'installation_date_to')
						task.sale_order_id.with_context(skip_planning_onchange_sale=True).write({
							'installation_date': new_installation_date,
							'installation_date_to': new_installation_date_to
						})

						if task.sale_order_id.survey_id:
							task.sale_order_id.survey_id.installation_date = new_installation_date
							task.sale_order_id.survey_id.installation_date_to = new_installation_date_to

						# if task.xf_project_subtask_ids:
						# 	installation_subtasks = task.xf_project_subtask_ids.filtered(lambda x: x.date_type == 'installation')
						# 	for sub in installation_subtasks:
						# 		sub.date_deadline = new_installation_date
						# 		sub.date_deadline_to = new_installation_date_to

					users = task.sale_order_id.user_id | task.installer_ids
					summary = "Reschedule Installation Date"
				
					note = f"Installation date has been rescheduled to {vals.get('installation_date')}. Reason : {self.env.context.get('reschedule_reason')}"
					task.send_notification(users, summary, note)

			if vals.get('description'):
				summary = f"Note: {task.name}"
	
				if not self.env.context.get('instruction'):
					body = f"{vals.get('description')}"

					if body:
						try:
							body = re.match(r"<(\w+)(?:\s[^>]*)?>(.*?)<\/\1>", body, re.DOTALL).group(2)
						except AttributeError:
							pass

					for installer in task.installer_ids:
						self.send_notification(installer, summary, body)

			# if 'is_floor_uneven' in vals:
			# 	if task.sale_order_id:
			# 		task.sale_order_id._update_is_floor_uneven()

			have_schedule = task.xf_project_subtask_ids.filtered(lambda x: x.planning_id)
			if have_schedule and (
				vals.get('partner_id') or 
				vals.get('padlock_no') or
				vals.get('jobsite_address') or 
				vals.get('laying_direction') or
				vals.get('xf_project_task_remarks_ids') or 
				vals.get('sale_line_id')
			) and not self.env.context.get('create_planning'):
				for sub in task.xf_project_subtask_ids:
					plannings = sub.planning_id | sub.planning_ids
					for planning in plannings:
						planning.sudo().write({'customer_id': task.partner_id.id})
						planning.sudo().onchange_task()


			if task.state != '1_canceled' and have_schedule:
				for sub in task.xf_project_subtask_ids:
					print('aaaaa')
					plannings = sub.planning_id | sub.planning_ids
					print(plannings, 'bbbb')
					if sub.state != 'new':
						print('cccc')
						plannings_to_update = plannings.filtered(lambda x: x.state == 'draft')
						print('dddd')
						if plannings_to_update:
							for pln in plannings_to_update:
								pln.sudo().action_send()

					# Need to close and still post when user use discard and planningn need under publish
					# if sub.state == 'new':
					# 	plannings_to_update = plannings.filtered(lambda x: x.state == 'published')
					# 	if plannings_to_update:
					# 		for pln in plannings_to_update:
					# 			pln.sudo().action_unpublish()


			if task.state == '1_canceled' and have_schedule:
				for sub in task.xf_project_subtask_ids:
					plannings = sub.planning_id | sub.planning_ids
					plannings_to_update = plannings.filtered(lambda x: x.state == 'published')

					for planning in plannings_to_update:
						planning.sudo().action_unpublish()

			if vals.get('active') == True:
				for sub in task.xf_project_subtask_ids:
					plannings = sub.planning_id | sub.planning_ids
					plannings_to_update = plannings.filtered(lambda x: x.active == False)
					for planning in plannings_to_update:
						planning.sudo().write({'active': True})

			if vals.get('active') == False:
				for sub in task.xf_project_subtask_ids:
					plannings = sub.planning_id | sub.planning_ids
					plannings_to_update = plannings.filtered(lambda x: x.active == True)
					for planning in plannings_to_update:
						planning.sudo().write({'active': False})

		return res

	def update_work_order_status(self, task):
		task.write({'state': '1_done'})
		return
	
	def get_most_common(self, project_task_type, field_name):
		filtered_task = self.sale_order_id.tasks_ids.filtered(lambda t: t.project_task_type == project_task_type)

		field_values = []
		for task in filtered_task:
			field_value = getattr(task, field_name, None)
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

	def get_earliest_date(self, project_task_type, field_name):
		filtered_task = self.sale_id.picking_ids.filtered(
			lambda p: p.picking_type_code == project_task_type 
			and p.state not in ['done', 'cancel']
		)

		field_values = [
			getattr(task, field_name, None)
			for task in filtered_task
			if getattr(task, field_name, None)
		]

		if field_values and isinstance(field_values[0], (date, datetime)):
			return min(field_values)
			
		return False
		
	def action_timer_start(self):
		for record in self:
			if record.sale_order_id:
				picking = record.sale_order_id.picking_ids.filtered(
					lambda picking: picking.picking_type_code == 'outgoing'
				)

				if picking:
					if not picking[0].do_installation:
						raise ValidationError(_("Delivery still open. You cant start installation"))
					
				approved =  record.env['mail.activity'].search([
					('res_id', '=', record.id),
					('res_model', '=', record._name),
					('user_id', '=', record.sale_order_id.user_id.id),
					('activity_type_id', '=', self.env.ref('xingfloor_custom.xf_mail_activity_installation_approve').id)
				])

				if approved:
					raise ValidationError(_("The floor is uneven. You can only can start the task after salesperson approved."))
			else:
				pass			

		res = super(ProjectTask, self).action_timer_start()
		return res

	def action_request_continue_next_time(self):
		return {
			"type": "ir.actions.act_window",
			"name": "Request Continue Next Time",
			"res_model": "xf.request.continue.next.time.wizard",
			"view_mode": "form",
			"target": "new",
		}
	
	def action_approve_continue_next_time(self):
		for task in self:
			if task.project_task_type == 'installation':
				if not self.continue_next_time_request_date:
					raise ValidationError(_("Request Date is required!"))

				if self.is_postpone_date_red:
					raise ValidationError("The submitted postpone date exceeds the maximum daily installations. Please overwrite maximum daily installations before approve.")
				
				task.sudo().write({
					'state': "07_continue_next_time",
					'installation_date': self.continue_next_time_request_date,
				})
	
				requestor = self.continue_next_time_requestor
				summary = "Continue Next Time Request Accepted"
				note = f"Your continue next time request has been accepted."
				self.send_notification(requestor, summary, note)

				users = self.installer_ids + self.salesperson_id - self.continue_next_time_requestor
				summary = "Work Order Postponed"
				note = f"Work Order is postponed by {self.continue_next_time_requestor.name if self.continue_next_time_requestor else ''}. Reason: {self.continue_next_time_reason}"
				self.send_notification(users, summary, note)
	
				# material_line = []
				# len_full_used = 0
				# for material in task.xingfloor_project_task_materials_ids:
				# 	if material.quantity == material.used_qty:
				# 		len_full_used += 1

				# 	if material.quantity > material.used_qty:
				# 		remain_qty = material.quantity - material.used_qty
				# 		lines = {
				# 			'product_id': material.product_id.id,
				# 			'name': material.name,
				# 			'quantity': remain_qty,
				# 			'used_qty': remain_qty,
				# 			'is_self_collect': False,
				# 		}
				# 		material_line.append((0,0,lines))

				# 		material.write({'quantity': material.used_qty})

				# if len(task.xingfloor_project_task_materials_ids) == len_full_used:
				# 	raise ValidationError("You need to use mark as done for this installation")

				# if material_line:
				# 	monthyear = datetime.now().strftime("%y-%m")
				# 	name = task.name + '-1'
				# 	current_installation = self.search([('project_task_type','=','installation'),('sale_line_id','=',task.sale_line_id.id),('is_split_installation','=',True)],order='name desc', limit=1)
				# 	if current_installation:
				# 		last_name = current_installation.name.split('-')
				# 		last_number = last_name[-1]
				# 		new_number = int(last_number) + 1
				# 		name = task.parent_project_task_id.name + '-' + str(new_number)

				# 	if task.is_split_installation:
				# 		new_task = task.copy({'name': name, 'is_split_installation': True, 'parent_project_task_id': task.parent_project_task_id.id})	
				# 		new_task.write({'xingfloor_project_task_materials_ids': False})
				# 		new_task.write({'xingfloor_project_task_materials_ids': material_line})
				# 		task.write({'state': '1_done'})
				# 	else:
				# 		new_task = task.copy({'name': name, 'is_split_installation': True, 'parent_project_task_id': task.id})
				# 		new_task.write({'xingfloor_project_task_materials_ids': False})
				# 		new_task.write({'xingfloor_project_task_materials_ids': material_line})
				# 		task.write({'state': '1_done'})

				# users = task.sale_order_id.user_id | self.env['res.users'].search([('xf_user_type_ids.type', '=', 'admin')])
				# now = datetime.now().strftime("%d-%m-%Y")
				
				# summary = f"Installation Postponed (Continue Next Time)"
			
				# note = f"The installation has been postponed on {now}"
				# self.send_notification(users, summary, note)
				return {
					'type': 'ir.actions.act_window',
					'name': 'Xingfloor WO Continue Next Time Approval',
					'res_model': 'project.task',
					'view_mode': 'kanban,tree',
					'target': 'current',
					'domain': [('state', '=', '08_continue_next_time_requested')],
					'context': {'group_by': ['installation_date']},
				}
	
	def action_reject_continue_next_time(self):
		self.ensure_one()
		
		summary = "Continue Next Time Request Rejected"
		note = f"Your request to continue next time, has not been approved."
		self.send_notification(self.continue_next_time_requestor, summary, note)
		
		self.write({
			'continue_next_time_requestor': False,
			'continue_next_time_reason': False,
			'state': self.previous_state,
		})

		return {
			'type': 'ir.actions.act_window',
			'name': 'Xingfloor WO Continue Next Time Approval',
			'res_model': 'project.task',
			'view_mode': 'kanban,tree',
			'target': 'current',
			'flags': {'form': {'action_buttons': True, 'mode': 'readonly'}},
			'domain': [('state', '=', '08_continue_next_time_requested')],
			'context': {'group_by': ['installation_date']},
		}


	@api.depends('delivery_date')
	def _compute_driver_domain(self):
		for rec in self:
			rec.driver_domain = self.env['res.users'].sudo().get_available_users('driver', rec.delivery_date)
	
	@api.depends('installation_date')
	def _compute_installer_domain(self):
		for rec in self:
			rec.installer_domain = self.env['res.users'].sudo().get_available_users('installer', rec.installation_date)

	@api.depends('user_ids','sale_line_id')
	def add_domain_user_ids(self):
		for task in self:
			if task.sale_line_id:
				if self.sale_line_id.product_id.id == 376:
					driver_users = self.env['res.users'].search([('active','=',True),('xf_user_type_ids.type','=','driver'),('id','not in', self.user_ids.ids)])
					# for driver in driver_users:
					self.sudo().write({
						'user_ids_domain' : [(6,0,driver_users.ids)]
					})
				elif self.sale_line_id.product_id.id == 346:
					worker_users = self.env['res.users'].search([('active','=',True),('xf_user_type_ids.type','=','worker'),('id','not in', self.user_ids.ids)])
					# self.user_ids_domain = [(4,worker_users.ids)]
					# for worker in worker_users:
					self.sudo().write({
						'user_ids_domain' : [(6,0,worker_users.ids)]
					})
				else:
					all_users = self.env['res.users'].search([('active','=',True),('id','not in', self.user_ids.ids)])
					self.sudo().write({
						'user_ids_domain' : [(6,0,all_users.ids)]
					})
			else:
				all_users = self.env['res.users'].search([('active','=',True),('id','not in', self.user_ids.ids)])
				self.sudo().write({
					'user_ids_domain' : [(6,0,all_users.ids)]
				})

	def action_request_postpone(self):
		return {
			"type": "ir.actions.act_window",
			"name": "Request Postpone",
			"res_model": "xf.request.postpone.wizard",
			"view_mode": "form",
			"target": "new",
			"context": {
				"default_task_id": self.id,
			}
		}

	# keep in mind that action_postpone and action_approve_postpone include action_reject_postpone is totally unrelated
	def action_approve_postpone(self):
		if self.is_postpone_date_red:
			raise ValidationError("The submitted postpone date exceeds the maximum daily installations. Please overwrite maximum daily installations before approve.")
		self.write({'state': '05_postpone'})
		self.action_rejected_work_permit()
		postpone_request_date = self.postpone_request_date
		if postpone_request_date:
			self.write({'installation_date': postpone_request_date,})
		else:
			self.write({'installation_date': ''})

		requestor = self.postpone_requestor
		summary = "Postpone Request Accepted"
		note = f"Your postpone request has been accepted. Reason : {self.postpone_reason}"
		self.send_notification(requestor, summary, note)

		users = self.installer_ids + self.salesperson_id - self.postpone_requestor
		summary = "Work Order Postponed"
		note = f"Work Order is postponed by {self.postpone_requestor.name}. Reason: {self.postpone_reason}"
		self.send_notification(users, summary, note)
		
		return {
			'type': 'ir.actions.act_window',
			'name': 'Xingfloor WO Postpone Approval Overview',
			'res_model': 'project.task',
			'view_mode': 'kanban',
			'view_id': self.env.ref('industry_fsm.project_task_action_fsm_no_quick_create').id,
			'target': 'current',
			'context': {'group_by': ['installation_date']},
			'domain': [('state', '=', '06_postpone_requested')]
		}
			
	def action_reject_postpone(self):
		self.write({
			'state': self.previous_state,
			'postpone_request_date': '',
			'postpone_reason': '',
		})
		
		salesperson = self.salesperson_id
		summary = "Postpone Request Rejected"
		note = f"Your request to postpone, or that of your installer/driver, has not been approved. You may request a new one - {self.name}"
		self.send_notification(salesperson, summary, note)
		
		return {
			'type': 'ir.actions.act_window',
			'name': 'Xingfloor WO Postpone Approval Overview',
			'res_model': 'project.task',
			'view_mode': 'kanban',
			'view_id': self.env.ref('industry_fsm.project_task_action_fsm_no_quick_create').id,
			'target': 'current',
			'context': {'group_by': ['installation_date']},
			'domain': [('state', '=', '06_postpone_requested')]
		}
	  
	def action_send_instruction(self, instruction):
		for task in self:
			task.send_notification(task.installer_ids, "Instruction for Installer", "New Instruction Received! Please review and take action.")
			task.with_context(instruction=True).write({'description' : instruction, 'is_remarked': True})

	def action_reschedule(self):
		return {
			"type": "ir.actions.act_window",
			"name": 'Reschedule',
			"res_model": "xf.reschedule.reason.wizard",
			"view_mode": "form",
			"target": "new",
		}
	
	def _compute_show_reschedule_button(self):
		for record in self:
			roles = self.env.user.xf_user_type_ids.mapped('type')
			if record.sale_order_id and record.sale_order_id.state == 'draft' and any(role in self.env.company.xf_pre_confirm_user_type_ids.mapped('type') for role in roles):
				record.show_reschedule_button = True
			elif record.sale_order_id and record.sale_order_id.state == 'sale' and any(role in self.env.company.xf_post_confirm_user_type_ids.mapped('type') for role in roles):
				record.show_reschedule_button = True
			else:
				record.show_reschedule_button = False

	def action_reassign(self):
		return {
			"type": "ir.actions.act_window",
			"name": 'Reassign',
			"res_model": "xf.reassign.wizard",
			"view_mode": "form",
			"target": "new",
		}
	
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
	
	def action_view_installation_list(self):
		return {
			'type': 'ir.actions.act_window',
			'name': 'Installation',
			'res_model': 'xf.reschedule.from.task.wizard',
			'view_mode': 'form',
			'target': 'new',
		}
	
	def action_open_send_remark(self):		
		return {
			'type': 'ir.actions.act_window',
			'name': "Send Remark",
			'res_model': 'xf.send.project.task.remarks.wizard',
			'view_mode': 'form',
			'target': 'new',
		}
	
	def action_save_remark(self, remark_text):
		self.env['xf.project.task.remarks'].sudo().create({
			'task_id': self.id,
			'remark_text': remark_text,
			'user_id': self.env.user.id,
		})

	def _get_installer_values(self):
		"""
		Get the installer values for the task.
		"""
		self.ensure_one()

		installer_ids = self.xf_project_subtask_ids.mapped('user_ids')

		if not installer_ids:
			return {
				'xf_contractor_id': False,
				'installer_ids': False,
			}

		subcon_code_ids = installer_ids.mapped('subcon').mapped('code')

		if len(subcon_code_ids) > 1:
			xf_contractor_internal_and_external = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_contractor_internal_and_external')

			if not xf_contractor_internal_and_external:
				raise UserError("Please configure Contractor Internal and External in Settings")
			
			xf_contractor_internal_and_external = int(xf_contractor_internal_and_external)

			return {
				'xf_contractor_id': xf_contractor_internal_and_external,
				'installer_ids': installer_ids.ids,
			}
		else:
			if not installer_ids.mapped('subcon'):
				return {
					'xf_contractor_id': False,
					'installer_ids': False,
				}

			return {
				'xf_contractor_id': installer_ids.mapped('subcon')[0].id,
				'installer_ids': installer_ids.ids,
			}

	@api.depends('xf_project_subtask_ids.user_ids')
	def _compute_installer_ids(self):
		for record in self:
			values = record._get_installer_values()
			record.xf_contractor_id = values['xf_contractor_id']
			record.installer_ids = values['installer_ids']


	def action_done_bring_together(self):
		for record in self:
			sale_order_id = record.sale_order_id

			if sale_order_id.is_bring_together:
				order_line_to_done = sale_order_id.order_line.filtered(lambda l: l.is_bring_together)

				order_line_to_done.write({
					'is_bring_together': False,
					'bring_together_quantity': 0
				})

				order_line_to_done.xf_project_subtask_ids.write({
					'is_bring_together': False,
				})

				# Post message
				for order_line in order_line_to_done:
					sale_order_id.message_post(
						body=f"Done bring together {order_line.product_template_id.name}",
					)
				
	@api.onchange('is_postpone')
	def _onchange_parent_postpone(self):
		for line in self.xf_project_subtask_ids:
			line.is_postpone = self.is_postpone

	@api.onchange('xf_project_subtask_ids')
	def _onchange_child_postpone(self):
		if self.xf_project_subtask_ids:
			statuses = self.xf_project_subtask_ids.mapped('is_postpone')
			
			if all(statuses):
				self.is_postpone = True
			elif not any(statuses):
				self.is_postpone = False
			else:
				pass

	def _update_parent_postpone_status(self):
		for task in self:
			if not task.xf_project_subtask_ids:
				task.with_context(skip_sync=True).write({'is_postpone': False})
				continue

			statuses = task.xf_project_subtask_ids.mapped('is_postpone')
			target_status = None
			
			if all(statuses):
				target_status = True
			elif not any(statuses):
				target_status = False

			if target_status is not None and task.is_postpone != target_status:
				task.with_context(skip_sync=True).write({'is_postpone': target_status})

	# def action_print_work_order(self):
	#   	current_dir = os.path.dirname(__file__)
	#   	parent_dir = os.path.dirname(current_dir)
	#   	base_url = self.env['ir.config_parameter'].get_param('web.base.url')
	#   	attachment_obj = self.env['ir.attachment']
	#   	attachment_id = attachment_obj.browse(694)
	#   	download_url = '/web/content/' + str(attachment_id.id) + '?download=true'
	#   return {
	# 	"type": "ir.actions.act_url",
	# 	"url": str(base_url) + str(download_url),
	# 	"target": "new",
	#   }
	
	# def action_print_template_xlsx(self):
	# 	current_dir = os.path.dirname(__file__)
	# 	parent_dir = os.path.dirname(current_dir)
	# 	base_url = self.env['ir.config_parameter'].get_param('web.base.url')
	# 	attachment_obj = self.env['ir.attachment']
	# 	attachment_id = attachment_obj.browse(691)
	# 	download_url = '/web/content/' + str(attachment_id.id) + '?download=true'
	# 	return {
	# 	  "type": "ir.actions.act_url",
	# 	  "url": str(base_url) + str(download_url),
	# 	  "target": "new",
	# 	}
	
