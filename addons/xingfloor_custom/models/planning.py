from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT, float_utils, format_datetime

import re

class PlanningSlot(models.Model):
	_inherit = 'planning.slot'

	picking_id = fields.Many2one('stock.picking', string='Transfer')
	task_id = fields.Many2one('project.task', string='Task')
	
	sale_id = fields.Many2one('sale.order', string='Sales Order', domain="[('state', 'in', ['sale', 'done'])]")
	is_delivery = fields.Boolean(string='Is Delivery')
	is_installation = fields.Boolean(string='Is Installation')
	is_planning_view = fields.Boolean(string="Is Planning View", default=True)
	is_order = fields.Boolean(string='Is Order')


	salesperson_id = fields.Many2one('res.users','Salesperson')
	subtask_id = fields.Many2one('xf.project.subtask')
	contact = fields.Char('Contact')
	site_address = fields.Text('Site Address')
	sqft = fields.Float('Sqft')
	area = fields.Char('Area')
	padlock_no = fields.Char('Padlock No')
	directions = fields.Text('Directions')
	code = fields.Text('Code')
	note = fields.Text('Note')
	trim_door = fields.Char('Trim Door')
	protection_sheet = fields.Boolean('Protection Sheet')
	delivery_date = fields.Datetime('Delivery Date')
	installation_date = fields.Datetime('Installation Date')
	leveling_date = fields.Datetime('Leveling Date')
	screeding_date = fields.Datetime('Screeding Date')
	dismantle_date = fields.Datetime('Dismantle Date')
	date_type = fields.Selection([
		('installation', 'Installation'),
		('leveling',     'Leveling'),
		('screeding',    'Screeding'),
		('dismantle',    'Dismantle'),
		('delivery',     'Delivery'),
		('clear',        'Clear Rubbish'),	
	], string="Date Type", default=False)
	sqft_area = fields.Char('Sqft / Area')
	installer_ids = fields.Many2many('res.users')
	installer_id = fields.Many2one('res.users', 'Installer')
	customer_id = fields.Many2one('res.partner', string="Company")
	driver_id = fields.Many2one('res.users', 'Driver')
	driver_domain = fields.Many2many(
		'res.users',
		compute='_compute_driver_domain',
		string='Available Driver',
	)

	@api.depends('start_datetime', 'task_id.delivery_date')
	def _compute_driver_domain(self):
		Users = self.env['res.users'].sudo()
		for plan in self:
			ref_date = plan.start_datetime or (
				plan.task_id.delivery_date if plan.task_id else False
			)
			if ref_date:
				plan.driver_domain = Users.get_available_users('driver', ref_date)
			else:
				plan.driver_domain = False
	subtask_driver_id = fields.Many2one('res.users', string='Subtask Driver')
	helper_ids = fields.Many2many('res.users','helper_planning_rel','helper_id','planning_id')
	# user_id = fields.Many2one('res.users', string="User", copy=True, store=True, readonly=False)
	house_type = fields.Selection(
		[("condo", "Condo"), ("hdb", "HDB"), ("commercial", "Commercial"), ("landed", "Landed")],
		string="House Type",
		tracking=True,
	)
	planning_state = fields.Selection([
		('draft', 'Draft'),
		('cancel', 'Canceled'),
		('posted', 'Posted'),
	], string='Status', default='draft')
	active = fields.Boolean('Active', default=True)
	is_manual = fields.Boolean('Is Manual')
	is_subcon = fields.Boolean('Subcon', compute="_compute_subcon" , store=True)
	subtask_installers = fields.Many2many('res.users', related="subtask_id.user_ids")
	is_bring_together_subtask = fields.Boolean(related='subtask_id.is_bring_together', store=True)
	datetime_str = fields.Char('Datetime', compute="_compute_datetime_str", store=True)
	other_users_str = fields.Char('Helper/Installer', compute="_compute_other_users_str", store=True)
	resource_id = fields.Many2one('resource.resource', 'Resource', group_expand='_group_expand_resource_id')
	role_type = fields.Selection([
		('booked',    'Booked'),
		('installer', 'Installer'),
		('driver',    'Driver'),
		('leveling',  'Leveling'),
		('screeding', 'Screeding'),
		('dismantle',    'Dismantle'),
		('clear',     'Clear Rubbish'),
		('touch_up',  'Touch Up'),
		('repair',    'Repair'),
	], compute="_compute_role_type", store=True)
	comment = fields.Text('Comment')
	subtask_user_installers_name = fields.Char(compute="_compute_subtask_installers")
	subtask_driver_name = fields.Char(
		string="Subtask Driver",
		compute="_compute_subtask_driver_name",
		store=False,
	)
	installer_name = fields.Char(compute="_compute_installer_name")

	xf_jobsite_address_id = fields.Many2one(
		'xf.jobsite.address', 
		string='Jobsite Address',
		compute="_compute_xf_jobsite_address_id",
		store=True,   
		readonly=False 
	)
	xf_jobsite_address_name = fields.Char(
		related='xf_jobsite_address_id.name', 
		store=False
	)
	is_postpone = fields.Boolean(string="Is Postpone", tracking=True)
	postpone_reason = fields.Text(string="Postpone Reason", tracking=True)
	is_salesperson = fields.Boolean('Is Salesperson', compute='_compute_user_roles')
	is_installer = fields.Boolean('Is Installer', compute='_compute_user_roles')
	is_driver = fields.Boolean('Is Driver', compute='_compute_user_roles')
	is_admin = fields.Boolean('Is Admin', compute='_compute_user_roles')
	login_id = fields.Integer('UID', compute='_compute_user_roles')

	instruction_ids_str = fields.Char(
		string="Instructions",
		compute='_compute_instruction_ids_str',
		store=False,
	)
	service_product_info = fields.Char(
        string="Service", 
        compute="_compute_service_product_info",
        store=True,
        help="Display products from SO that have 'Show in scheduler' checked."
    )
	color = fields.Integer(
		compute='_compute_color',
		store=True,
	)
	is_manual_creation = fields.Boolean(
		string='Create Manual',
		default=False,
		help="Check this if the record was created manually."
	)
	planning_message = fields.Text(
		string='Planning Message'
	)
	role_is_shaded = fields.Boolean(
		related='role_id.is_shaded',
		string='Role is Shaded',
		store=True
	)

	@api.depends('role_id', 'role_id.color')
	def _compute_color(self):
		for plan in self:
			plan.color = plan.role_id.color if plan.role_id else 0

	@api.depends_context('uid')
	def _compute_user_roles(self):
		current_user = self.env.user
		user_types = current_user.xf_user_type_ids.mapped('type')
		is_sales = 'salesperson' in user_types and 'admin' not in user_types
		is_driver = 'driver' in user_types and 'admin' not in user_types
		is_installer = 'installer' in user_types and 'admin' not in user_types
		is_admin = 'admin' in user_types
		for rec in self:
			rec.is_salesperson = is_sales
			rec.is_installer = is_installer
			rec.is_driver = is_driver
			rec.is_admin = is_admin
			rec.login_id = self.env.user.id

	@api.model
	def read_group(self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True):
		res = super().read_group(domain, fields, groupby, offset=offset, limit=limit, orderby=orderby, lazy=lazy)

		if 'resource_id' in groupby:
			drivers = self.env['res.users'].search([
				('xf_user_type_ids.type', 'in', ['driver']),
				('is_show_in_planning', '=', True),
			])

			resources = self.env['resource.resource'].sudo().search([
				('user_id', 'in', drivers.ids)
			], order='sequence asc, id asc')

			existing_ids = {r['resource_id'][0] for r in res if r.get('resource_id')}

			for resource in resources:
				if resource.id not in existing_ids:
					res.append({
						'resource_id': (resource.id, resource.name),
						'activity_state': False,
						'__count': 0,
						'resource_id_count': 0,
						'__record_ids': [],
						'__domain': [('resource_id', '=', resource.id)],
						'isOpen': False,
						'__sequence': resource.sequence,  
					})

			resource_order = {r.id: r.sequence for r in resources}
			res.sort(key=lambda r: resource_order.get(
				r.get('resource_id')[0] if isinstance(r.get('resource_id'), (list, tuple)) else 0, 
				99999
			))
		
		return res
		
	def _compute_instruction_ids_str(self):
		for slot in self:
			if slot.sale_id and slot.sale_id.xf_instruction_ids:
				lines = []
				for inst in slot.sale_id.xf_instruction_ids:
					sender = inst.user_id.name or 'Unknown'
					text = inst.instruction_text or ''
					lines.append(f"{sender}: {text}")
				slot.instruction_ids_str = "\n".join(lines)
			else:
				slot.instruction_ids_str = False

	@api.onchange('date_type')
	def _onchange_date_type(self):
		if self.date_type:
			self.is_order = bool(
				self.sale_id and (self.sale_id.is_touch_up_order or self.sale_id.is_repair_order)
			)
			if self.sale_id and self.sale_id.is_touch_up_order:
				order_role = self.env['planning.role'].search([('date_type', '=', 'touch_up')], limit=1)
				self.role_id = order_role if order_role else self.env.company.installer_role_id
			elif self.sale_id and self.sale_id.is_repair_order:
				order_role = self.env['planning.role'].search([('date_type', '=', 'repair')], limit=1)
				self.role_id = order_role if order_role else self.env.company.installer_role_id
			else:
				role = self.env['planning.role'].search([
					('date_type', '=', self.date_type),
				], limit=1)
				self.role_id = role if role else False
		else:
			self.is_order = False
			self.role_id = False

	def action_add_comment(self):
		self.ensure_one()
		wiz = self.env['xf.add.comment.wizard'].create({'sale_id': self.sale_id.id, 'task_id': self.task_id.id, 'picking_id': self.picking_id.id, 'planning_id': self.id})
		return {
			'name': 'Add Comment',
			'type': 'ir.actions.act_window',
			'res_model': 'xf.add.comment.wizard',
			'view_mode': 'form',
			'target': 'new',
			'views': [(False, 'form')],
			'res_id': wiz.id
		}

	@api.depends('role_id')
	def _compute_role_type(self):
		for plan in self:
			company = self.env.company
			if plan.role_id and company.installer_role_id.id == plan.role_id.id:
				plan.role_type = 'installer'
			elif plan.role_id and company.driver_role_id.id == plan.role_id.id:
				plan.role_type = 'driver'
			elif plan.role_id and company.book_role_id.id == plan.role_id.id:
				plan.role_type = 'booked'
			else:
				role = plan.role_id
				if role and role.date_type:
					plan.role_type = role.date_type
				else:
					plan.role_type = False

	@api.depends('helper_ids','subtask_installers','is_installation','is_delivery')
	def _compute_other_users_str(self):
		for plan in self:
			user_types = self.env.user.xf_user_type_ids.mapped('type')
			if plan.is_installation and plan.subtask_installers:
				subtask_installers = plan.subtask_installers
				if 'driver' in user_types or 'installer' in user_types:
					subtask_installers = plan.subtask_installers.filtered(lambda x: x.subcon.code != 'EXTERNAL')
				other_users_str = ''
				for usr in subtask_installers:
					other_users_str += usr.name + ', '
				if other_users_str.endswith(', '):
					other_users_str = other_users_str[:-2]
				plan.other_users_str = other_users_str
			elif plan.is_delivery and plan.helper_ids:
				other_users_str = ''
				for usr in plan.helper_ids:
					other_users_str += usr.name + ', '
				if other_users_str.endswith(', '):
					other_users_str = other_users_str[:-2]
				plan.other_users_str = other_users_str
			else:
				plan.other_users_str = ''


	@api.depends('start_datetime','end_datetime')
	def _compute_datetime_str(self):
		for plan in self:
			if plan.start_datetime and plan.end_datetime:
				start_local = fields.Datetime.context_timestamp(plan, plan.start_datetime)
				end_local = fields.Datetime.context_timestamp(plan, plan.end_datetime)
				start_datetime_str = start_local.strftime('%d/%m/%Y %-I %p')
				end_datetime_str = end_local.strftime('%-I %p')
				datetime_str = f"{start_datetime_str} - {end_datetime_str}"
				plan.datetime_str = datetime_str
			else:
				plan.datetime_str = ''

	@api.depends('installer_ids','installer_ids.subcon', 'installer_ids.subcon.code')
	def _compute_subcon(self):
		for plan in self:
			if plan.installer_ids:
				installer_subcon = plan.installer_ids.filtered(lambda x: x.subcon.code == 'EXTERNAL')
				if installer_subcon:
					plan.is_subcon = True
				else:
					plan.is_subcon = False
			else:
				plan.is_subcon = False

	def default_get(self, fields):
		res = super(PlanningSlot, self).default_get(fields)
		context = self._context
		if context.get('default_start_datetime'):
			res.update({'is_installation': True, 'is_manual': True, 'role_id': self.env.company.installer_role_id.id})
		res['state'] = 'published'
		return res

	def unlink(self):
		subtasks_to_delete = self.env['xf.project.subtask'].sudo()
		tasks = self.mapped('task_id')
		for rec in self:
			if rec.subtask_id and not self.env.context.get('delete_from_task') and rec.task_id:
				message = f"Planning / Schedule for Subtask ID ({rec.subtask_id.id}) has been deleted by {self.env.user.name}"
				rec.task_id.message_post(body=message)

			if rec.picking_id and rec.picking_id.sale_id and not self.env.context.get('cancel_delivery'):
				message = f"Planning / Schedule for Delivery ID ({rec.picking_id.id}) has been deleted by {self.env.user.name}"
				rec.picking_id.sale_id.message_post(body=message)

			if rec.picking_id and rec.picking_id.sale_id and self.env.context.get('cancel_delivery'):
				message = f"Planning / Schedule for Delivery ID ({rec.picking_id.id}) has been deleted because delivery is canceled/deleted by {self.env.user.name}"
				rec.picking_id.sale_id.message_post(body=message)

			if rec.subtask_id and self.env.context.get('delete_from_subtask'):
				message = f"Planning / Schedule is deleted from Subtask ID ({rec.subtask_id.id}) by {self.env.user.name}"
				rec.task_id.message_post(body=message)

			if rec.subtask_id and not self.env.context.get('delete_from_subtask'):
				subtasks_to_delete |= rec.subtask_id

		res = super().unlink()
		if tasks:
			tasks._update_parent_postpone_status()
		if subtasks_to_delete:
			subtasks_to_delete.with_context(delete_from_planning=True).unlink()
		return res


	@api.onchange('task_id')
	def onchange_task(self):
		if self.task_id:
			contact = ''
			if self.task_id.attention and self.task_id.partner_phone:
				contact = f"{self.task_id.attention} ({self.task_id.partner_phone})"
			elif self.task_id.attention:
				contact = f"{self.task_id.attention}"
			elif self.task_id.partner_phone:
				contact = f"{self.task_id.partner_phone}"
			else:
				contact = '-'

			remark = ''
			for r in self.task_id.xf_project_task_remarks_ids:
				remark += f"{r.remark_text}\n"
			remark = re.sub('<.*?>', '', remark)

			sqft_area = ''
			code = ''
			for material in self.task_id.xingfloor_project_task_materials_ids:
				sqft = material.sqft or '-'
				area = material.area or '-'
				sqft_area += f", {sqft}/{area}"

				code += f"{material.product_id.display_name}, "
			if code.endswith(', '):
				code = code[:-2]

			if self.task_id.jobsite_address:
				addr_rec = self.env['xf.jobsite.address'].sudo().get_or_create_address(self.task_id.jobsite_address)
				self.xf_jobsite_address_id = addr_rec.id
			else:
				self.xf_jobsite_address_id = False

			installers = self.env['res.users'].sudo().search([('xf_user_type_ids.type','=','installer')])

			sale_order = self.task_id.sale_line_id.order_id
			if sale_order.is_touch_up_order:
				order_role = self.env['planning.role'].search([('date_type', '=', 'touch_up')], limit=1)
				self.role_id = order_role if order_role else self.env.company.installer_role_id
			elif sale_order.is_repair_order:
				order_role = self.env['planning.role'].search([('date_type', '=', 'repair')], limit=1)
				self.role_id = order_role if order_role else self.env.company.installer_role_id
			else:
				if self.date_type:
					role = self.env['planning.role'].search([
						('date_type', '=', self.date_type),
					], limit=1)
					self.role_id = role if role else self.env.company.installer_role_id
				else:
					self.role_id = self.env.company.installer_role_id
			
			self.sale_id = self.task_id.sale_line_id.order_id
			self.customer_id = self.task_id.partner_id
			self.site_address = self.task_id.jobsite_address
			self.contact = contact
			self.padlock_no = self.task_id.padlock_no
			self.directions = self.task_id.laying_direction
			self.trim_door = self.task_id.sale_line_id.order_id.trim_door
			self.protection_sheet = self.task_id.sale_line_id.order_id.protection_sheet
			self.salesperson_id = self.task_id.sale_line_id.order_id.user_id
			# self.installer_ids = installers if self.is_manual else self.task_id.installer_ids
			self.name = remark
			self.house_type = self.task_id.sale_line_id.order_id.house_type
			self.sqft_area = sqft_area
			self.code = code
			# self.user_id = self.task_id.sale_line_id.order_id.driver_id
		else:
			self.sale_id = False
			self.customer_id = False
			self.site_address = ''
			self.role_id = False
			self.contact = ''
			self.padlock_no = ''
			self.directions = ''
			self.trim_door = False
			self.protection_sheet = False
			self.salesperson_id = False
			# self.installer_ids = False
			self.name = ''
			self.house_type = False
			self.sqft_area = ''
			self.code = ''
			self.user_id = False

	@api.onchange('picking_id')
	def onchange_picking(self):
		if self.picking_id:
			contact = ''
			if self.picking_id.attention and self.picking_id.phone_attention:
				contact = f"{self.picking_id.attention} ({self.picking_id.phone_attention})"
			elif self.picking_id.attention:
				contact = f"{self.picking_id.attention}"
			elif self.picking_id.phone_attention:
				contact = f"{self.picking_id.phone_attention}"
			else:
				contact = '-'

			note = re.sub('<.*?>', '', self.picking_id.note or '')

			# ── Tentukan role berdasarkan tipe order ──
			sale_order = self.picking_id.sale_id
			if sale_order and sale_order.is_touch_up_order:
				order_role = self.env['planning.role'].search([('date_type', '=', 'touch_up')], limit=1)
				self.role_id = order_role if order_role else self.env.company.driver_role_id
			elif sale_order and sale_order.is_repair_order:
				order_role = self.env['planning.role'].search([('date_type', '=', 'repair')], limit=1)
				self.role_id = order_role if order_role else self.env.company.driver_role_id
			else:
				self.role_id = self.env.company.driver_role_id

			self.helper_ids = self.picking_id.helper_ids
			self.user_id = self.picking_id.driver_id
			self.customer_id = self.picking_id.partner_id
			self.sale_id = self.picking_id.sale_id
			self.site_address = self.picking_id.delivery_address
			self.contact = contact
			self.padlock_no = self.picking_id.sale_id.padlock_no
			self.directions = self.picking_id.sale_id.laying_direction
			self.trim_door = self.picking_id.sale_id.trim_door
			self.protection_sheet = self.picking_id.sale_id.protection_sheet
			self.salesperson_id = self.picking_id.sale_id.user_id
			self.name = note
			self.house_type = self.picking_id.sale_id.house_type
		else:
			self.helper_ids = False
			self.user_id = False
			self.customer_id = False
			self.sale_id = False
			self.site_address = ''
			self.contact = ''
			self.padlock_no = ''
			self.directions = ''
			self.trim_door = False
			self.protection_sheet = ''
			self.salesperson_id = False
			self.name = ''
			self.role_id = False
			self.house_type = False

	@api.onchange('sale_id')
	def onchange_sale(self):
		if self.sale_id:
			booking_role = self.env['planning.role'].sudo().search([('name', '=', 'Booking')], limit=1)
			contact = ''
			if self.sale_id.attention and self.sale_id.phone_attention:
				contact = f"{self.sale_id.attention} ({self.sale_id.phone_attention})"
			elif self.sale_id.attention:
				contact = f"{self.sale_id.attention}"
			elif self.sale_id.phone_attention:
				contact = f"{self.sale_id.phone_attention}"
			else:
				contact = '-'

			note = re.sub('<.*?>', '', self.sale_id.internal_note or '')

			if not (self.role_id and booking_role and self.role_id.id == booking_role.id):
				
				if self.sale_id.state in ['sale', 'done']:
					if self.sale_id.is_touch_up_order:
						touch_up_role = self.env['planning.role'].sudo().search([
							('date_type', '=', 'touch_up')
						], limit=1)
						self.role_id = touch_up_role if touch_up_role else self.env.company.book_role_id
					elif self.sale_id.is_repair_order:
						repair_role = self.env['planning.role'].sudo().search([
							('date_type', '=', 'repair')
						], limit=1)
						self.role_id = repair_role if repair_role else self.env.company.book_role_id
					else:
						pass
				else:
					self.role_id = self.env.company.book_role_id

			self.helper_ids = self.sale_id.helper_ids
			if not self.task_id:
				self.user_id = self.sale_id.driver_id
			self.customer_id = self.sale_id.partner_id
			# self.sale_id = self.sale_id
			self.site_address = self.sale_id.delivery_address
			self.contact = contact
			self.padlock_no = self.sale_id.padlock_no
			self.directions = self.sale_id.laying_direction
			self.trim_door = self.sale_id.trim_door
			self.protection_sheet = self.sale_id.protection_sheet
			self.salesperson_id = self.sale_id.user_id
			self.name = note
			self.house_type = self.sale_id.house_type
		else:
			self.helper_ids = False
			self.user_id = False
			self.customer_id = False
			self.sale_id = False
			self.site_address = ''
			self.contact = ''
			self.padlock_no = ''
			self.directions = ''
			self.trim_door = False
			self.protection_sheet = ''
			self.salesperson_id = False
			self.name = ''
			self.role_id = False
			self.house_type = False


	@api.onchange('is_delivery')
	def onchnage_delivery(self):
		if not self.is_delivery:
			self.picking_id = False

	@api.onchange('is_installation')
	def onchnage_installation(self):
		if not self.is_installation:
			self.task_id = False


	# @api.onchange('sale_id')
	# def _onchange_sale_id(self):
	# 	if not self.sale_id:
	# 		self.picking_id = False
	# 		self.task_id = False
	# 		self.is_delivery = False
	# 		self.is_installation = False
	# 		return

	# 	picking = self.env['stock.picking'].search([
	# 		('sale_id', '=', self.sale_id.id),
	# 		('state', '!=', 'cancel'),
	# 		('picking_type_id.code', '=', 'outgoing')
	# 	], limit=1)
		
	# 	task = self.env['project.task'].search([
	# 		('sale_line_id.order_id', '=', self.sale_id.id),
	# 		('active', '=', True)
	# 	], limit=1)

	# 	self.picking_id = picking.id if picking else False
	# 	self.task_id = task.id if task else False

	def create_subtask_from_planning(self, task, start_datetime, type, note, installer_ids, plan):
		self = self.sudo()
		company = self.env.company
		date_name = start_datetime.strftime("%d/%m/%Y")
		name = f"{type} ({date_name})"

		subtask_date_types = ['installation', 'leveling', 'screeding', 'dismantle', 'clear']
		sale_order = task.sale_line_id.order_id

		if type in ['touch_up', 'repair']:
			if type == 'touch_up' and (not sale_order or not sale_order.is_touch_up_order):
				raise ValidationError("Invalid Data: Touch Up type is only allowed for Touch Up Sales Order.")
			if type == 'repair' and (not sale_order or not sale_order.is_repair_order):
				raise ValidationError("Invalid Data: Repair type is only allowed for Repair Sales Order.")

		if sale_order and sale_order.is_touch_up_order and type not in subtask_date_types:
			raise ValidationError("Invalid Data: Only subtask date types (Installation, Leveling, Screeding, Dismantle, Clear) are allowed for Touch Up Sales Order.")

		if sale_order and sale_order.is_repair_order and type not in subtask_date_types:
			raise ValidationError("Invalid Data: Only subtask date types (Installation, Leveling, Screeding, Dismantle, Clear) are allowed for Repair Sales Order.")

		driver_val = False
		if plan:
			if plan.subtask_driver_id:
				driver_val = plan.subtask_driver_id.id
			elif plan.user_id:
				driver_val = plan.user_id.id

		if self.env.context.get('multiple_user'):
			subtask_id = self.env['xf.project.subtask'].sudo().with_context(bypass_installer=True, create_from_planning=True).create({
				'name': name,
				'date_type': type,
				'date_deadline': start_datetime,
				'project_task_id': task.id,
				'user_ids': installer_ids.ids,
				'driver_id': driver_val,
			})
		else:
			subtask_id = self.env['xf.project.subtask'].sudo().with_context(bypass_installer=True, create_from_planning=True).create({
				'name': name,
				'date_type': type,
				'date_deadline': start_datetime,
				'project_task_id': task.id,
				'user_ids': installer_ids.ids,
				'planning_id': plan.id,
				'driver_id': driver_val,
			})
		if note:
			task.action_save_remark(note)
		return subtask_id

	def _role_id_for_date_type(self, date_type, sale_order=None):
		"""Return planning.role id for a date_type (or company role fallback)."""
		if not date_type:
			return False
		company = self.env.company
		if date_type == 'delivery':
			return company.driver_role_id.id
		if sale_order and sale_order.is_touch_up_order:
			order_role = self.env['planning.role'].sudo().search([('date_type', '=', 'touch_up')], limit=1)
			return order_role.id if order_role else company.installer_role_id.id
		if sale_order and sale_order.is_repair_order:
			order_role = self.env['planning.role'].sudo().search([('date_type', '=', 'repair')], limit=1)
			return order_role.id if order_role else company.installer_role_id.id
		if date_type == 'installation':
			return company.installer_role_id.id
		role = self.env['planning.role'].sudo().search([
			('date_type', '=', date_type),
		], limit=1)
		return role.id if role else False

	def write(self, vals):
		self = self.sudo()
		if 'start_datetime' in vals and 'end_datetime' not in vals:
			for plan in self:
				if plan.start_datetime and plan.end_datetime:
					duration = plan.end_datetime - plan.start_datetime
					
					new_start = fields.Datetime.to_datetime(vals['start_datetime'])
					
					vals['end_datetime'] = new_start + duration
					break
					
		# Subtask→planning sync historically used skip_subtask_sync; internal writes use skip_sync_subtask.
		if (
			self.env.context.get('skip_sync_subtask')
			or self.env.context.get('skip_subtask_sync')
			or self.env.context.get('read_orders')
		):
			return super().write(vals)
		
		_gantt_reassigns_row = 'resource_id' in vals or 'user_id' in vals

		if 'date_type' in vals and not self.env.context.get('skip_role_sync'):
			plan = self[0]
			role_id = self._role_id_for_date_type(vals['date_type'], plan.sale_id)
			if role_id:
				vals['role_id'] = role_id

		for plan in self:
			if 'is_postpone' in vals:
				if plan.is_installation and plan.subtask_id:
					plan.subtask_id.sudo().write({
						'is_postpone': vals['is_postpone']
					})
				elif plan.is_delivery and plan.picking_id:
					plan.picking_id.sudo().write({
						'is_postpone': vals['is_postpone']
					})
			if 'postpone_reason' in vals:
				if plan.is_installation and plan.subtask_id:
					plan.subtask_id.sudo().write({
						'postpone_reason': vals['postpone_reason']
					})
				elif plan.is_delivery and plan.picking_id:
					plan.picking_id.sudo().write({
						'postpone_reason': vals['postpone_reason']
					})
			if 'installer_ids' in vals and plan.subtask_id:
				plan.subtask_id.sudo().with_context(skip_sync_subtask=True).write({
					'user_ids': vals['installer_ids']
				})
			subtask_date_types = ['installation', 'leveling', 'screeding', 'dismantle', 'clear']
			order_date_types = ['touch_up', 'repair']

			new_date_type = vals.get('date_type')
			if new_date_type and plan.is_order:
				subtask_allowed_types = [key for key, _ in self.env['xf.project.subtask']._fields['date_type'].selection]
				if new_date_type in subtask_allowed_types and not plan.task_id:
					raise ValidationError("Cannot change Date Type for Order Planning (Touch Up / Repair) to subtask date type.")

			if new_date_type and new_date_type != plan.date_type:
				old_date_type = plan.date_type
				if not plan.is_delivery and new_date_type == 'delivery':
					raise ValidationError("Delivery Date Type only allowed for Delivery Planning.")
				company = self.env.company
				if plan.role_id and plan.role_id.id == company.book_role_id.id:
					raise ValidationError("Cannot change Date Type for Booked Planning.")
				if new_date_type in order_date_types and not plan.sale_id:
					raise ValidationError("Touch Up / Repair Date Type only allowed for Sales Order Planning.")
				if new_date_type in order_date_types and plan.sale_id:
					if new_date_type == 'touch_up' and not plan.sale_id.is_touch_up_order and not plan.task_id:
						raise ValidationError("Touch Up only allowed for Touch Up Sales Order.")
					if new_date_type == 'repair' and not plan.sale_id.is_repair_order and not plan.task_id:
						raise ValidationError("Repair only allowed for Repair Sales Order.")

			if new_date_type and plan.task_id:
				subtask_allowed_types = [key for key, _ in self.env['xf.project.subtask']._fields['date_type'].selection]
				if new_date_type not in subtask_allowed_types:
					raise ValidationError(
						"Cannot change Date Type to '%s' when date type is not compatible with Subtask." % new_date_type
					)

			if (
				new_date_type
				and new_date_type != plan.date_type
				and new_date_type != 'delivery'
				and new_date_type in subtask_date_types
			):
				subtask = plan.subtask_id
				if not subtask:
					subtask = self.env['xf.project.subtask'].sudo().search([
						('planning_id', '=', plan.id),
					], limit=1)
				if subtask:
					subtask.with_context(skip_sync_subtask=True).write({
						'date_type': new_date_type,
					})

			date_field_map = {
				'installation': 'reschedule_date',
				'leveling': 'leveling_date',
				'screeding': 'screeding_date',
				'dismantle': 'dismantle_date',
				'delivery': 'scheduled_date',
				'clear': 'clear_rubbish_date'
			}
			reason = self.env['xf.reason.list.master'].search([('is_default','=',True)], limit=1)
			if plan.is_installation and vals.get('start_datetime') and plan.subtask_id and plan.task_id and not self.env.context.get('skip_subtask_sync'):
				# previous_subtask = plan.subtask_id
				# new_start_dt = fields.Datetime.to_datetime(vals['start_datetime'])
				
				# import pytz
				# user_tz = pytz.timezone(self.env.user.tz or 'UTC')
				# new_local_date = pytz.utc.localize(new_start_dt).astimezone(user_tz).date()

				# old_user_id = plan.user_id.id
				# target_user_id = plan.user_id.id
				# if vals.get('user_id'):
				# 	target_user_id = vals['user_id']
				# elif vals.get('resource_id'):
				# 	res_rec = self.env['resource.resource'].sudo().browse(vals['resource_id'])
				# 	target_user_id = res_rec.user_id.id if res_rec.user_id else target_user_id

				# destination_subtask = plan.task_id.xf_project_subtask_ids.filtered(
				# 	lambda x: x.id != previous_subtask.id
				# 	and x.date_type == plan.date_type
				# 	and x.date_deadline
				# 	and pytz.utc.localize(x.date_deadline).astimezone(user_tz).date() == new_local_date
				# )[:1]

				# # ---------------------------------------------------------
				# # CASE 1 : destination subtask exists
				# # ---------------------------------------------------------
				# if destination_subtask:
				# 	if hasattr(destination_subtask, 'action_cancel'):
				# 		destination_subtask.action_cancel()

				# 	dest_update_vals = {
				# 		'user_ids': [(4, target_user_id)],
				# 		'planning_ids': [(4, plan.id)],
				# 		'date_deadline': vals['start_datetime']
				# 	}
				# 	if not destination_subtask.planning_id:
				# 		dest_update_vals['planning_id'] = plan.id

				# 	destination_subtask.write(dest_update_vals)

				# 	if hasattr(destination_subtask, 'action_post'):
				# 		destination_subtask.action_post()

				# 	# move planning FIRST
				# 	plan.write({
				# 		'subtask_id': destination_subtask.id,
				# 		'state': 'published'
				# 	})

				# # ---------------------------------------------------------
				# # CASE 2 : destination subtask not exists
				# # ---------------------------------------------------------
				# else:
				# 	new_subtask = self.with_context(create_from_planning=True, multiple_user=(len(previous_subtask.user_ids) > 1)).create_subtask_from_planning(
				# 		plan.task_id,
				# 		fields.Datetime.to_datetime(vals['start_datetime']),
				# 		plan.date_type,
				# 		plan.name,
				# 		self.env['res.users'].browse(target_user_id),
				# 		plan
				# 	)

				# 	if new_subtask:
				# 		plan.write({
				# 			'subtask_id': new_subtask.id,
				# 			'state': 'published'
				# 		})
				# 		new_subtask.write({
				# 			'planning_ids': [(4, plan.id)],
				# 			'planning_id': plan.id
				# 		})

				# # ---------------------------------------------------------
				# # remove installer from previous subtask
				# # ---------------------------------------------------------
				# if previous_subtask and previous_subtask.exists():
				# 	if hasattr(previous_subtask, 'action_cancel'):
				# 		previous_subtask.action_cancel()

				# 	prev_update_vals = {
				# 		'user_ids': [(3, old_user_id)],
				# 		'planning_ids': [(3, plan.id)]
				# 	}
				# 	if previous_subtask.planning_id and previous_subtask.planning_id.id == plan.id:
				# 		other_plan = previous_subtask.planning_ids.filtered(lambda p: p.id != plan.id)
				# 		prev_update_vals['planning_id'] = other_plan[0].id if other_plan else False

				# 	previous_subtask.with_context(bypass_installer=True).write(prev_update_vals)

				# 	if hasattr(previous_subtask, 'action_post'):
				# 		previous_subtask.with_context(bypass_installer=True).action_post()

				# 	# delete only if truly empty AND planning moved
				# 	if not previous_subtask.user_ids and plan.subtask_id.id != previous_subtask.id:
				# 		previous_subtask.with_context(special_unlink=True).unlink()

				field_name = date_field_map.get(plan.date_type)
				if field_name:
					wiz = self.env['xf.reschedule.reason.wizard']\
						.sudo()\
						.with_context(
							reschedule_type='installation',
							active_model='project.task',
							active_id=plan.task_id.id
						).create({
							'date_type': plan.date_type,
							field_name: vals['start_datetime'],
							'reason_id': reason.id,
						})

					wiz.sudo().action_submit_reason()
					plan.subtask_id.write({'date_deadline': vals['start_datetime']})

			# Do not run delivery reschedule wizard on done/cancelled pickings: gantt drag should only
			# move the planning.slot; syncing DO/SO for completed transfers is invalid and can cause
			# inconsistent data or extra planning records.
			if plan.is_delivery and vals.get('start_datetime') and plan.picking_id.scheduled_date and fields.Datetime.to_datetime(vals['start_datetime']).date() != plan.picking_id.scheduled_date.date() and plan.picking_id and plan.picking_id.state not in ('done', 'cancel') and not self.env.context.get('skip_reschedule_wizard') and not self.env.context.get('reschedule_reason'):
				wiz = self.env['xf.reschedule.reason.wizard']\
					.sudo()\
					.with_context(
						reschedule_type='delivery',
						active_model='stock.picking',
						active_id=plan.picking_id.id
					).create({
						'date_type': plan.date_type,
						'reschedule_date': fields.Datetime.to_datetime(vals['start_datetime']),
						'reason_id': reason.id,
				})
				wiz.sudo().action_submit_reason()

			book_colour = self.env.company.book_role_id
			picking_done_or_cancel = plan.picking_id and plan.picking_id.state in ('done', 'cancel')
			if (
				vals.get('start_datetime')
				and plan.sale_id
				and plan.role_id.id == book_colour.id
				and not picking_done_or_cancel
			):
				date_field_map = {
					'installation': 'installation_date',
					'leveling': 'leveling_date',
					'screeding': 'screeding_date',
					'dismantle': 'dismantle_date',
					'delivery': 'delivery_date',
					'clear': 'clear_rubbish_date'
				}
				field_name = date_field_map.get(plan.date_type)
				if field_name:
					plan.sale_id.sudo().with_context(skip_planning_onchange_sale=True).write({field_name: vals['start_datetime']})
					if field_name == 'installation_date':
						plan.sale_id.sudo().with_context(skip_planning_onchange_sale=True).write({'installation_date_to': False})

			# # In planning.py
			# if vals.get('resource_id') and plan.resource_id and plan.resource_id.id != vals['resource_id'] and plan.task_id and plan.subtask_id:
			# 	if not self.env.context.get('skip_resource_sync'):
			# 		new_resource = self.env['resource.resource'].browse(vals['resource_id'])
			# 		new_user = new_resource.user_id
			# 		old_user = plan.resource_id.user_id
					
			# 		plan.subtask_id.with_context(skip_resource_sync=True).write({  # ← ADD CONTEXT
			# 			'user_ids': [
			# 				(3, old_user.id),
			# 				(4, new_user.id),
			# 			]
			# 		})


		res = super().write(vals)

		if 'subtask_driver_id' in vals and not self.env.context.get('skip_driver_sync'):
			for plan in self:
				if plan.subtask_id:
					plan.subtask_id.sudo().with_context(skip_driver_sync=True).write({
						'driver_id': vals['subtask_driver_id']
					})

		# Gantt: after row/resource or user change, sync subtask.driver_id from the slot (installation only).
		# Run after super().write so resource_id/user_id match DB; prefer resource row user over vals['user_id']
		# when both are sent (avoids stale user_id).
		if (_gantt_reassigns_row and not self.env.context.get('skip_driver_sync')):
			for plan in self:
				if (not plan.subtask_id):
					continue

				new_user_id = False
				if 'resource_id' in vals:
					if plan.resource_id and plan.resource_id.user_id:
						new_user_id = plan.resource_id.user_id.id
					elif plan.user_id:
						new_user_id = plan.user_id.id
				elif 'user_id' in vals and plan.user_id:
					new_user_id = plan.user_id.id
				if not new_user_id:
					continue

				current_driver_id = plan.subtask_id.driver_id.id if plan.subtask_id.driver_id else False

				if current_driver_id != new_user_id:
					plan.subtask_id.sudo().with_context(skip_driver_sync=True).write({
						'driver_id': new_user_id,
					})
					plan.sudo().with_context(skip_subtask_sync=True, skip_driver_sync=True).write({
						'subtask_driver_id': new_user_id
					})

		if plan.is_delivery and plan.picking_id and vals.get('resource_id') and plan.resource_id.user_id.id != plan.picking_id.driver_id.id:
			for plan in self:
				resource = self.env['resource.resource'].browse(vals.get('resource_id'))
				if resource and resource.user_id:
					wizard = self.env['xf.reassign.wizard'].with_context(active_id=plan.picking_id.id, active_model='stock.picking', reassign_type='driver').sudo().create({
						'driver_id': resource.user_id.id,
					})
					wizard.action_submit_reassign()

		return res

	@api.model
	def create(self, vals):
		if vals.get('is_manual_creation') is True:
			vals.update({
				'task_id': False,
				'installer_ids': [(5, 0, 0)],
				'subtask_driver_id': False,
				'is_delivery': False,
				'is_installation': False,
				'is_order': False,
				'picking_id': False,
				'allocated_hours': False,
				'state': 'published',
			})
			
			self = self.sudo()
			res = super().create(vals)
			return res

		if vals.get('task_id'):
			vals['is_manual'] = True

		self = self.sudo()
		res = super().create(vals)

		if res.is_installation and res.date_type == 'delivery':
			raise ValidationError("Invalid Data: Delivery type is not allowed for Installation records.")

		if res.is_manual and res.task_id:
			if res.date_type == 'delivery' and res.is_installation:
				raise ValidationError("You cannot select delivery type in installation. Please select another type.")

			date_types = res.task_id.xf_project_subtask_ids.mapped('date_type')
			
			is_from_subtask = self._context.get('is_from_subtask', False)
			is_from_confirm = self._context.get('confirm_sales_order', False)
			create_planning = self._context.get('create_planning', False)
			
			match_count = 0
			existing_subtask = False

			for subtask in res.task_id.xf_project_subtask_ids:
				start_datetime = res.start_datetime.strftime('%d/%m/%Y') if res.start_datetime else False
				date_deadline = subtask.date_deadline.strftime('%d/%m/%Y') if subtask.date_deadline else False
				
				if res.date_type == subtask.date_type and start_datetime == date_deadline:
					match_count += 1
					existing_subtask = subtask
					
			if match_count > 0:
				if (is_from_subtask or is_from_confirm or create_planning) and match_count == 1:
					pass 
				else:
					raise ValidationError(
						"Sorry, date type '%s' is exist for %s. Please select another type."
						% (res.date_type, res.task_id.name)
					)

			if not is_from_subtask:
				if match_count == 0:
					new_subtask = self.with_context(create_from_planning=True).create_subtask_from_planning(
						res.task_id,
						res.start_datetime,
						res.date_type,
						res.name,
						res.installer_ids,
						res
					)
					if new_subtask:
						new_subtask.write({
							'is_postpone': res.is_postpone,
							'postpone_reason': res.postpone_reason,
						})
						res.subtask_id = new_subtask.id
						res.state = 'published'
						target_subtask = new_subtask
				
				elif match_count == 1 and existing_subtask:
					res.subtask_id = existing_subtask.id
					res.state = 'published'
					target_subtask = existing_subtask
			else:
				res.state = 'published'
				if res.subtask_id:
					target_subtask = res.subtask_id
				elif existing_subtask:
					target_subtask = existing_subtask

			if target_subtask and hasattr(target_subtask, 'driver_id') and target_subtask.driver_id:
				res.subtask_driver_id = target_subtask.driver_id.id

			if res.date_type:
				sale_order = res.sale_id or (res.task_id.sale_line_id.order_id if res.task_id else False)
				if sale_order and sale_order.is_touch_up_order:
					correct_role = self.env['planning.role'].sudo().search([('date_type', '=', 'touch_up')], limit=1)
				elif sale_order and sale_order.is_repair_order:
					correct_role = self.env['planning.role'].sudo().search([('date_type', '=', 'repair')], limit=1)
				else:
					correct_role = self.env['planning.role'].sudo().search([('date_type', '=', res.date_type)], limit=1)
				if correct_role:
					res.with_context(skip_role_sync=True).write({'role_id': correct_role.id})
					
			target_user_id = False

			target_user_id = False
			if res.task_id and res.subtask_driver_id:
				target_user_id = res.subtask_driver_id.id
			elif res.user_id:
				target_user_id = res.user_id.id

			if target_user_id:
				resource_id = self.env['resource.resource'].sudo().search([
					('user_id', '=', target_user_id)
				], limit=1)
				
				if resource_id:
					res.with_context(skip_role_sync=True).write({
						'resource_id': resource_id.id
					})
		return res
		
	@api.model
	def _format_datetime_to_user_tz(self, datetime_without_tz, record_env, tz=None, lang_code=False):
		return format_datetime(record_env, datetime_without_tz, tz=tz, dt_format='short', lang_code=lang_code)

	def action_view_details(self):
		self.ensure_one()
		
		res_model = False
		res_id = False
		name = ''

		if self.is_delivery and self.picking_id:
			res_model = 'stock.picking'
			res_id = self.picking_id.id
			name = 'Delivery Order'
		elif self.is_installation and self.task_id:
			res_model = 'project.task'
			res_id = self.task_id.id
			name = 'Project Task'
		elif self.is_order and self.sale_id:
			res_model = 'sale.order'
			res_id = self.sale_id.id
			name = 'Sale Order'

		if res_model and res_id:
			return {
				'name': name,
				'type': 'ir.actions.act_window',
				'res_model': res_model,
				'res_id': res_id,
				'view_mode': 'form',
				'views': [[False, 'form']], 
				'target': 'current',
			}
			
		raise UserError("No related Delivery or Task found for this slot.")

	def action_split_combine(self):
		self.ensure_one()
		if not self.sale_id:
			raise UserError("This slot is not linked to any Sales Order.")

		action = self.sale_id.action_view_delivery()
		
		return action
	
	def action_open_send_instruction(self):
		self.ensure_one()
		return {
			'type': 'ir.actions.act_window',
			'name': "Send Instruction",
			'res_model': 'xf.send.instruction.wizard',
			'view_mode': 'form',
			'views': [(False, 'form')],
			'target': 'new',
			'context': {'default_sale_id': self.sale_id.id,},
		}
	
	@api.depends_context('uid')
	@api.depends('installer_ids')
	def _compute_subtask_installers(self):
		for reg in self:
			user_types = self.env.user.xf_user_type_ids.mapped('type')
			installers = reg.installer_ids
			if ('driver' in user_types or 'installer' in user_types) and 'admin' not in user_types:
				installers = reg.installer_ids.filtered(lambda x: x.subcon.code != 'EXTERNAL')

			names = sorted(installers.mapped('name'))
			reg.subtask_user_installers_name = ", ".join(names) if names else "-"

	@api.depends('subtask_id', 'subtask_id.driver_id')
	def _compute_subtask_driver_name(self):
		for reg in self:
			driver = reg.subtask_id.driver_id if reg.subtask_id else False
			reg.subtask_driver_name = driver.name if driver else False

	@api.depends_context('uid')
	@api.depends('installer_ids')
	def _compute_installer_name(self):
		for reg in self:
			user_types = self.env.user.xf_user_type_ids.mapped('type')
			installers = reg.installer_ids
			if ('driver' in user_types or 'installer' in user_types) and 'admin' not in user_types:
				installers = reg.installer_ids.filtered(lambda x: x.subcon.code != 'EXTERNAL')

			names = sorted(installers.mapped('name'))
			reg.installer_name = ", ".join(names) if names else "-"


	@api.depends('task_id', 'task_id.jobsite_address')
	def _compute_xf_jobsite_address_id(self):
		for record in self:
			if record.task_id and record.task_id.jobsite_address:
				addr_text = record.task_id.jobsite_address.strip()
				addr_rec = self.env['xf.jobsite.address'].sudo().get_or_create_address(addr_text)
				
				record.xf_jobsite_address_id = addr_rec.id
			else:
				record.xf_jobsite_address_id = False		

	def action_set_bring_together(self):
		self.ensure_one()
		bring_together_line_ids_array = []

		if self.sale_id:
			for sol in self.sale_id.order_line.filtered(
				lambda l: l.product_template_id.detailed_type == 'product'
			):
				reference_uom_id = sol.product_uom.category_id.uom_ids.filtered(
					lambda x: x.uom_type == 'reference'
				)[:1]
				bring_together_line_ids_array.append((0, 0, {
					'is_bring_together': sol.is_bring_together,
					'sale_order_line_id': sol.id,
					'product_tmpl_id': sol.product_template_id.id,
					'quantity': sol.product_uom_qty,
					'uom_id': sol.product_uom.id,
					'quantity_reference': sol.product_uom._compute_quantity(
						sol.product_uom_qty, reference_uom_id
					),
					'uom_reference_id': reference_uom_id.id,
					'bring_together_quantity': sol.bring_together_quantity,
					'default_subtask_id': self.subtask_id.id if self.subtask_id else False,
					'xf_project_subtask_ids': [(6, 0, sol.xf_project_subtask_ids.ids)],
				}))

		wizard_vals = {
			'xf_sale_order_bring_together_line_wiz_ids': bring_together_line_ids_array,
			'planning_id': self.id,
			'sale_order_id': self.sale_id.id if self.sale_id else False,
			'task_id': self.task_id.id if self.task_id else False,
		}

		bring_together_wizard = self.env['xf.sale.order.bring.together.wizard'].create(wizard_vals)

		return {
			'type': 'ir.actions.act_window',
			'name': 'Bring Together',
			'res_model': 'xf.sale.order.bring.together.wizard',
			'view_mode': 'form',
			'target': 'new',
			'views': [(False, 'form')],
			'res_id': bring_together_wizard.id,
		}

	@api.depends('sale_id.order_line', 'sale_id.order_line.product_id.xf_show_product_in_scheduler', 'sale_id.order_line.product_uom_qty', 'sale_id.order_line.product_uom')
	def _compute_service_product_info(self):
		for slot in self:
			display_parts = []
			if slot.sale_id:
				relevant_lines = slot.sale_id.order_line.filtered(
					lambda l: l.product_id.xf_show_product_in_scheduler
				)
				
				for line in relevant_lines:
					name = line.product_id.name or ''
					
					qty = line.product_uom_qty
					qty_str = f"{int(qty)}" if qty % 1 == 0 else f"{qty}"
					
					uom_name = line.product_uom.name or ''
					
					display_parts.append(f"{name} ({qty_str} {uom_name})")
			
			slot.service_product_info = ", ".join(display_parts) if display_parts else ""

	@api.onchange('user_id')
	def _onchange_user_id(self):
		if self.user_id:
			self.subtask_driver_id = self.user_id