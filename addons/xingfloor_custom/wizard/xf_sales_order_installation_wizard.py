from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta

class XfSalesOrderInstallationWizard(models.TransientModel):
	_name = "xf.sales.order.installation.wizard"
	_description = "Xingfloor Sales Order Installation Wizard"

	sale_id = fields.Many2one('sale.order', string="Sales Order")
	installer_ids = fields.Many2many('res.users', string='Installer')
	installation_date = fields.Datetime('Installation Date')
	xf_sales_order_installation_line_wiz_ids = fields.One2many('xf.sales.order.installation.line.wizard', 'xf_sales_order_installation_wiz_id')
	reason_id = fields.Many2one('xf.reason.list.master','Reason')
	reschedule_text_reason = fields.Char('Other Reason')
	show_text_reason = fields.Boolean('Show Text Reason', compute="_compute_show_text_reason")
	date_type = fields.Selection([
		('installation', 'Installation'),
		('leveling', 'Leveling'),
		('screeding', 'Screeding'),
		('dismantle', 'Dismantle'),
	], string="Date Type", default=False)

	@api.model
	def default_get(self, fields):
		res = super(XfSalesOrderInstallationWizard, self).default_get(fields)
		context = dict(self._context or {})
		active_id = context.get('active_id')

		sale = self.env[context.get('active_model')].sudo().browse(active_id)

		if sale:
			res.update({ 
				'sale_id' : sale.sale_id.id if context.get('active_model') == 'xf.site.survey' else sale.id,
			})
		
		return res
	
	@api.onchange('installer_ids', 'installation_date')
	def _onchange_installation_lines(self):
		installation_line = []
		existing_task = self.xf_sales_order_installation_line_wiz_ids.mapped('task_id.id')
		sale = self.sale_id

		if sale:
			domain = [('project_task_type', '=', 'installation'), ('sale_order_id', '=', sale.id), ('installer_ids', '!=', False)]

			if self.installation_date:
				domain.append(('installation_date', '!=', self.installation_date))
			
			if self.env.context.get('show_detail'):
				domain.append(('state', 'not in', ['cancel', 'done']))

			tasks_ids = self.env['project.task'].sudo().search(domain)

			tasks_ids = tasks_ids.filtered(lambda task: set(task.installer_ids.ids) != set(self.installer_ids.ids))

			# Filter valid installations dari existing_pick
			valid_existing_task = [task for task in existing_task if task in tasks_ids.ids]

			# Filter record yang tidak terpenuhi dari wizard
			to_remove = self.xf_sales_order_installation_line_wiz_ids.filtered(
				lambda line: line.task_id.id not in valid_existing_task
			)

			# Hapus yang record yang tidak terpenuhi dari wizard
			self.xf_sales_order_installation_line_wiz_ids -= to_remove

			# Tambah task ke wizard
			for task in tasks_ids:
				existing_line = self.xf_sales_order_installation_line_wiz_ids.mapped('task_id').filtered(
					lambda line: line.id == task.id
				)
				if not existing_line:
					# Tambahkan jika belum ada
					lines = {
						'task_id': task.id,
						'installation_date': task.installation_date,
						'installation_date_to': task.installation_date_to,
						'leveling_date': task.leveling_date,
						'screeding_date': task.screeding_date,
						'dismantle_date': task.dismantle_date,
						'installer_ids': task.installer_ids.ids,
						'state': task.state,
					}
					installation_line.append((0, 0, lines))

		self.xf_sales_order_installation_line_wiz_ids = installation_line

		if len(installation_line) == 1:
			self.xf_sales_order_installation_line_wiz_ids.is_selected = True

	@api.depends('reason_id')
	def _compute_show_text_reason(self):
		for record in self:
			if record.reason_id.is_other_reason:
				record.show_text_reason = True
			else:
				record.show_text_reason = False
	
	def get_selected_installation(self):
		selected_installation = self.xf_sales_order_installation_line_wiz_ids.filtered(lambda line: line.is_selected)

		if not selected_installation:
			raise ValidationError(_("You must select at least one installation to proceed."))
		
		return selected_installation
	
	def action_submit_reassign(self):
		selected_installation = self.get_selected_installation()

		for task in selected_installation.task_id:
			if set(task.installer_ids.ids) != set(self.installer_ids.ids):
				task.write({ 'installer_ids': self.installer_ids.ids })
	
	def action_submit_reschedule(self):
		if not self.date_type:
			raise ValidationError("Please select the date type!")

		missing_date = self.xf_sales_order_installation_line_wiz_ids.filtered(lambda x: (self.date_type == 'installation' and not x.installation_date) or (self.date_type == 'leveling' and not x.leveling_date) or (self.date_type == 'screeding' and not x.screeding_date) or (self.date_type == 'dismantle' and not x.dismantle_date))
		if missing_date:
			raise ValidationError("Please fill in the date!")

		selected_installation = self.get_selected_installation()
		is_red = False
		for line in self.xf_sales_order_installation_line_wiz_ids:
			is_red = self._check_red_installation_date(line.installation_date)
		if is_red:
			raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")
		
		reason = f"{self.reason_id.name}. {self.reschedule_text_reason + '.' if self.reschedule_text_reason else ''}"

		if not selected_installation:
			raise ValidationError("Please select the WO to reschedule!")

		for task in selected_installation:
			if self.date_type == 'installation':
				task.task_id.with_context(reschedule_reason=reason).sudo().write({ 'installation_date': task.installation_date, 'installation_date_to': task.installation_date_to})
			elif self.date_type == 'leveling':
				task.task_id.with_context(reschedule_reason=reason).sudo().write({ 'leveling_date': task.leveling_date })
				if task.task_id.xf_project_subtask_ids:
					leveling_subs = task.task_id.xf_project_subtask_ids.filtered(lambda x: x.date_type == 'leveling')
					for sub in leveling_subs:
						sub.write({'date_deadline': task.leveling_date})
				self.sale_id.with_context(skip_planning_onchange_sale=True).write({'leveling_date': selected_installation[0].leveling_date})

			elif self.date_type == 'screeding':
				task.task_id.with_context(reschedule_reason=reason).sudo().write({ 'screeding_date': task.screeding_date })
				screeding_subs = task.task_id.xf_project_subtask_ids.filtered(lambda x: x.date_type == 'screeding')
				for sub in screeding_subs:
					sub.write({'date_deadline': task.screeding_date})
				self.sale_id.with_context(skip_planning_onchange_sale=True).write({'screeding_date': selected_installation[0].screeding_date})

			elif self.date_type == 'dismantle':
				task.task_id.with_context(reschedule_reason=reason).sudo().write({'dismantle_date': task.dismantle_date })
				dismantle_subs = task.task_id.xf_project_subtask_ids.filtered(lambda x: x.date_type == 'dismantle')
				for sub in dismantle_subs:
					sub.write({'date_deadline': task.dismantle_date})
				self.sale_id.with_context(skip_planning_onchange_sale=True).write({'dismantle_date': selected_installation[0].dismantle_date})

	
	def _check_red_installation_date(self, installation_date):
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
		if sale_orders >= max_installation_limit:
			return True
		return False
	
class XfSalesOrderInstallationLineWizard(models.TransientModel):
	_name = 'xf.sales.order.installation.line.wizard'
	_description = 'Xingfloor Sales Order Installation Line Wizard'

	xf_sales_order_installation_wiz_id = fields.Many2one('xf.sales.order.installation.wizard')
	is_selected = fields.Boolean('Selected', default=False)
	task_id = fields.Many2one('project.task', string="Name")
	installation_date = fields.Datetime('Date from')
	installation_date_to = fields.Datetime('Date to')
	leveling_date = fields.Datetime('Leveling Date')
	screeding_date = fields.Datetime('Screeding Date')
	installer_ids = fields.Many2many('res.users', string='Installer')
	state = fields.Selection([
		('00_posted', 'Posted'),
		('01_in_progress', 'In Progress'),
		('02_changes_requested', 'Changes Requested'),
		('03_approved', 'Approved'),
		('04_waiting_normal', 'Waiting'),
		('1_done', 'Done'),
		('1_canceled', 'Canceled'),
	])
	dismantle_date = fields.Datetime('Dismantle Date')

	@api.onchange('installation_date')
	def onchange_installation_date(self):
		if self.installation_date and self.installation_date_to and self.installation_date_to < self.installation_date:
			self.installation_date_to = self.installation_date