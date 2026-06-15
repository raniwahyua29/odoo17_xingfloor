from odoo import models, fields, api, _
from lxml import etree
from odoo.osv import expression
from collections import defaultdict
from datetime import date
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import html_escape
import re
import logging
_logger = logging.getLogger(__name__)
class ResPartner(models.Model):
	_inherit = "res.partner"

	def default_get_salesperson(self):
		salesperson_ids = False
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if user_type and 'salesperson' in user_type:
			salesperson_ids = self.env.user
		if self.env.context.get('is_from_sale'):
			salesperson_ids = self.env.user
		return salesperson_ids

	salesperson_ids = fields.Many2many(
		"res.users",
		"res_partner_res_users_rel",
		"partner_id",
		"user_id",
		string="Salespersons", tracking=True, default=default_get_salesperson
	)
	related_partner_ids = fields.Many2many('res.partner', 'related_partner_customer_rel','related_partner_id','customer_id', string="Related Partners")
	is_blacklist = fields.Boolean('Is Blacklist', default=False)
	is_installment = fields.Boolean('Is Installment', default=False)
	installment_request_state = fields.Selection([
		('not_requested', 'No Request'),
		('waiting', 'Waiting Approval'),
		('waiting_unset', 'Waiting Approval'),
		('approved', 'Approved')
	], string='Installment Request Status', default='not_requested')
	job_position_id = fields.Many2one('xf.job.position', 'Position')
	approval_state_badge = fields.Html(string='Status', compute='_compute_approval_state_badge', sanitize=False)
	approval_state = fields.Selection([
	('draft', 'Draft'),
	('waiting', 'Waiting Approval'),
	('approved', 'Approved'),
	('rejected', 'Rejected'),
	], string='Approval State')
	bypass_50days = fields.Boolean(
		string="Bypass 50 Days Rule",
		help="If checked, this partner can bypass the 50-day overdue invoice restriction."
	)
	property_payment_term_id = fields.Many2one(
		"account.payment.term",
		string="Payment Terms",
		compute="_compute_payment_term",
		inverse="_inverse_payment_term",
		store=True,
	)

	# DONT DELETE
	# @api.model
	# def search(self, args, offset=0, limit=None, order=None, **kwargs):
	# 	user = self.env.user
	# 	ctx = self.env.context
	# 	user_roles = user.xf_user_type_ids.mapped('type')
	# 	is_admin = user.has_group('xingfloor_custom.xf_group_report_administrator')
  
	# 	if ctx.get('xf_customer_approval'):
	# 		if is_admin:
	# 			# Admin lihat semua kontak yang approval_state='waiting'
	# 			args = list(args) + [('approval_state', '=', 'waiting')]
	# 		else:
	# 			# User lain hanya lihat kontak yang dia buat dan masih waiting
	# 			args = list(args) + [('approval_state', '=', 'waiting'), ('create_uid', '=', user.id)]
	# 		return super().search(args, offset=offset, limit=limit, order=order, **kwargs)
	
	# 	if ctx.get('default_is_company') and 'salesperson' in user_roles and 'admin' not in user_roles:
	# 		args = list(args) + ['|', ('salesperson_ids', 'in', user.id), ('salesperson_ids', '=', False)]
	# 	if ctx.get('default_is_company') and 'salesperson' in user_roles and 'assistant' in user_roles and user.supervisor_ids:
	# 		spv_id = user.supervisor_ids.mapped('id')
	# 		args = list(args) + ['|', '|', ('salesperson_ids', 'in', user.id), ('salesperson_ids','in',spv_id), ('salesperson_ids', '=', False)]

		
	# 	return super().search(args, offset=offset, limit=limit, order=order, **kwargs)

	# DONT DELETE
	# @api.model
	# def name_search(self, name='', args=None, operator='ilike', limit=100):
	# 	args = args or []
	# 	user = self.env.user
	# 	ctx = self.env.context
	# 	is_admin = user.has_group('xingfloor_custom.xf_group_report_administrator')
	# 	user_roles = user.xf_user_type_ids.mapped('type')

	# 	if ctx.get('xf_customer_approval'):
	# 		if is_admin:
	# 			args = list(args) + [('approval_state', '=', 'waiting')]
	# 		else:
	# 			args = list(args) + [
	# 				('approval_state', '=', 'waiting'),
	# 				('create_uid', '=', user.id)
	# 			]
	# 		return super().name_search(name=name, args=args, operator=operator, limit=limit)

		
	# 	if ctx.get('default_is_company') and 'salesperson' in user_roles and 'assistant' in user_roles and user.supervisor_ids:
	# 		spv_id = user.supervisor_ids.mapped('id')
	# 		args = list(args) + ['|', '|', ('salesperson_ids', 'in', user.id), ('salesperson_ids','in',spv_id), ('salesperson_ids', '=', False)]
	# 	elif ctx.get('default_is_company') and 'salesperson' in user_roles and 'admin' not in user_roles:
	# 		args = list(args) + ['|', ('salesperson_ids', 'in', user.id), ('salesperson_ids', '=', False)]

	# 	return super().name_search(name=name, args=args, operator=operator, limit=limit)
	
	@api.model
	def create(self, vals):
		user = self.env.user

		if vals.get('rebate_percentage') and not user.has_group("xingfloor_custom.xf_group_cost_view_so_line"):
			raise ValidationError("Sorry, you are not allowed to edit rebate percentage")
		if vals.get('company_type') == 'company':
			if not (user._is_admin() or user.has_group('xingfloor_custom.xf_group_report_administrator')):
				raise ValidationError(_('Only Admin or Account can create a Company.'))

		vals['approval_state'] = 'approved'

		partner = super(ResPartner, self).create(vals)

		if partner.parent_id and partner.is_company:
			partner.property_payment_term_id = partner.parent_id.property_payment_term_id
			
		return partner


	def write(self, vals):
		user = self.env.user
		user_types = user.xf_user_type_ids.mapped('type')

		if vals.get('rebate_percentage') and not user.has_group("xingfloor_custom.xf_group_cost_view_so_line"):
			raise ValidationError("Sorry, you are not allowed to edit rebate percentage")

		if vals.get('company_type') == 'company' and 'salesperson' in user_types:
			raise ValidationError(_('Salesperson is not allowed to set partner as Company.'))
		
		return super(ResPartner, self).write(vals)

	
	def action_request_for_installment(self):
		for partner in self:
			partner.is_installment = False
			partner.installment_request_state = 'waiting'

	def action_approve_installment(self):
		for partner in self:
			if not self.env.user.has_group("xingfloor_custom.xf_group_installment_approver"):
				raise ValidationError("Sorry, you are not allowed to approve this installment request")
			partner.is_installment = True
			partner.installment_request_state = 'approved'

	def action_request_unset_for_installment(self):
		for partner in self:
			partner.is_installment = False
			partner.installment_request_state = 'waiting_unset'

	def action_approve_unset_installment(self):
		for partner in self:
			if not self.env.user.has_group("xingfloor_custom.xf_group_installment_approver"):
				raise ValidationError("Sorry, you are not allowed to unset this installment request")
			partner.is_installment = False
			partner.installment_request_state = 'not_requested'

	def action_set_blacklist(self):
		for partner in self:
			if partner.is_blacklist:
				raise ValidationError("Sorry, partner "+ partner.name + " has been blacklist")
			partner.is_blacklist = True

	def action_unset_blacklist(self):
		for partner in self:
			if not partner.is_blacklist:
				raise ValidationError("Sorry, partner "+ partner.name + " is not in blacklist")
			partner.is_blacklist = False

	# def default_get_company_type(self):
	#     accounting_group = self.env.ref('account.group_account_manager')
	#     super_admin_group = self.env.ref('base.group_system')

	#     if accounting_group or super_admin_group:
	#         allowed_users = accounting_group.users | super_admin_group.users
			
	#         if self.env.user not in allowed_users:
	#             return 'person'
	#         else:
	#             return 'company'
		
	company_type = fields.Selection(string='Company Type',
		selection=[('person', 'Individual'), ('company', 'Company')],
		compute='_compute_company_type', inverse='_write_company_type', store=True, copy=True, default='person')


	jobsite_address = fields.Text('Jobsite Address', tracking=True)
	jobsite_address_id = fields.Text('Jobsite Address ID', tracking=True)

	has_salesperson = fields.Boolean('This contact has a salesperson', compute="_compute_has_salesperson", store=True)
	allowed_child = fields.Boolean('Allowed Child Contact', compute="_compute_allowed_child",store=True)
	child_ids = fields.One2many('res.partner', 'parent_id', string='Contact', domain= lambda self: self._get_child_ids_domain(), copy=True)

	is_rebate = fields.Boolean('Is Rebate', tracking=True)
	rebate_percentage = fields.Float('Rebate Percentage', compute="_compute_rebate_percentage", inverse="_inverse_rebate_percentage", recursive=True, store=True, tracking=True)
	customer_code = fields.Char('Customer Code')
	company_domain = fields.Many2many('res.partner', compute='_compute_partners_domain', store=False)
	contact_company_state = fields.Selection([
		('not_verified', 'Verified'),
		('verified', 'Not Verified'),
	], string='Contact Company Status', default='not_verified')

	def action_verify_partner(self):
		self.ensure_one()

		self.contact_company_state = 'verified'
		return
		
	def action_unset_verify_partner(self):
		self.ensure_one()

		self.contact_company_state = 'not_verified'
		return

	# @api.model
	# def create(self, vals):
	# 	if vals.get('company_type') == 'company':
	# 		self.check_access_create_company()
	# 	res = super(ResPartner, self).create(vals)
	# 	for partner in res:
	# 		if not partner.salesperson_ids and partner.create_uid and self.env.context.get('is_from_sale') == True:
	# 			partner['salesperson_ids'] = partner.create_uid
	# 	return res

	# @api.model
	# def write(self, vals):
	# 	for partner in self:
	# 		if vals.get('company_type') == 'company':
	# 			self.check_access_create_company()
		
	# 	return super(ResPartner, self).write(vals)

	# def check_access_create_company(self):
	# 	accounting_group = self.env.ref('account.group_account_manager')
	# 	super_admin_group = self.env.ref('base.group_system')

	# 	if accounting_group or super_admin_group:
	# 		allowed_users = accounting_group.users | super_admin_group.users
				
	# 		if self.env.user not in allowed_users:
	# 			raise AccessError(_("You not allowed to create contact with type Company"))

	@api.depends('parent_id.rebate_percentage', 'parent_id', 'company_type')
	def _compute_rebate_percentage(self):
		for rec in self:
			if rec.company_type == 'person' and rec.parent_id:
				rec.rebate_percentage = rec.parent_id.rebate_percentage
			else:
				rec.rebate_percentage = False

	def _inverse_rebate_percentage(self):
		for rec in self:
			if rec.company_type == 'person' and rec.parent_id:
				rec.rebate_percentage = rec.parent_id.rebate_percentage

	@api.depends('complete_name', 'email', 'vat', 'state_id', 'country_id', 'commercial_company_name','parent_id')
	@api.depends_context('show_address', 'partner_show_db_id', 'address_inline', 'show_email', 'show_vat', 'lang','show_parent')
	def _compute_display_name(self):
		for partner in self:
			name = partner.with_context({'lang': self.env.lang})._get_complete_name()
			if partner._context.get('show_parent') and partner.parent_id and partner.name:
				parent_name = 'Company: ' + partner.parent_id.name
				partner_name = 'Contact person: ' + partner.name
				phone = 'Phone: -'
				if partner.phone:
					phone = 'Phone: ' + partner.phone
				mobile = 'Mobile: -'
				if partner.mobile:
					mobile = 'Mobile: ' + partner.mobile
				name = name + "\n" + parent_name
			if partner._context.get('show_address'):
				name = name + "\n" + partner._display_address(without_company=True)
			name = re.sub(r'\s+\n', '\n', name)
			if partner._context.get('partner_show_db_id'):
				name = f"{name} ({partner.id})"
			if partner._context.get('address_inline'):
				splitted_names = name.split("\n")
				name = ", ".join([n for n in splitted_names if n.strip()])
			if partner._context.get('show_email') and partner.email:
				name = f"{name} <{partner.email}>"
			if partner._context.get('show_vat') and partner.vat:
				name = f"{name} ‒ {partner.vat}"

			partner.display_name = name.strip()

	@api.model
	def _get_default_address_format(self):
		return "%(street)s\n%(street2)s\n%(city)s %(state_code)s %(zip)s"

	@api.model
	def _get_address_format(self):
		return self._get_default_address_format()

	def _get_complete_name(self):
		self.ensure_one()

		displayed_types = self._complete_name_displayed_types
		type_description = dict(self._fields['type']._description_selection(self.env))

		name = self.name or ''
		if self.company_name or self.parent_id:
			if not name and self.type in displayed_types:
				name = type_description[self.type]
			if not self.is_company:
				name = f"{self.commercial_company_name or self.sudo().parent_id.name}, {name}"

		if self.phone:
			phone = f" ({self.phone})"
			name += phone
		return name.strip()


	@api.onchange('is_rebate')
	def onchange_is_rebate(self):
		if not self.is_rebate:
			self.rebate_percentage = 0


	def _get_child_ids_domain(self):
		domain = [('active','=',True)]
		user = self.env.user
		user_types = user.xf_user_type_ids.mapped('type')
		param = self.env['ir.config_parameter'].sudo()
		raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
		restrict_to_own = raw_value.lower() in ['true', '1']

		if restrict_to_own:
			if user_types and 'admin' in user_types:
				pass
			elif user_types and 'salesperson' in user_types and 'assistant' in user_types and user.supervisor_ids:
				spv_ids = user.supervisor_ids.mapped('id')
				domain = ['|',('salesperson_ids','in',spv_ids),('salesperson_ids','in',[user.id]),('active','=',True),('approval_state','in',['approved',False])]
			elif user_types and 'salesperson' in user_types:
				domain = [('active','=',True),('salesperson_ids','in',[user.id]),('approval_state','in',['approved',False])]
			else:
				pass
		else:
			pass
		return domain

	def _compute_allowed_child(self):
		current_user = self.env.user
		user_types = current_user.xf_user_type_ids.mapped('type')
		current_user_id = current_user.id

		param = self.env['ir.config_parameter'].sudo()
		raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
		restrict_to_own = raw_value.lower() in ['true', '1']

		for partner in self:
			if not partner.parent_id:
				partner.allowed_child = True
				continue

			if not partner.salesperson_ids:
				partner.allowed_child = False
				continue

			spv_ids = current_user.supervisor_ids.mapped('id')

			if restrict_to_own:
				# Admin users can see all children
				if 'admin' in user_types:
					partner.allowed_child = True
				# Salespersons can only see their assigned children
				elif 'salesperson' in user_types and 'assistant' in user_types and partner.salesperson_ids in spv_ids:
					partner.allowed_child = True
				elif 'salesperson' in user_types and current_user_id.id in partner.salesperson_ids.ids:
					partner.allowed_child = True
				else:
					partner.allowed_child = False
			else:
				partner.allowed_child = True


	@api.model
	def _get_default_account_receivable(self):
		company = self.env.company
		account_id = company.xf_account_receivable_id if company.xf_account_receivable_id else False
		print(account_id, '/////////////')
		# account_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_account_receivable_id')
		return account_id
	
	@api.model
	def _get_default_account_payable(self):
		company = self.env.company
		account_id = company.xf_account_payable_id if company.xf_account_payable_id else False
		# account_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_account_payable_id')
		return account_id
	
	property_account_receivable_id = fields.Many2one('account.account', company_dependent=True,
		string="Account Receivable",
		domain="[('account_type', '=', 'asset_receivable'), ('deprecated', '=', False)]",
		help="This account will be used instead of the default one as the receivable account for the current partner",
		copy=True,
		default= _get_default_account_receivable)

	property_account_payable_id = fields.Many2one('account.account', company_dependent=True,
		string="Account Payable",
		domain="[('account_type', '=', 'liability_payable'), ('deprecated', '=', False)]",
		help="This account will be used instead of the default one as the payable account for the current partner",
		copy=True,
		default=_get_default_account_payable)

	def without_company_contact_address(self):
		return self._display_address(without_company=True)


	@api.model
	def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
		print('aaaaaaaaaa')
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		context = self.env.context
		custom_domain = []
		param = self.env['ir.config_parameter'].sudo()
		raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
		restrict_to_own = raw_value.lower() in ['true', '1']
		user = self.env.user

		if user_type and 'admin' in user_type:
			partners = self.env['res.partner'].search([]).mapped('id')
			custom_domain = [('id', 'in', partners)]
			domain = expression.AND([domain, custom_domain])
		else:
			if restrict_to_own:
				if 'assistant' in user_type:
					spv_ids = self.env.user.supervisor_ids.mapped('id')
					supervisor_contacts = self.env['res.partner'].sudo().search([('has_salesperson','=',True),('salesperson_ids','in',spv_ids)])

					child_ids = self.env['res.partner'].search([('has_salesperson','=',True),('salesperson_ids', 'in', [self.env.user.id])])
					parent_ids = child_ids.mapped('parent_id.id')
					parents = self.env['res.partner'].search([('salesperson_ids','=',False),('company_type','=','person')])
					partner_list = list(set(parent_ids + parents.ids + child_ids.ids + supervisor_contacts.ids))
					custom_domain = [('id','in',partner_list)]
					domain = expression.AND([domain, custom_domain])
				else:
					child_ids = self.env['res.partner'].search([('has_salesperson','=',True),('salesperson_ids', 'in', [self.env.user.id])])
					parent_ids = child_ids.mapped('parent_id.id')
					parents = self.env['res.partner'].search([('salesperson_ids','=',False),('company_type','=','person')])
					partner_list = list(set(parent_ids + parents.ids + child_ids.ids))
					custom_domain = [('id','in',partner_list)]
					domain = expression.AND([domain, custom_domain])
			else:
				if 'assistant' in user_type:
					spv_ids = self.env.user.supervisor_ids.mapped('id')
					supervisor_contacts = self.env['res.partner'].sudo().search([('has_salesperson','=',True),('salesperson_ids','in',spv_ids)])

					all_parents = self.env['res.partner'].search([('salesperson_ids','=',False),('company_type','=','company')])
					child_ids = self.env['res.partner'].search([('has_salesperson','=',True),('salesperson_ids', 'in', [self.env.user.id])])
					parent_ids = child_ids.mapped('parent_id.id')
					parents = self.env['res.partner'].search([('salesperson_ids','=',False),('company_type','=','person')])
					partner_list = list(set(parent_ids + parents.ids + child_ids.ids + supervisor_contacts.ids + all_parents.ids))
					custom_domain = [('id','in',partner_list)]
					domain = expression.AND([domain, custom_domain])
				else:
					all_parents = self.env['res.partner'].search([('salesperson_ids','=',False),('company_type','=','company')])
					child_ids = self.env['res.partner'].search([('has_salesperson','=',True),('salesperson_ids', 'in', [self.env.user.id])])
					parent_ids = child_ids.mapped('parent_id.id')
					parents = self.env['res.partner'].search([('salesperson_ids','=',False),('company_type','=','person')])
					partner_list = list(set(parent_ids + parents.ids + child_ids.ids + all_parents.ids))
					custom_domain = [('id','in',partner_list)]
					domain = expression.AND([domain, custom_domain])

		records = self.search_fetch(domain, specification.keys(), offset=offset, limit=limit, order=order)

		if not records:
			return {
				'records': [],
				'count': 0,
				'offset': offset,
				'limit': limit,
			}

		values_records = records.web_read(specification)
		return self._format_web_search_read_results(domain, values_records, offset, limit, count_limit)

	@api.depends('salesperson_ids','child_ids', 'child_ids.salesperson_ids')
	def _compute_has_salesperson(self):
		for partner in self:
			if partner.child_ids and not partner.salesperson_ids:
				has_salesperson = partner.child_ids.filtered(lambda x: x.salesperson_ids)
				if has_salesperson:
					partner.has_salesperson = True
				else:
					partner.has_salesperson = False
			elif partner.salesperson_ids:
				partner.has_salesperson = True
			else:
				partner.has_salesperson = False


	def get_old_has_salesperson(self):
		partners = self.env['res.partner'].search([])
		for partner in partners:
			if partner.child_ids and not partner.salesperson_ids:
				has_salesperson = partner.child_ids.filtered(lambda x: x.salesperson_ids)
				if has_salesperson:
					partner.has_salesperson = True
				else:
					partner.has_salesperson = False
			elif partner.salesperson_ids:
				partner.has_salesperson = True
			else:
				partner.has_salesperson = False

	@api.onchange('company_type')
	def onchange_company_type(self):
		for partner in self:
			if partner.company_type == 'company':
				partner.is_company = True
				partner.property_payment_term_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_company_payment_term_id'))
				credit_limit = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_company_credit_limit'))
				partner.use_partner_credit_limit = credit_limit > 0
				partner.credit_limit = credit_limit
			else:
				partner.is_company = False
				partner.property_payment_term_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_person_payment_term_id'))
				credit_limit = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_person_credit_limit'))
				partner.use_partner_credit_limit = credit_limit > 0
				partner.credit_limit = credit_limit

	@api.depends('is_company')
	def _compute_company_type(self):
		for partner in self:
			partner.company_type = 'company' if partner.is_company else 'person'

	def _write_company_type(self):
		for partner in self:
			partner.is_company = partner.company_type == 'company'
			
	def action_print_soa(self):
		partners = self
		if self.parent_id or self.related_partner_ids:
			partners += self.related_partner_ids

		print_soa_wizard = self.env['xf.generate.soa.report.wizard'].sudo().create({
			'start_date': date.min,
			'end_date': date.today(),
			'report_type': 'partner',
			'salesperson_id': self.env.user.id, 
			'customer_ids': partners,
			'company_id': self.env.user.company_id.id
		})
		print('print_soa_wizard: ', print_soa_wizard.partner_ids, '================')
		return print_soa_wizard.with_context(from_partner=True).action_print_soa_pdf()

	is_invoice_locked = fields.Boolean("Invoice Locked", compute="_compute_invoice_lock", store=True)
	@api.depends('invoice_ids.invoice_date_due', 'invoice_ids.payment_state')
	def _compute_invoice_lock(self):
		for partner in self:
			lock = False
			for invoice in partner.invoice_ids.filtered(lambda i: i.move_type == 'out_invoice' and i.payment_state in ['not_paid', 'partial'] and i.invoice_date_due):
				days_expired = (date.today() - invoice.invoice_date_due).days
				if days_expired >= 50:
					lock = True
					break
			partner.is_invoice_locked = lock
			
	@api.depends('team_id', 'parent_id')
	def _compute_partners_domain(self):
		for sale in self:
			user = self.env.user
			param = self.env['ir.config_parameter'].sudo()
			restrict_to_own = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False').lower() in ['true', '1']
			user_types = user.xf_user_type_ids.mapped('type')

			if 'salesperson' in user_types and restrict_to_own:
				# Filter hanya untuk salesperson
				companies_with_user = self.env['res.partner'].sudo().search([
					('company_type', '=', 'company'),
					('approval_state', 'in', ['approved', False]),
					'|',
					('salesperson_ids', 'in', user.id),
					('child_ids.salesperson_ids', 'in', user.id),
				])
				valid_company_ids = []
				for c in companies_with_user:
					children_valid = c.child_ids.filtered(
						lambda ch: user.id in ch.salesperson_ids.ids and ch.approval_state in ['approved', False]
					)
					if user.id in c.salesperson_ids.ids or children_valid:
						valid_company_ids.append(c.id)
				sale.company_domain = self.env['res.partner'].browse(valid_company_ids)
			else:
				# User lain (admin, assistant, dll) → tampilkan semua perusahaan approved / False
				all_companies = self.env['res.partner'].sudo().search([
					('company_type', '=', 'company'),
					('approval_state', 'in', ['approved', False])
				])

				sale.company_domain = all_companies

	@api.depends("parent_id", "parent_id.property_payment_term_id", "is_company")
	def _compute_payment_term(self):
		for partner in self:
			if partner.parent_id and partner.is_company:

				partner.property_payment_term_id = partner.parent_id.property_payment_term_id
			else:

				partner.property_payment_term_id = partner.property_payment_term_id

	def _inverse_payment_term(self):
		for partner in self:

			if not partner.is_company:
				super(ResPartner, partner).write({
					"property_payment_term_id": partner.property_payment_term_id.id
				})

	@api.onchange("parent_id")
	def _onchange_parent_payment_term(self):
		for partner in self:
			if partner.parent_id and partner.is_company:
				partner.property_payment_term_id = partner.parent_id.property_payment_term_id


