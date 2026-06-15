from odoo import fields, api, models, _
from odoo.exceptions import UserError, ValidationError
from dateutil.relativedelta import relativedelta

class XfProjectSubtask(models.Model):
	_name = 'xf.project.subtask'
	_description = 'Xingfloor Project Sub-task'

	name = fields.Char('Title')
	user_ids = fields.Many2many('res.users', 'project_task_subtask_rel', 'project_task_id', 'subtask_id', string='Installers')
	project_task_id = fields.Many2one('project.task', ondelete="cascade", string="Project Task")
	task_sale_order_id = fields.Many2one(
		'sale.order',
		string='Task Sale Order',
		compute='_compute_task_sale_order_id',
		store=True,
		readonly=True,
	)
	progress = fields.Float('Progress', compute='_compute_progress', store=True)
	date_deadline = fields.Datetime('Deadline')
	date_deadline_to = fields.Datetime('Deadline')
	state = fields.Selection([
		('new', 'New'),
		('in_progress', 'In Progress'),
		('partial', 'Partially Done'),
		('cancel', 'Cancelled'),
		('continue', 'Continue'),
		('done', 'Done'),
	], string="Status", default='in_progress', compute="_compute_status", store=True)
	xf_project_subtask_line_ids = fields.One2many('xf.project.subtask.line', 'xf_project_subtask_id')
	date_type = fields.Selection([
		('installation', 'Installation'),
		('leveling', 'Leveling'),
		('screeding', 'Screeding'),
		('dismantle', 'Dismantle'),
		('clear', 'Clear Rubbish'),
	], string="Date Type", default=False)
	is_continue_next_time = fields.Boolean('Continue Next Time?')
	planning_id = fields.Many2one('planning.slot', 'Planning')
	planning_ids = fields.Many2many('planning.slot')
	is_bring_together = fields.Boolean('Bring Together')
	xf_sale_order_line_ids = fields.Many2many(
		'sale.order.line',
		'xf_project_subtask_sale_order_line_rel',
		'subtask_id',
		'sale_order_line_id',
		string='Sale Order Lines',
		domain="[('order_id', '=', task_sale_order_id)]",
	)
	is_postpone = fields.Boolean(string="Is Postpone", tracking=True)
	postpone_reason = fields.Text(string="Postpone Reason", tracking=True)
	driver_id = fields.Many2one('res.users', "Driver", tracking=True)
	driver_domain = fields.Many2many(
		'res.users',
		compute='_compute_driver_domain',
		string='Available Driver',
	)

	@api.depends('date_deadline', 'project_task_id.delivery_date')
	def _compute_driver_domain(self):
		Users = self.env['res.users'].sudo()
		for rec in self:
			ref_date = rec.date_deadline or (
				rec.project_task_id.delivery_date if rec.project_task_id else False
			)
			rec.driver_domain = Users.get_available_users('driver', ref_date)

	@api.depends('project_task_id', 'project_task_id.sale_order_id')
	def _compute_task_sale_order_id(self):
		for rec in self:
			rec.task_sale_order_id = rec.project_task_id.sale_order_id

	@api.constrains('xf_sale_order_line_ids', 'project_task_id')
	def _check_sale_order_lines_match_task(self):
		for rec in self:
			task_so = rec.project_task_id.sale_order_id
			if not task_so or not rec.xf_sale_order_line_ids:
				continue
			invalid = rec.xf_sale_order_line_ids.filtered(lambda l: l.order_id != task_so)
			if invalid:
				raise ValidationError(
					_("Sale order lines on subtask %(sub)s must belong to the task's sales order %(so)s.")
					% {'sub': rec.display_name or rec.id, 'so': task_so.display_name}
				)

	def _sync_linked_planning_from_driver(self):
		"""When subtask driver_id changes, move linked planning shifts to that user's resource row."""
		if self.env.context.get('skip_sync_planning_from_subtask_driver'):
			return
		Resource = self.env['resource.resource'].sudo()
		for sub in self:
			plannings = sub.planning_id | sub.planning_ids
			if not plannings:
				continue
			driver = sub.driver_id
			write_vals = {}
			if driver:
				res = Resource.search([('user_id', '=', driver.id)], limit=1)
				if res:
					write_vals['resource_id'] = res.id
				write_vals['user_id'] = driver.id
			else:
				write_vals['resource_id'] = False
				write_vals['user_id'] = False
			plannings.with_context(
				skip_sync_subtask=True,
				skip_driver_sync=True,
			).sudo().write(write_vals)

	def write(self, vals):
		for sub in self:
			if sub.is_continue_next_time and (vals.get('date_type') or vals.get('date_deadline')):
				sub.is_continue_next_time = False

		res = super(XfProjectSubtask, self).write(vals)

		if 'is_postpone' in vals and not self.env.context.get('skip_sync'):
			self.project_task_id._update_parent_postpone_status()

		for sub in self:
			if 'is_postpone' in vals:
				plannings = sub.planning_id | sub.planning_ids
				if plannings:
					plannings.sudo().with_context(skip_sync_subtask=True).write({
						'is_postpone': vals['is_postpone']
					})

			if 'postpone_reason' in vals:
				plannings = sub.planning_id | sub.planning_ids
				if plannings:
					plannings.sudo().with_context(skip_sync_subtask=True).write({
						'postpone_reason': vals['postpone_reason']
					})

			if vals.get('user_ids') and not self.env.context.get('create_planning'):
				exist_users = sub.xf_project_subtask_line_ids.mapped('user_id').ids
				new_users = sub.user_ids.filtered(lambda x: x.id not in exist_users) 
				for user in new_users:
					self.env['xf.project.subtask.line'].create({
						'user_id': user.id,
						'state': 'in_progress',
						'xf_project_subtask_id': sub.id
					})

				current_users = sub.user_ids.ids
				remove_user_ids = set(exist_users) - set(current_users)
				lines_cant_remove = sub.xf_project_subtask_line_ids.filtered(
					lambda l: l.user_id.id in remove_user_ids and l.set_done
				)
				if lines_cant_remove:
					raise ValidationError("You cannot remove an installer who has already completed the job.")
					
				lines_to_remove = sub.xf_project_subtask_line_ids.filtered(
					lambda l: l.user_id.id in remove_user_ids
				)
				lines_to_remove.unlink()

				# Generate subtask planning slots on late assignment
				if sub.user_ids and not sub.planning_id and not self.env.context.get('create_from_planning'):
					start_dt = sub.date_deadline or (sub.project_task_id.delivery_date if sub.project_task_id else False) or fields.Datetime.now()
					sub.create_subtask_planning(sub, sub.project_task_id, start_dt, sub.user_ids)


			if vals.get('user_ids') and sub.user_ids and sub.planning_id and not self.env.context.get('create_planning'):
				installers = sub.user_ids.ids
				plannings = sub.planning_ids | sub.planning_id

				if plannings:
					plannings.with_context(skip_resource_sync=True).sudo().write({
						'installer_ids': [(6, 0, installers)]
					})
				# installers = installers.sorted(key=lambda u: u.id)
				# plannings = plannings.sorted(key=lambda p: p.id)

				# for i, installer in enumerate(installers):
				# 	if i < len(plannings):
				# 		employee = self.env['hr.employee'].sudo().search([
				# 			('user_id', '=', installer.id),
				# 			('company_id', '=', self.env.company.id)
				# 		], limit=1)

				# 		resource = employee.resource_id if employee else False
				# 		plannings[i].with_context(skip_resource_sync=True).write({
				# 			'installer_ids': installer.ids,
				# 		})
						
				# if len(installers) > len(plannings):
				# 	for installer in installers[len(plannings):]:
				# 		new_planning = sub.planning_id.sudo().copy({
				# 			'installer_ids': installer.id,
				# 			'state': 'draft',
				# 		})
				# 		plannings |= new_planning

				# elif len(plannings) > len(installers):
				# 	extra_plannings = plannings[len(installers):]
				# 	extra_plannings.unlink()
				# 	plannings -= extra_plannings
				# sub.planning_ids = plannings


			if vals.get('date_deadline') and sub.date_deadline and sub.planning_id:
				sub.planning_id.with_context(skip_sync_subtask=True).sudo().write({
					'start_datetime': sub.date_deadline,
					'end_datetime': sub.date_deadline + relativedelta(hours=2)
				})

		if 'driver_id' in vals and not self.env.context.get('skip_sync_planning_from_subtask_driver'):
			self._sync_linked_planning_from_driver()
		return res

	def create_subtask_planning(self, subtask, task, start_datetime, user):
		company = self.env.company
		start_datetime = start_datetime
		end_datetime = start_datetime + relativedelta(hours=2)

		sale_order = task.sale_line_id.order_id
		if sale_order.is_touch_up_order:
			role = self.env['planning.role'].sudo().search([('date_type', '=', 'touch_up')], limit=1)
		elif sale_order.is_repair_order:
			role = self.env['planning.role'].sudo().search([('date_type', '=', 'repair')], limit=1)
		else:
			role = self.env['planning.role'].sudo().search([('date_type', '=', subtask.date_type)], limit=1)
		role_id = role.id if role else company.installer_role_id.id


		planning = self.env['planning.slot'].sudo().with_context(is_from_subtask=True).create({
			'start_datetime': start_datetime,
			'end_datetime': end_datetime,
			'installer_ids': user.ids,
			'sale_id': task.sale_line_id.order_id.id,
			'task_id': task.id,
			'subtask_id': subtask.id,
			'is_installation': True,
			'role_id': role_id,
			'state': 'published',
			'date_type': subtask.date_type,
			'is_postpone': subtask.is_postpone,
		})
		planning.sudo().write({
			'customer_id': task.partner_id.id,
			'role_id': role_id,
		})
		planning.sudo().onchange_task()
		planning.sudo().write({'role_id': role_id})
		subtask.sudo().write({'planning_id': planning.id, 'planning_ids': planning.ids})
		return

	@api.model
	def create(self, vals):
		res = super(XfProjectSubtask, self).create(vals)

		if not self.env.context.get('skip_sync'):
			res.project_task_id._update_parent_postpone_status()

		for line in res:
			line.action_post()
			if line.id and not self.env.context.get('create_from_planning') and not self.env.context.get('assign_schedule'):
				planning_exist = self.env['planning.slot'].sudo().search([('subtask_id','=',line.id)], limit=1)
				if not planning_exist:
					line.create_subtask_planning(line, line.project_task_id, line.date_deadline, line.user_ids)

		if 'driver_id' in vals and not self.env.context.get('skip_sync_planning_from_subtask_driver'):
			res._sync_linked_planning_from_driver()
		return res


	@api.onchange('date_type')
	def onchange_date_type(self):
		if self.date_type == 'installation':
			self.date_deadline = self.project_task_id.installation_date
			self.date_deadline_to = self.project_task_id.installation_date_to
		if self.date_type == 'leveling':
			self.date_deadline = self.project_task_id.leveling_date
			self.date_deadline_to = False
		if self.date_type == 'screeding':
			self.date_deadline = self.project_task_id.screeding_date
			self.date_deadline_to = False
		if self.date_type == 'dismantle':
			self.date_deadline = self.project_task_id.dismantle_date
			self.date_deadline_to = False
		if self.date_type == 'clear':
			self.date_deadline = self.project_task_id.clear_rubbish_date
			self.date_deadline_to = False


	@api.depends('xf_project_subtask_line_ids.is_done')
	def _compute_progress(self):
		for record in self:
			lines = record.xf_project_subtask_line_ids
			total = len(lines)
			if total > 0:
				done = len(lines.filtered(lambda l: l.is_done))
				record.progress = (done / total) * 100.0
			else:
				record.progress = 0.0

	@api.depends('progress', 'xf_project_subtask_line_ids')
	def _compute_status(self):
		for record in self:
			if record.progress > 0 and record.progress < 100:
				record.state = 'partial'
			elif record.progress == 100:
				record.state = 'done'
			else:
				record.state = 'in_progress'

				
		project_tasks = self.mapped('project_task_id')
		for task in project_tasks:
			subtasks = task.xf_project_subtask_ids
			if subtasks and all(st.state == 'done' for st in subtasks):
				task.state = '1_done'
			else:
				task.state = '01_in_progress'



	def unlink(self):
		for data in self:
			if not self.env.context.get('delete_from_planning'):
				if data.project_task_id.state == '1_done':
					raise ValidationError("This work order already done.")

				if data.progress == 100:
					raise ValidationError("This installer assignment has been fully done.")
				if data.state not in ['cancel','new'] and data.xf_project_subtask_line_ids:
					raise ValidationError("Please cancel it first!")

			if data.planning_id and not self.env.context.get('special_unlink') and not self.env.context.get('delete_from_planning'):
				plannings = self.env['planning.slot'].sudo().search([('subtask_id','=',data.id)])
				for plan in plannings:
					plan.with_context(delete_from_subtask=True).sudo().unlink()
		return super().unlink()

	def action_cancel(self):
		if self.project_task_id.state == '1_done':
			raise ValidationError("This work order already done.")

		if self.progress == 100:
			raise ValidationError("This installer assignment has been fully done.")
		self.with_context(action_cancel=True).write({'state': 'cancel'})
		self.update({'xf_project_subtask_line_ids': False})
		return

	def action_post(self):
		if self.project_task_id.state == '1_done':
			raise ValidationError("This work order already done.")

		if self.is_continue_next_time and self.state == 'continue':
			self.is_continue_next_time = False

		xf_project_subtask_line_ids = []
		for user in self.user_ids:
			subtask_line = self.env['xf.project.subtask.line'].create({
				'user_id': user.id,
				'state': 'in_progress',
				'xf_project_subtask_id': self.id
			})
			

	def action_view_installer_status(self):
		for user in self.xf_project_subtask_line_ids:
			if user.is_done:
				user.set_done = True
		return {
			"type": "ir.actions.act_window",
			"name": 'Installer Status',
			"context": {'form_view_ref': 'xingfloor_custom.xingfloor_project_subtask_form'},
			"res_model": "xf.project.subtask",
			"view_mode": "form",
			"target": "new",
			"res_id": self.id
		}

	def action_confirm_status(self):
		# if self.progress == 100:
		# 	raise ValidationError("Sorry, the job is fully done!")

		for user in self.xf_project_subtask_line_ids:
			user.is_done = user.set_done
		return

class XfProjectSubtaskLine(models.Model):
	_name = 'xf.project.subtask.line'
	_description = 'Xingfloor Project Sub-task Line'

	name = fields.Char('Name', related="user_id.name")
	user_id = fields.Many2one('res.users', 'Installer')
	state = fields.Selection([
		('new', 'New'),
		('in_progress', 'In Progress'),
		('partial', 'Partially Done'),
		('cancel', 'Cancelled'),
		('done', 'Done'),
	], string="Status", default='new')
	xf_project_subtask_id = fields.Many2one('xf.project.subtask')
	status_icon = fields.Html(string='Status Icon', compute='_compute_status_icon', store=True, sanitize=False)
	set_done = fields.Boolean('Set Done')
	is_done = fields.Boolean('Is Done')

	@api.depends('state')
	def _compute_status_icon(self):
		for record in self:
			if record.state == 'done':
				record.status_icon = '<i class="fa fa-check text-success text-left custom-status-icon" ></i>'
			else:
				record.status_icon = '<i class="fa fa-check text-info text-grey text-left custom-status-icon"></i>'

	def action_update_installer_status(self):
		self.set_done = True
		return {
			"type": "ir.actions.act_window",
			"name": 'Installer Status',
			"context": {'form_view_ref': 'xingfloor_custom.xingfloor_project_subtask_form'},
			"res_model": "xf.project.subtask",
			"view_mode": "form",
			"target": "new",
			"res_id": self.xf_project_subtask_id.id
		}

	def action_cancel_installer_status(self):
		self.set_done = False
		return {
			"type": "ir.actions.act_window",
			"name": 'Installer Status',
			"context": {'form_view_ref': 'xingfloor_custom.xingfloor_project_subtask_form'},
			"res_model": "xf.project.subtask",
			"view_mode": "form",
			"target": "new",
			"res_id": self.xf_project_subtask_id.id
		}


