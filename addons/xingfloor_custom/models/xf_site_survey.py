# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import UserError, ValidationError
from datetime import timedelta, datetime, time, timezone
from bs4 import BeautifulSoup
import re
import json
import pytz

class XfSiteSurvey(models.Model):
	_name = "xf.site.survey"
	_description = "Xingfloor Site Survey"
	_inherit = ["mail.thread", "mail.activity.mixin"]
	_order = "survey_date desc"

	name = fields.Char(string="Number", required=True, readonly=True, default="New")
	customer_id = fields.Many2one("res.partner", string="Customer", tracking=True)
	address = fields.Char(string="Address", tracking=True)
	contact = fields.Char(string="Contact", related="customer_id.phone", tracking=True)
	
	def _get_default_company(self):
		company = self.env['res.company'].sudo().search([('is_contractor','=',True)], limit=1)
		return company

	def _get_default_contractor(self):
		contractor_id = self.env['xf.contractor'].sudo().search([('is_default','=', True)], limit=1)
		return contractor_id

	xf_contractor_id = fields.Many2one('xf.contractor', string="Contractor", default=_get_default_contractor, tracking=True, domain=[('name', '!=', 'All')])
	contractor_id = fields.Many2one('res.company', string="Contractor (Company)", default=_get_default_company, tracking=True)
	salesperson_id = fields.Many2one(
		"res.users",
		string="Salesperson",
		tracking=True,
		default=lambda self: self.env.user.id,
	)
	sale_id = fields.Many2one("sale.order", string="SO Reference", tracking=True)
	survey_day = fields.Char('Survey Day', compute="_compute_survey_day", store=True, tracking=True)
	survey_date = fields.Datetime(string="Start Date & Time", tracking=True)
	survey_date_to = fields.Datetime(string="End Date & Time", tracking=False)
	date_time = fields.Datetime(string="Date & Time", tracking=True)
	so_reference = fields.Many2one("sale.order")
	
	def _get_default_surveyor(self):
		surveyor_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_surveyor_user_id'))

		if surveyor_id:
			return self.env['res.users'].sudo().browse(surveyor_id)

	surveyor_domain = fields.Many2many(
		"res.users", compute="_compute_surveyor_domain", string="Available Surveyor"
	)
	surveyor_id = fields.Many2one("res.users", string="Surveyor", tracking=True, default=lambda self: self._get_default_surveyor())
	installation_date = fields.Datetime(string="Installation Date", tracking=True)
	installation_date_to = fields.Datetime(string="Installation Date To", tracking=True)
	installation_day = fields.Char('Installation Day', compute="_compute_installation_day", store=True, tracking=True)
	padlock_no = fields.Char(string="Lock No.", tracking=True)
	remark = fields.Html(string="Remark")
	remark_text = fields.Text(compute="_compute_remark_text", store=True, tracking=True)
	state = fields.Selection(
		[
			("posted", "Posted"),
			("delayed", "Delayed"),
			("ongoing", "Today"),
			("completed", "Completed"),
			("cancelled", "Cancel"),
		],
		required=True, readonly=False, store=True, index=True, recursive=True, tracking=True,
		default="posted",
	)
	order_state = fields.Selection(related='sale_id.state', string="Sale Order State")
	is_cancelled = fields.Boolean("Is Cancelled")
	invoice_status = fields.Selection(
		[
			("no", "Nothing to Invoice"),
			("to invoice", "To Invoice"),
			("invoiced", "Fully Invoiced"),
			('upselling', 'Upselling Opportunity'),
		],
		compute="_compute_invoice_status",
		string="Invoice Status",	
	)
	jobsite_address = fields.Text("Jobsite Address", tracking=True)
	jobsite_address_id = fields.Many2one(
		"res.partner", tracking=True, string="List Jobsite Address"
	)
	delivery_address = fields.Text("Delivery Address", tracking=True)
	area_ids = fields.One2many(
		"xf.site.survey.area", "survey_id", string="Area", required=True
	)
	is_floor_uneven = fields.Boolean(tracking=True)
	house_type = fields.Selection(
		[("condo", "Condo"), ("hdb", "HDB"), ("commercial", "Commercial"), ("landed", "Landed"), ("cluster_housing", "Cluster Housing"), ("school", "School")],
		string="House Type",
		tracking=True,
	)
	dismantle_vinyl = fields.Boolean(string="Dismantle Vinyl", tracking=True)
	dismantle_skirting = fields.Boolean(string="Dismantle Skirting", tracking=True)
	protection_sheet = fields.Boolean(string="Protection Sheet", tracking=True)
	shifting_furniture = fields.Boolean(string="Shifting Furniture", tracking=True)
	clear_rubbish = fields.Boolean(string="Clear Rubbish", tracking=True)
	leveling = fields.Boolean(string="Leveling", tracking=True)
	bring_patty = fields.Boolean(string="Bring Patty", tracking=True)
	bring_hand_cutter = fields.Boolean(string="Bring Hand Cutter", tracking=True)
	floor_uneven = fields.Boolean(string="Floor Uneven", tracking=True)
	code_pvc_l_ = fields.Boolean(tracking=True)
	code_pvc_t_ = fields.Boolean(tracking=True)
	code_pvc_d_ = fields.Boolean(tracking=True)
	code_pvc_l = fields.Char(string="Code + PVC (L)", tracking=True)
	code_pvc_t = fields.Char(string="Code + PVC (T)", tracking=True)
	code_pvc_d = fields.Char(string="Code + PVC (D)", tracking=True)
	alum_1 = fields.Char(string="Code + Alum 1", tracking=True)
	alum_2 = fields.Char(string="Code + Alum 2", tracking=True)
	trim_door = fields.Char(string="Trim Door", tracking=True)
	edging = fields.Char(string="Edging", tracking=True)
	sale_id = fields.Many2one("sale.order", "Sale Order")
	so_reference = fields.Many2one("sale.order", "Sales")
	active = fields.Boolean("Active", default=True)
	show_reschedule_button = fields.Boolean("Show Reschedule Button", compute="_compute_show_reschedule_button")
	floor_plan_image_ids = fields.One2many('xf.image.gallery', 'site_survey_id', string="Floor Plan Images")
	metal_door = fields.Selection([
		("yes", "Yes"),
		("no", "No"),
	], string="Metal Door")
	platform_ids = fields.One2many("xf.site.survey.platform", "survey_id", string="Platform")
	led_concept = fields.Selection([
		("yes", "Yes"),
		("no", "No"),
	], string="LED Concept")
	estimate_total_plywood_needed = fields.Char(string="Estimate Total Plywood Needed (mm²)", tracking=True)
	is_partner_have_child = fields.Boolean('Is Partner Have Child', compute="_compute_is_partner_have_child", store=True)
	partners = fields.Many2many('res.partner', compute="_compute_partners")
	attention = fields.Char('Attention', tracking=True)
	sgeede_amazon_s3_object_ids = fields.Many2many('sgeede.amazon.object', string='S3 Objects', compute='_compute_sgeede_amazon_s3_object_ids')
	surveyor_remarks = fields.Text(string='Client Meeting Info', tracking=True)
	other_details = fields.Text(string='Attention & Phone Number', tracking=True)
	is_meeting = fields.Boolean('Meeting', tracking=True)
	is_default_customer = fields.Boolean(
        compute='_compute_is_default_customer', 
        search='_search_is_default_customer'
    )
	is_request_datetime = fields.Boolean('Request Datetime', tracking=True, copy=False)
	duration = fields.Selection([
		("1", "1 Hour"),
		("2", "2 Hours"),
		("3", "3 Hours"),
		("4", "4 Hours"),
		("5", "5 Hours"),
	], string="Duration", default="1")
	is_grinder_machine = fields.Boolean('Grinder Machine', tracking=True)
	is_dismantle_carpentry = fields.Boolean('Dismantle Carpentry', tracking=True)
	is_hand_cutter = fields.Boolean('Hand Cutter', tracking=True)
	# phone_attention = fields.Char('Phone Attention', related="customer_id.phone", tracking=True)
	
	def _compute_sgeede_amazon_s3_object_ids(self):
		for survey in self:
			survey.sgeede_amazon_s3_object_ids = self.env['sgeede.amazon.object'].get_all_objects_by_model_and_id('xf.site.survey', survey.id , isDict=False)

	@api.depends('salesperson_id')
	def _compute_partners(self):
		for rec in self:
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
					partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.id + supervisor_contacts))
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
			
			rec.partners = partners




	
	@api.depends('customer_id','customer_id.child_ids')
	def _compute_is_partner_have_child(self):
		for order in self:
			if order.customer_id:
				if order.customer_id.child_ids:
					order.is_partner_have_child = True
				else:
					order.is_partner_have_child = False
			else:
				order.is_partner_have_child = False

	@api.model
	def _search(self, domain, offset=0, limit=None, order=None, access_rights_uid=None):
		context = dict(self._context or {})
		current_user = self.env.user

		return super()._search(domain, offset, limit, order, access_rights_uid)

	def action_search_more_partner(self):
		# Ambil setting dari parameter
		param = self.env['ir.config_parameter'].sudo()
		raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
		restrict_to_own = raw_value.lower() in ['true', '1']

		user = self.env.user
		user_roles = user.xf_user_type_ids.mapped('type')

		if not self.is_partner_have_child:
			parent = self.customer_id.parent_id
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
					# Filter child partners dengan salesperson sama user dan approval state
					childs = parent.mapped('child_ids').filtered(lambda c: (user.id in c.salesperson_ids.ids) and (c.approval_state in ['approved', False]))
			else:
				# Semua child kecuali parent itu sendiri dan dengan approval state yang sesuai
				childs = parent.mapped('child_ids').filtered(lambda c: (c.id != parent.id) and (c.approval_state in ['approved', False]))
			# raise ValidationError("Sorry, this customer does not have any other contact persons.")
		else:
			if restrict_to_own and 'salesperson' in user_roles:
				if 'assistant' in user_roles and user.supervisor_ids:
					spv_id = user.supervisor_ids.mapped('id')
					spv_childs = self.env['res.partner'].sudo().search([
						('id', 'child_of', self.customer_id.id),
						('salesperson_ids', 'in', spv_id),
						('approval_state', 'in', ['approved', False])
					])
					childs = self.env['res.partner'].sudo().search([
						('id', 'child_of', self.customer_id.id),
						('salesperson_ids', 'in', self.env.user.id),
						('approval_state', 'in', ['approved', False])
					])
					childs += spv_childs

				else:
					# Filter child partners dengan salesperson sama user dan approval state
					childs = self.customer_id.mapped('child_ids').filtered(lambda c: (user.id in c.salesperson_ids.ids) and (c.approval_state in ['approved', False]))
			else:
				# Semua child kecuali parent itu sendiri dan dengan approval state yang sesuai
				childs = self.customer_id.mapped('child_ids').filtered(lambda c: (c.id != self.customer_id.id) and (c.approval_state in ['approved', False]))

		xf_select_partnerline_wiz_ids = []
		for child in childs:
			values = {
				'partner_id': child.id,
				'phone': child.phone,
				'email': child.email,
				'company_id': child.company_id.id if child.company_id else False,
				'salesperson_ids': child.salesperson_ids,
				'parent_id': child.parent_id.id if child.parent_id else False,
				'survey_id': self.id,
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



	def action_view_installation_list(self):
		return {
			"type": "ir.actions.act_window",
			'name': 'Installation',
			"res_model": "xf.sales.order.installation.wizard",
			"context": {'form_view_ref': 'xingfloor_custom.view_sales_order_installation_wizard_form'},
			"view_mode": "form",
			"target": "new",
		}

	# @api.onchange("customer_id", "salesperson_id")
	# def _onchange_sale_id_domain(self):
	# 	self.sale_id = False

	def _compute_invoice_status(self):
		for record in self:
			if record.sale_id:
				record.invoice_status = record.sale_id.invoice_status
			else:
				record.invoice_status = 'no'
	
	@api.onchange('customer_id')
	def _onchange_customer_id(self):
	
		if self.customer_id:
			self.attention = self.customer_id.name

	@api.onchange('is_floor_uneven')
	def onchange_is_floor_uneven(self):
		if self.area_ids:
			self.area_ids.write({ 'is_floor_uneven':  self.is_floor_uneven })
	   
	@api.model
	def create(self, vals):
		if vals.get('survey_date') and vals.get('surveyor_id'):
			self._validate_survey_limit(vals.get('survey_date'), vals.get('surveyor_id'), exclude_id=None)
		
		sequence = self.env["ir.sequence"].sudo().search([('code', '=', 'xf.site.survey'),('company_id','=',self.env.company.id)], limit=1)

		survey_date = datetime.now()
		year = survey_date.strftime('%Y')
		month = survey_date.strftime('%m')
  
		if sequence:
			prefix = sequence.prefix or ''
			# suffix = sequence.suffix or ''
			padding = sequence.padding or 0
			last_survey = self.env['xf.site.survey'].sudo().search([('name', 'like', f"{prefix}%"), ('name', 'like', f"%{month}/{year}")], order='name desc', limit=1)
			number = sequence.number_next_actual
   
			if last_survey and prefix in last_survey.name and not number:
				last_number = last_survey.name.replace(prefix, '').replace(f"/{month}/{year}", '')
				if last_number.isdigit():
					number = int(last_number) + sequence.number_increment

			while True:
				next_number = f"{prefix}{str(number).zfill(padding)}/{month}/{year}"
				if not self.env['xf.site.survey'].sudo().search([('name', '=', next_number)]):
					vals['name'] = next_number
					sequence.number_next_actual = number + sequence.number_increment
					break
				number += sequence.number_increment

		if vals.get("survey_date"):
			formatted_date_time = fields.Datetime.from_string(vals["survey_date"])
			vals["survey_date"] = formatted_date_time.replace(second=0)

		if vals.get("installation_date"):
			formatted_date_time = fields.Datetime.from_string(vals["installation_date"])
			vals["installation_date"] = formatted_date_time.replace(minute=0, second=0)

		if not vals.get("jobsite_address") and vals.get("customer_id"):
			customer = self.env["res.partner"].search(
				[("id", "=", vals.get("customer_id"))], limit=1
			)
			vals["jobsite_address"] = customer.jobsite_address

		if not len(vals.get('area_ids', [])):
			vals['is_floor_uneven'] = False

		res = super(XfSiteSurvey, self).create(vals)
  
		for survey in res:
			if survey.surveyor_id:
				res.send_notification(survey.surveyor_id, "Assign Surveyor", "You have been assigned to this survey")
			if survey.survey_date:
				survey._action_update_site_survey_state()

		return res

	def _validate_floor_plan(self):
		is_mandatory_floor_plan = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_is_mandatory_floor_plan')

		if is_mandatory_floor_plan and not self.floor_plan_image_ids:
			raise ValidationError("Floor Plan is mandatory.")

	def action_create_sale_order_id(self):
		default_cust_param = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.default_site_survey_customer_id')

		for data in self:
			if default_cust_param and str(data.customer_id.id) == default_cust_param:
				raise UserError(f"Cannot create Sale Order for the default customer: {data.customer_id.name}. "
							"Please update the customer to a real client before proceeding.")

			data._validate_floor_plan()

			area_ids = []
			sale = self.env["sale.order"].create(
				{
					"partner_id": data.customer_id.id,
					"partner_invoice_id": data.customer_id.id,
					"partner_shipping_id": data.customer_id.id,
					"user_id": data.salesperson_id.id,
					"xf_contractor_id": data.xf_contractor_id.id,
					"is_floor_uneven": data.is_floor_uneven,
					"surveyor_id": data.surveyor_id.id,
					"installation_date": data.installation_date,
					"jobsite_address": data.jobsite_address,
					"delivery_address": data.delivery_address,
					"survey_id": data.id,
					"house_type": data.house_type,
					"padlock_no": data.padlock_no,
					"dismantle_vinyl": data.dismantle_vinyl,
					"dismantle_skirting": data.dismantle_skirting,
					"shifting_furniture": data.shifting_furniture,
					"bring_hand_cutter": data.bring_hand_cutter,
					"bring_patty": data.bring_patty,
					"leveling": data.leveling,
					"code_pvc_l_": data.code_pvc_l,
					"code_pvc_t_": data.code_pvc_t,
					"code_pvc_d_": data.code_pvc_d,
					"alum_1": data.alum_1,
					"alum_2": data.alum_2,
					"edging": data.edging,
					"trim_door": data.trim_door,
					"survey_date": data.survey_date,
					"led_concept": data.led_concept,
					"attention": data.customer_id.name,
					"estimate_total_plywood_needed": data.estimate_total_plywood_needed
				}
			)
			if data.padlock_no:
				message = f"Padlock No: {data.padlock_no} added from site survey {data.name}"
				sale.message_post(body=message)
			self.env.cr.execute(f"UPDATE xf_image_gallery SET sale_order_id = {sale.id} WHERE site_survey_id = {data.id}")

			for line in data.area_ids:
				lines = {
					"area_id": line.area_id.id,
					"area_name": line.area_name,
					"floor_type_id": line.floor_type_id.id,
					"floor_condition_id": line.floor_condition_id.id,
					"color_code_id": line.color_code_id.id,
					"floor_length": line.floor_length,
					"floor_width": line.floor_width,
					"skirting_id": line.skirting_id.id,
					"sale_id": sale.id,
				}
				area_ids.append((0, 0, lines))
			sale.write({"area_ids": area_ids})

			data.platform_ids.write({"sale_id": sale.id})
			
			data.write({"sale_id": sale.id})
		return True

	def write(self, vals):
		if 'survey_date' in vals or 'surveyor_id' in vals:
			for survey in self:
				check_surveyor_id = vals.get('surveyor_id', survey.surveyor_id.id)
				old_surveyor_id = survey.surveyor_id.id
				
				raw_check_date = vals.get('survey_date', survey.survey_date)
				
				new_date_obj = fields.Date.to_date(vals.get('survey_date')) if vals.get('survey_date') else (survey.survey_date.date() if survey.survey_date else False)
				old_date_obj = survey.survey_date.date() if survey.survey_date else False
				
				if (new_date_obj != old_date_obj) or (check_surveyor_id != old_surveyor_id):
					survey._validate_survey_limit(raw_check_date, check_surveyor_id, exclude_id=survey.id)

		"""
		- Update jobsite address in sale order
		- Sale Order also able to update Site Survey jobsite address
		"""
		if 'jobsite_address' in vals and not self.env.context.get('skip_so_update'):
			self.env['sale.order'].search([('survey_id', '=', self.id)]).with_context(skip_site_survey_update=True).write({
				'jobsite_address': vals['jobsite_address']
			})

		for survey in self:
			padlock = vals.get('padlock_no', survey.padlock_no)
			start_date = vals.get('survey_date', survey.survey_date)

			if not self.env.context.get('skip_survey_validation') and (not padlock or not start_date):
				raise ValidationError("Lock No and Survey Date is mandatory.")

			user_type = self.env.user.xf_user_type_ids.mapped('type')
			if user_type and 'salesperson' in user_type or 'admin' in user_type or self.env.user.id == survey.surveyor_id.id:
				pass
			else:
				raise ValidationError(_(f"You are not allowed to edit {survey.name}. Only the admin, salesperson or the survey owner can make edits."))
			
			old_surveyor = survey.surveyor_id
			
			if not vals.get('area_ids') and vals.get('is_floor_uneven') == True:
				vals['is_floor_uneven'] = True

			if vals.get('padlock_no') and survey.sale_id:
				# self.sale_id.with_context(sync_padlock=True).write({'padlock_no': vals.get('padlock_no')})
				self.env.cr.execute("""
					UPDATE sale_order SET padlock_no = %s WHERE id = %s
				""", (vals.get('padlock_no'), survey.sale_id.id))
				old = survey.padlock_no
				new = vals.get('padlock_no')
				message = f"Padlock No change from {old} to {new}"
				survey.sale_id.message_post(body=message)
				
	
		res = super(XfSiteSurvey, self).write(vals)


		for survey in self:
			if (
				vals.get("contractor_id")
				and survey.sale_id
				and survey.sale_id.xf_contractor_id.id != vals.get("xf_contractor_id")
			):
				survey.sale_id.xf_contractor_id = vals.get("xf_contractor_id")

			if (
				vals.get("salesperson_id")
				and survey.sale_id
				and survey.sale_id.user_id.id != vals.get("salesperson_id")
			):
				survey.sale_id.user_id = vals.get("salesperson_id")
	
			if (vals.get('attention') and survey.sale_id and survey.sale_id.attention != vals.get('attention')):
				survey.sale_id.attention = vals.get("attention")

			if (vals.get('survey_date')):
				self.check_employee_leave(self.surveyor_id, vals.get('survey_date'),None)
				self.env.context = dict(self.env.context, skip_notif=True)
				sale = survey.sale_id

				if sale:
					if sale.survey_date != vals.get('survey_date') and vals.get('survey_date'):
						sale.survey_date = vals.get('survey_date')

					if self.env.context.get("reschedule_reason"):
						user_ids = self.salesperson_id | self.surveyor_id
						summary = "Reschedule Survey Date"
						
						note = f"Survey date has been rescheduled to {vals.get('survey_date') or self.survey_date}. Reason : {self.env.context.get('reschedule_reason')}"        
						self.send_notification(user_ids, summary, note)
			else:
				pass

			if vals.get("installation_date"):
				if survey.sale_id and survey.sale_id.installation_date != vals.get("installation_date"):
					survey.sale_id.installation_date = vals.get("installation_date")
			else:
				pass

			if vals.get("surveyor_id") and old_surveyor.id != vals.get('surveyor_id'):
				if survey.sale_id and survey.sale_id.surveyor_id.id != vals.get("surveyor_id"):
					survey.sale_id.surveyor_id = vals.get("surveyor_id")
				summary = "Reassign Surveyor"
					
				note = f"You have been replaced with {survey.surveyor_id.name} as the surveyor for this survey."
				survey.send_notification(old_surveyor, summary, note)
					
				note = "You have been assigned as the surveyor for this survey."
				survey.send_notification(survey.surveyor_id, summary, note)
					
				note = f"Surveyor changed from {old_surveyor.name if old_surveyor else 'None'} to {survey.surveyor_id.name}."
				survey.send_notification(survey.salesperson_id, summary, note)
			else:
				pass

			if not len(survey.area_ids) and survey.is_floor_uneven:
				vals['is_floor_uneven'] = True

			if len(survey.area_ids):
				have_floor_uneven = survey.area_ids.filtered(lambda x: x.is_floor_uneven)
				if have_floor_uneven:
					vals['is_floor_uneven'] = True
				
			if vals.get('remark'):
				if self.env.context.get('instruction'):
					self.send_notification(self.surveyor_id, "Instruction for Surveyor", "New Instruction Received! Please review and take action.")
				
			survey.send_installation_approver()

			if vals.get('survey_date'):
				survey._action_update_site_survey_state()

			# context = self.env.context
			
			# if 'is_floor_uneven' in vals and not context.get('skip_sale_order_update_floor_uneven'):
			# 	if survey.sale_id:
			# 		survey.sale_id.with_context(skip_site_survey_update_floor_uneven=True).write({
			# 			'is_floor_uneven': vals.get('is_floor_uneven')
			# 		})
		return res

	@api.depends("survey_date")
	def _compute_surveyor_domain(self):
		for rec in self:
			available_users = self.env['res.users'].with_context(surveyor=True).sudo().get_available_users(['surveyor', 'salesperson'] ,rec.survey_date , None)
			default_surveyor_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_surveyor_user_id')
			default_surveyor_id = int(default_surveyor_id) if default_surveyor_id else False

			if not isinstance(available_users, models.BaseModel):
				available_users = self.env['res.users'].browse(available_users)

			if default_surveyor_id:
				default_user = self.env['res.users'].browse(default_surveyor_id)
				users = available_users | default_user
				rec.surveyor_domain = users
			else:
				users = available_users
				rec.surveyor_domain = users
			# rec.surveyor_domain = [user_id for user_id in available_users if user_id in [self.env.user.id, default_surveyor_id]]

	@api.depends('survey_date')
	def _compute_survey_day(self):
		for record in self:
			if record.survey_date:
				record.survey_day = record.survey_date.strftime('%A')
			else:
				record.survey_day = False
	
	@api.depends('installation_date')
	def _compute_installation_day(self):
		for record in self:
			if record.installation_date:
				record.installation_day = record.installation_date.strftime('%A')
			else:
				record.installation_day = False

	def action_open_site_survey(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if 'admin' in user_type or self.env.user.has_group("xingfloor_custom.xf_group_cost_view_so_line"):
			return {
				"name": "Site Survey",
				"type": "ir.actions.act_window",
				"view_mode": "tree,form",
				"domain": [],
				"res_model": "xf.site.survey",
				"context": {
					"form_view_ref": "xingfloor_custom.xf_view_site_survey_form",
					"tree_view_ref": "xingfloor_custom.xf_view_site_survey_tree",
				},
				"target": "current",
			}
		else:
			return {
				"name": "Site Survey",
				"type": "ir.actions.act_window",
				"view_mode": "tree,form",
				"domain": ['|', ('salesperson_id','=',self.env.user.id), ('surveyor_id', '=', self.env.user.id)],
				"res_model": "xf.site.survey",
				"context": {
					"form_view_ref": "xingfloor_custom.xf_view_site_survey_form",
					"tree_view_ref": "xingfloor_custom.xf_view_site_survey_tree",
				},
				"target": "current",
			}

	# def get_available_users(self, new_date, new_date_to=False):
	#     new_date_to = new_date_to or new_date
		
	#     leave_ids = self.env["hr.leave"].search(
	#         [
	#             ("state", "=", "validate"),
	#             "|",
	#             "&",
	#             ("date_from", "<=", new_date_to),
	#             ("date_from", ">=", new_date),
	#             "&",
	#             ("date_to", ">=", new_date),
	#             ("date_to", "<=", new_date_to),
	#         ],
	#         limit=1,
	#     )

	#     user_ids = self.env["res.users"].search(
	#         [("xf_user_type_ids.type", "in", ["surveyor", "salesperson"])]
	#     )

	#     users = user_ids.filtered(
	#         lambda user: not leave_ids.filtered(
	#             lambda leave: leave.employee_id.user_id.id == user.id
	#         )
	#     )
	#     return users.ids

	def check_employee_leave(self, users, date_time, date_time_to=False):
		
		date_time_to = date_time_to or date_time
		 
		if users:
			for user in users:
				leave_id = self.env["hr.leave"].search(
					[
						("employee_id.user_id", "=", user.id),
						("state", "=", "validate"),
						"|",
						"&",
						("date_from", "<=", date_time_to),
						("date_from", ">=", date_time),
						"&",
						("date_to", ">=", date_time),
						("date_to", "<=", date_time_to),
					], limit=1,
				)

				if leave_id:
					date_from = leave_id.date_from.strftime("%d-%m-%Y")
					date_to = leave_id.date_to.strftime("%d-%m-%Y")
					message = f"The {leave_id.employee_id.user_id.name} is on leave {'on ' + date_from if (date_from == date_to) else ' from ' + date_from + ' to ' + date_to}."
					raise ValidationError(message)
		else:
			pass

	def copy(self, default=None):
		default = dict(default or {})

		default.update(
			{
				"sale_id": False,
				"is_cancelled": False,
			}
		)

		return super(XfSiteSurvey, self).copy(default=default)

	def unlink(self):
		for record in self:
			if (
				"admin" not in self.env.user.xf_user_type_ids.mapped('type')
				and self.env.user.id != record.surveyor_id.id
			):
				raise UserError(
					_(
						f"You are not allowed to delete {record.name}. Only the admin or the survey owner can delete it."
					)
				)       
		
		return super(XfSiteSurvey, self).unlink()
	
	def action_cancel(self):
		return {
			"type": "ir.actions.act_window",
			"name": "Cancel Survey",
			"res_model": "xf.cancel.survey.wizard",
			"view_mode": "form",
			"target": "new",
		}

	def _compute_show_reschedule_button(self):
		for record in self:
			if record.sale_id:
				record.show_reschedule_button = record.sale_id.show_reschedule_button
			else:
				record.show_reschedule_button = False
	
	@api.depends('remark')
	def _compute_remark_text(self):
		for record in self:
			if record.remark:
				soup = BeautifulSoup(record.remark, "html.parser")
				record.remark_text = soup.get_text(separator=" ", strip=True)
			else:
				record.remark_text = ""
				
	def linked_sale_order_id(self):
		return {
			"type": "ir.actions.act_window",
			"name": "Sale Order",
			"res_model": "sale.order",
			"view_mode": "form",
			"res_id": self.sale_id.id,
			"target": "current",
		}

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

	def action_cancel_site_survey(self, reason_label):
		for rec in self:
			rec.is_cancelled = True
			rec.state = 'cancelled'

			if rec.salesperson_id:
				summary = "Survey Cancelled"
				message = f"Site Survey {rec.name} has been cancelled. Reason: {reason_label}"
				self.send_notification(rec.salesperson_id, summary, message)
				
	def send_installation_approver(self):
		if self.sale_id and self.sale_id.tasks_ids:
			task_ids = self.sale_id.tasks_ids.ids
			activity_model = self.env['mail.activity'].sudo()
			activity_type_id = self.env.ref('xingfloor_custom.xf_mail_activity_installation_approve').id
			res_model_id = self.env['ir.model']._get_id('project.task')  # Ambil ID model project.task

			existing_activities = activity_model.search([
				('res_model', '=', 'project.task'),
				('res_id', 'in', task_ids),
				('activity_type_id', '=', activity_type_id)
			])
			
			existing_task_ids = existing_activities.mapped('res_id')

			if self.is_floor_uneven:
				new_tasks = self.sale_id.tasks_ids.filtered(lambda t: t.id not in existing_task_ids and t.is_approved == 'draft')
				for task in new_tasks:
					activity_model.create({
						'res_model_id': res_model_id,
						'res_id': task.id,
						'activity_type_id': activity_type_id,
						'summary': "Installation Approval",
						'note': f"{task.name}. The floor is uneven. Need approval from Salesperson - {self.salesperson_id.name}",
						'user_id': self.salesperson_id.id,
					})
					
					task.sudo().write({ 'is_approved': 'to_approve' })
			else:
				existing_activities.unlink()
				tasks = self.sale_id.tasks_ids.filtered(lambda t: t.id not in existing_task_ids and t.is_approved == 'to_approve')
				tasks.sudo().write({ 'is_approved': 'draft' })
				
	def action_send_instruction(self, instruction):
		self.with_context(instruction=True).write({'remark' : instruction})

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

	def _xf_survey_timezone(self):
		self.ensure_one()
		return (
			self.surveyor_id.tz
			or self.salesperson_id.tz
			or self.env.company.partner_id.tz
			or 'Asia/Singapore'
		)

	def _xf_local_date_from_utc_datetime(self, dt_value, tz_name):
		"""Calendar date in tz_name; Odoo Datetime fields store naive UTC."""
		if not dt_value:
			return None
		tz = pytz.timezone(tz_name)
		utc_dt = pytz.utc.localize(fields.Datetime.to_datetime(dt_value))
		return utc_dt.astimezone(tz).date()

	def _xf_today_local_date(self, tz_name):
		tz = pytz.timezone(tz_name)
		now_utc = datetime.now(timezone.utc)
		return now_utc.astimezone(tz).date()

	def _action_update_site_survey_state(self):
		"""
			- Check if the survey is posted and the survey date is today set state to ongoing
			- Check if the survey is ongoing and the survey date is in the past set state to delayed
		"""

		for survey in self:
			if survey.state == 'completed':
				continue
			if not survey.survey_date:
				continue

			tz_name = survey._xf_survey_timezone()
			today_date = survey._xf_today_local_date(tz_name)
			survey_date = survey._xf_local_date_from_utc_datetime(survey.survey_date, tz_name)

			if survey_date == today_date and survey.state != 'ongoing':
				survey.with_user(survey.surveyor_id.id).with_context(skip_survey_validation=True).state = 'ongoing'
			elif survey_date < today_date and survey.state != 'delayed':
				survey.with_user(survey.surveyor_id.id).with_context(skip_survey_validation=True).state = 'delayed'
			elif survey_date > today_date and survey.state != 'posted':
				survey.with_user(survey.surveyor_id.id).with_context(skip_survey_validation=True).state = 'posted'

	def action_check_state_by_date(self):
		self.env['xf.site.survey'].search([
			('state', 'in', ['posted', 'ongoing', 'delayed']),
			('survey_date', '!=', False),
		])._action_update_site_survey_state()

	def _validate_survey_limit(self, target_date_input, surveyor_id_input, exclude_id=None):
		if not target_date_input or not surveyor_id_input:
			return

		if isinstance(surveyor_id_input, (list, tuple)):
			surveyor_id_input = surveyor_id_input[0]

		surveyor = self.env['res.users'].browse(int(surveyor_id_input))
		roles = surveyor.xf_user_type_ids.mapped('type')
		if not roles or len(roles) != 1 or roles[0] != 'surveyor':
			return

		user_tz_string = self.env.user.tz or 'Asia/Singapore' 
		user_tz = pytz.timezone(user_tz_string)
		
		if isinstance(target_date_input, str):
			utc_dt_naive = fields.Datetime.from_string(target_date_input)
		elif isinstance(target_date_input, datetime):
			utc_dt_naive = target_date_input
		else:
			utc_dt_naive = datetime.combine(target_date_input, time.min)

		utc_dt = pytz.utc.localize(utc_dt_naive)
		user_local_dt = utc_dt.astimezone(user_tz)
		target_date_local = user_local_dt.date() 

		default_max = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_site_survey', default=0))
		limit = default_max 
		if limit == 0:
			return

		local_start = user_tz.localize(datetime.combine(target_date_local, time.min))
		local_end = user_tz.localize(datetime.combine(target_date_local, time.max))
		
		start_of_day_utc = local_start.astimezone(pytz.UTC).replace(tzinfo=None)
		end_of_day_utc = local_end.astimezone(pytz.UTC).replace(tzinfo=None)

		potential_surveyors = self.env['res.users'].sudo().search([('xf_user_type_ids.type', '=', 'surveyor')])
		pure_surveyor_ids = [u.id for u in potential_surveyors if len(u.xf_user_type_ids) == 1]

		domain = [
			('survey_date', '>=', start_of_day_utc),
			('survey_date', '<=', end_of_day_utc),
			('state', '!=', 'cancel'),
			('surveyor_id', 'in', pure_surveyor_ids)
		]
		if exclude_id:
			domain.append(('id', '!=', exclude_id))

		current_count = self.env['xf.site.survey'].sudo().search_count(domain)

		if current_count >= limit:
			raise ValidationError(f"The Survey date ({target_date_local.strftime('%d/%m/%Y')}) exceeds the maximum daily limit for Surveyor ({limit}). Please select another date.")
		
	def _compute_is_default_customer(self):
		default_customer_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.default_site_survey_customer_id')
		for record in self:
			record.is_default_customer = str(record.customer_id.id) == default_customer_id

	def _search_is_default_customer(self, operator, value):
		default_customer_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.default_site_survey_customer_id')
		if default_customer_id:
			return [('customer_id', '=', int(default_customer_id))]
		return []

	@api.constrains('survey_date', 'duration', 'surveyor_id', 'is_request_datetime')
	def _check_survey_schedule_overlap(self):
		for record in self:
			if record.is_request_datetime and not record.duration:
				raise ValidationError(_("Duration is required if Request Datetime is checked."))

			if record.is_request_datetime and record.survey_date and record.surveyor_id and record.duration:
				
				duration_hours = int(record.duration)
				
				current_start = record.survey_date
				current_end = current_start + timedelta(hours=duration_hours)

				start_limit = current_start - timedelta(days=1)
				end_limit = current_start + timedelta(days=1)

				domain = [
					('id', '!=', record.id),
					('surveyor_id', '=', record.surveyor_id.id),
					('is_request_datetime', '=', True),
					('survey_date', '>=', start_limit),
					('survey_date', '<=', end_limit),
					('duration', '!=', False)
				]

				existing_surveys = self.search(domain)

				for existing in existing_surveys:
					existing_start = existing.survey_date
					existing_duration_hours = int(existing.duration)
					existing_end = existing_start + timedelta(hours=existing_duration_hours)

					if current_start < existing_end and current_end > existing_start:
                        
						user_tz = pytz.timezone(self.env.user.tz or 'UTC')
						
						local_start = pytz.utc.localize(existing_start).astimezone(user_tz)
						local_end = pytz.utc.localize(existing_end).astimezone(user_tz)

						display_start = local_start.strftime('%d %b %Y %H:%M')
						display_end = local_end.strftime('%d %b %Y %H:%M')
						
						raise ValidationError(_(
                            "Schedule conflict! Surveyor %(surveyor)s is already booked.\n\n"
                            "Occupied Period:\n"
                            "From: %(start)s - %(end)s" % 
							{
                                'surveyor': record.surveyor_id.name,
                                'start': display_start,
                                'end': display_end
                            }
                        ))

class XfSiteSurveyArea(models.Model):
	_name = "xf.site.survey.area"
	_inherit = ["mail.thread", "mail.activity.mixin"]
	_description = "Xingfloor Site Survey Area"
	_inherit = ['mail.thread', 'mail.activity.mixin']

	name = fields.Char(string="Name")
	floor_type_id = fields.Many2one("xf.floor.type", string="Floor Type", tracking=True)
	floor_condition_id = fields.Many2one("xf.floor.condition", "Floor/Wall's Condition", tracking=True)
	color_code_id = fields.Many2one("xf.color.code", string="Color Code", tracking=True)
	area_id = fields.Many2one("xf.area.master", string="Area", tracking=True)
	area_name = fields.Char(string="Area Name")
	skirting_id = fields.Many2one("xf.skirting.type", string="Skirting Type", tracking=True)
	survey_id = fields.Many2one("xf.site.survey", "Site Survey", tracking=True)
	order_id = fields.Many2one("sale.order", "Sale Order", tracking=True)
	floor_length_id = fields.Many2one("xf.floor.length", tracking=True)
	floor_width_id = fields.Many2one("xf.floor.width", tracking=True)
	floor_length = fields.Char(string="Length (ft)", tracking=True)
	floor_width = fields.Char(string="Width (ft)", tracking=True)
	floor_height = fields.Char(string="Height (ft)", tracking=True)
	floor_total = fields.Char(string="Total (ft)", tracking=True)
	dismantle_vinyl = fields.Char(string="Dismantle Vinyl", tracking=True)
	dismantle_skirting = fields.Char(string="Dismantle Skirting", tracking=True)
	protection_sheet = fields.Char(string="Protection Sheet", tracking=True)
	shifting_furniture = fields.Char(string="Shifting Furniture", tracking=True)
	clear_rubbish = fields.Char(string="Clear Rubbish", tracking=True)
	leveling = fields.Char(string="Leveling", tracking=True)
	is_floor_uneven = fields.Boolean(string="Floor Uneven", tracking=True)
	summary = fields.Text("Summary", default="", tracking=True)
	sale_id = fields.Many2one("sale.order", "Orders", tracking=True)
	xf_site_survey_area_item_ids = fields.One2many('xf.site.survey.area.item', 'xf_site_survey_area_id')
	product_category = fields.Char(string="Product Category", tracking=True)
	product_category_id = fields.Many2one("product.category","Product Category", tracking=True)

	# def _validate_area_type(self, vals=None):
	#     other_area_name_required_error = "Area Name is required for area type 'Other'."
	#     if vals:
	#         area_id = vals.get("area_id") or self.area_id.id

	#         area = self.env["xf.area.master"].browse(area_id)
	#         if area and area.area_type == "other" and not vals.get("area_name"):
	#             raise ValidationError(other_area_name_required_error)
	#     else:
	#         for record in self:
	#             if record.area_id and record.area_id.area_type == "other" and not record.area_name:
	#                 raise ValidationError(other_area_name_required_error)

	@api.model
	def create(self, vals):
		# self._validate_area_type(vals)
		res = super(XfSiteSurveyArea, self).create(vals)
		for record in res:
			if record.survey_id:
				record.survey_id.is_floor_uneven = any(area.is_floor_uneven == True for area in record.survey_id.area_ids)
		return res
	
	@api.model
	def write(self, vals):
		# self._validate_area_type(vals)

		res = super(XfSiteSurveyArea, self).write(vals)
		for record in self:
			if record.survey_id:
				record.survey_id.is_floor_uneven = any(area.is_floor_uneven == True for area in record.survey_id.area_ids)

		return res
	
	def action_open_measurement_item_form(self):
		action = self.env.ref('xingfloor_custom.action_xf_measurement_item_form').sudo().read()[0]
		action['res_id'] = self.id
		return action
		
	
class XfSiteSurveyAreaItem(models.Model):
	_name = "xf.site.survey.area.item"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = 'Xingfloor Site Survey Area Master'

	xf_site_survey_area_id = fields.Many2one('xf.site.survey.area', 'Site Survey Area')
	measurement = fields.Char('Measurement')
			
class XfAreaMaster(models.Model):
	_name = "xf.area.master"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Area Master"

	name = fields.Char(string="Area Name", required=True)
	icon = fields.Binary('Image')
	area_type = fields.Selection(
		[
			("room", "Room"),
			("platform", "Platform"),
			("other", "Other"),
		],
		string="Area Type",
		required=True,
		tracking=True,
		default="room",
	)
	active = fields.Boolean("Active", default=True)


	def unlink(self):
		for record in self:
			site_survey_count = self.env["xf.site.survey.area"].search_count(
				[("area_id", "in", record.ids)]
			)
			if site_survey_count > 0:
				raise ValidationError("Cannot be deleted because it is already in use.")
		return super(XfAreaMaster, self).unlink()


class XfSkirtingType(models.Model):
	_name = "xf.skirting.type"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Skirting Type"

	name = fields.Char("Skirting Code")
	skirting_type = fields.Char("Skirting Type")

	def unlink(self):
		for record in self:
			site_survey_count = self.env["xf.site.survey.area"].search_count(
				[("skirting_id", "in", record.ids)]
			)
			if site_survey_count > 0:
				raise ValidationError("Cannot be deleted because it is already in use.")
		return super(XfSkirtingType, self).unlink()


class XfFloorType(models.Model):
	_name = "xf.floor.type"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Floor Type"

	name = fields.Char("Floor Code")

	def unlink(self):
		for record in self:
			site_survey_count = self.env["xf.site.survey.area"].search_count(
				[("floor_type_id", "in", record.ids)]
			)
			if site_survey_count > 0:
				raise ValidationError("Cannot be deleted because it is already in use.")
		return super(XfFloorType, self).unlink()


class XfFloorCondition(models.Model):
	_name = "xf.floor.condition"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Floor Condition"

	name = fields.Char("Floor/Walls Condition")

	def unlink(self):
		for record in self:
			site_survey_count = self.env["xf.site.survey.area"].search_count(
				[("floor_condition_id", "in", record.ids)]
			)
			if site_survey_count > 0:
				raise ValidationError("Cannot be deleted because it is already in use.")
		return super(XfFloorCondition, self).unlink()


class XfColorCode(models.Model):
	_name = "xf.color.code"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Color Code"

	name = fields.Char("Color Code")

	def unlink(self):
		for record in self:
			site_survey_count = self.env["xf.site.survey.area"].search_count(
				[("color_code_id", "in", record.ids)]
			)
			if site_survey_count > 0:
				raise ValidationError("Cannot be deleted because it is already in use.")
		return super(XfColorCode, self).unlink()


class XfFloorLength(models.Model):
	_name = "xf.floor.length"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Floor Length"

	name = fields.Char("Length (ft))")

	def unlink(self):
		for record in self:
			site_survey_count = self.env["xf.site.survey.area"].search_count(
				[("floor_length", "in", record.ids)]
			)
			if site_survey_count > 0:
				raise ValidationError("Cannot be deleted because it is already in use.")
		return super(XfFloorLength, self).unlink()


class XfFloorWidth(models.Model):
	_name = "xf.floor.width"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Floor Width"

	name = fields.Char("Width (ft)")

	def unlink(self):
		for record in self:
			site_survey_count = self.env["xf.site.survey.area"].search_count(
				[("floor_width_id", "in", record.ids)]
			)
			if site_survey_count > 0:
				raise ValidationError("Cannot be deleted because it is already in use.")
		return super(XfFloorWidth, self).unlink()


class XfSiteSurveyPlatform(models.Model):
	_name = "xf.site.survey.platform"
	_inherit = ['mail.thread', 'mail.activity.mixin']
	_description = "Xingfloor Site Survey Platform"

	survey_id = fields.Many2one("xf.site.survey", string="Site Survey")
	sale_id = fields.Many2one("sale.order", "Sale Order", tracking=True)
	thickness_of_plywood = fields.Char(string="Thickness of Plywood (mm)", tracking=True)
	area = fields.Char(string="Area (mm²)", tracking=True)
	height = fields.Char(string="Height (mm)", tracking=True)
	full_pcs = fields.Char(string='Full Pcs 8" x 2"', tracking=True)
	half_pcs = fields.Char(string='Half Pcs 8" x 2"', tracking=True)
	cut_pcs = fields.Char(string="Cut Pcs (mm / pcs)", tracking=True)

	def create(self, vals):
		for val in vals:
			if val.get("survey_id"):
				survey = self.env["xf.site.survey"].browse(val.get("survey_id"))
				if survey.sale_id:
					val["sale_id"] = survey.sale_id.id
				else:
					val["sale_id"] = False
			elif val.get("sale_id"):
				sale = self.env["sale.order"].browse(val.get("sale_id"))
				if sale.survey_id:
					val["survey_id"] = sale.survey_id.id
				else:
					val["survey_id"] = False

		res = super(XfSiteSurveyPlatform, self).create(vals)
		return res