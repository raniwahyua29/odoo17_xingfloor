from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError
from dateutil.relativedelta import relativedelta
from markupsafe import Markup
from odoo.exceptions import ValidationError
from datetime import date, timedelta, datetime, time


class XfAssignScheduleWizard(models.TransientModel):
	_name = 'xf.assign.schedule.wizard'
	_description = 'Assign Schedule Wizard'

	line_ids = fields.One2many('xf.assign.schedule.wizard.line', 'wizard_id', string='Schedules')


	def action_save_schedule(self):
		active_model = self.env.context.get('active_model')
		active_id = self.env.context.get('active_id')
		
		if not active_id or not active_model:
			return {'type': 'ir.actions.act_window_close'}

		main_record = self.env[active_model].browse(active_id)
		if active_model == 'xf.lend.soft.reservation.wizard':
			wiz_record = self.env[active_model].browse(active_id)
			main_record = wiz_record.order_id

		field_mapping = {
			'Delivery Date': 'delivery_date',
			'Screeding Date': 'screeding_date',
			'Leveling Date': 'leveling_date',
			'Dismantle Date': 'dismantle_date',
			'Installation Date': 'installation_date',
		}

		vals = {}
		for line in self.line_ids:
			target_field = field_mapping.get(line.type)

			if not self.env.context.get('user_cancel'):
				if not line.selected_date and line.date_type == 'delivery':
					raise UserError(f"Please select a date for {line.type}.")

			if self.env.context.get('user_cancel') == True and not line.selected_date and target_field:
				line.selected_date = main_record[target_field]

			if target_field:
				vals[target_field] = line.selected_date
				
				vals[f"{target_field}_to"] = False

		if vals:
			main_record.write(vals)
			deliveries = main_record.picking_ids.filtered(lambda x: x.picking_type_code == 'outgoing' and x.state not in ['done','cancel'])
			self.action_create_planning(main_record, deliveries, main_record.tasks_ids)

		return {'type': 'ir.actions.act_window_close'}

	def create_missing_planning(self, sale, line, start_datetime, end_datetime):
		Planning = self.env['planning.slot'].sudo()
		company = self.env.company
		contact = ''
		if sale.attention and sale.phone_attention:
			contact = f"{sale.attention} ({sale.phone_attention})"
		elif sale.attention:
			contact = f"{sale.attention}"
		elif sale.phone_attention:
			contact = f"{sale.phone_attention}"
		else:
			contact = '-'

		sqft_area = ''
		code = ''
		for sol in sale.order_line:
			if sol.product_id:
				sqft = sol.sqft or '-'
				area = sol.area or '-'
				sqft_area += f", {sqft}/{area}"
				code += f"{sol.product_id.display_name}, "
		if code.endswith(', '):
			code = code[:-2]
		if sqft_area.startswith(', '):
			sqft_area = sqft_area[2:]

		resource_id = self.env['resource.resource'].search([('user_id', '=', sale.driver_id.id)], limit=1)
		planning = Planning.create({
			'start_datetime': start_datetime,
			'end_datetime': end_datetime,
			'user_id': sale.driver_id.id if sale.driver_id else False,
			'sale_id': sale.id,
			'name': sale.name,
			'is_delivery': True,
			'is_installation': False,
			'role_id': company.book_role_id.id,
			'state': 'published',
			'date_type': line.date_type,
			'task_id': False,
			'picking_id': False,
			'is_manual': True,
			'contact': contact,
			'site_address': sale.delivery_address,
			'salesperson_id': sale.user_id.id,
			'customer_id': sale.partner_id.id,
			'padlock_no': sale.padlock_no,
			'directions': sale.laying_direction,
			'trim_door': sale.trim_door,
			'protection_sheet': sale.protection_sheet,
			'house_type': sale.house_type,
			'code': code,
			'sqft_area': sqft_area,
		})
		return


	def action_create_planning(self, sale, deliveries, tasks):
		company = self.env.company
		installer_role = company.installer_role_id
		driver_role = company.driver_role_id

		if not installer_role:
			raise ValidationError("Please set installation role in your companies")
		if not driver_role:
			raise ValidationError("Please set delivery role in your companies")

		Subtask = self.env['xf.project.subtask'].sudo()
		Planning = self.env['planning.slot'].sudo()

		# ── Tentukan role berdasarkan tipe order ──
		if sale.is_touch_up_order:
			order_role = self.env['planning.role'].sudo().search([('date_type', '=', 'touch_up')], limit=1)
		elif sale.is_repair_order:
			order_role = self.env['planning.role'].sudo().search([('date_type', '=', 'repair')], limit=1)
		else:
			order_role = False

		for line in self.line_ids:
			if line.date_type == 'delivery' and line.installer_ids:
				raise ValidationError("Sorry, you cannot select installer for delivery line")

			if not line.selected_date:
				continue

			def float_to_time(float_hour):
				if not float_hour:
					return time(0, 0)
				h = int(float_hour)
				m = int(round((float_hour - h) * 60))
				return time(h, m)

			start_datetime = line.selected_date
			end_datetime = start_datetime + relativedelta(hours=2)
			date_name = start_datetime.strftime('%d/%m/%Y')
			name = f"{line.date_type} ({date_name})"
			company = self.env.company
			start_time = float_to_time(line.hours_from)
			end_time   = float_to_time(line.hours_to)
			if start_time != 0 and end_time != 0:
				start_datetime = datetime.combine(
					line.selected_date,
					start_time
				)

				end_datetime = datetime.combine(
					line.selected_date,
					end_time
				)


			# DELIVERY
			if line.date_type == 'delivery':
				if sale.is_self_collect:
					continue
				if not deliveries:
					self.create_missing_planning(sale, line, start_datetime, end_datetime)
				else:
					for pick in deliveries:
						resource_id = self.env['resource.resource'].search([('user_id', '=', pick.driver_id.id)], limit=1)
						planning = Planning.create({
							'start_datetime': start_datetime,
							'end_datetime':   end_datetime,
							'user_id':        pick.driver_id.id,
							'sale_id':        sale.id,
							'picking_id':     pick.id,
							'is_delivery':    True,
							'role_id':        company.driver_role_id.id,
							'state':          'published',
							'date_type':      'delivery',
							'resource_id':    resource_id.id,
						})
						planning.onchange_picking()
						planning.write({'customer_id': pick.partner_id.id, 'role_id': company.driver_role_id.id})
						pick.sudo().write({'planning_id': planning.id})

			# INSTALLATION / LEVELING / SCREEDING / DISMANTLE / CLEAR
			else:
				if not tasks:
					self.create_missing_planning(sale, line, start_datetime, end_datetime)
				else:
					for task in tasks:
						# ── Jika touch_up/repair order → pakai order_role, selain itu pakai role dari date_type ──
						if order_role:
							role_id = order_role.id
						elif line.date_type == 'installation':
							role_id = company.installer_role_id.id
						else:
							role = self.env['planning.role'].sudo().search([
								('date_type', '=', line.date_type)
							], limit=1)
							role_id = role.id if role else company.installer_role_id.id

						subtask = Subtask.with_context(bypass_installer=True, assign_schedule=True).create({
							'name': name,
							'date_type': line.date_type,
							'date_deadline': start_datetime,
							'project_task_id': task.id,
							'driver_id': sale.driver_id.id
						})

						if line.installer_ids:
							planning = Planning.with_context(create_planning=True).create({
								'start_datetime': start_datetime,
								'end_datetime': end_datetime,
								'sale_id': sale.id,
								'task_id': task.id,
								'is_installation': True,
								'role_id': role_id,
								'subtask_id': subtask.id,
								'state': 'published',
								'date_type': line.date_type,
								'installer_ids': line.installer_ids.ids,
							})
							planning.onchange_task()
							planning.write({'customer_id': task.partner_id.id})
							if subtask:
								subtask.with_context(update_planning_status=True, create_planning=True).write({
									'planning_id': planning.id,
									'user_ids': line.installer_ids.ids,
								})
								subtask.with_context(create_planning=True).action_post()
						else:
							planning = Planning.with_context(create_planning=True).create({
								'start_datetime': start_datetime,
								'end_datetime': end_datetime,
								'sale_id': sale.id,
								'task_id': task.id,
								'is_installation': True,
								'role_id': role_id,
								'subtask_id': subtask.id,
								'state': 'published',
								'date_type': line.date_type,
							})
							planning.sudo().onchange_task()
							planning.write({'customer_id': task.partner_id.id, 'state': 'published'})
							planning.sudo().action_send()
							if subtask:
								subtask.with_context(update_planning_status=True, create_planning=True).write({
									'planning_id': planning.id,
								})

		return True


class XfAssignScheduleWizardLine(models.TransientModel):
	_name = 'xf.assign.schedule.wizard.line'
	_description = 'Assign Schedule Wizard Line'

	wizard_id = fields.Many2one('xf.assign.schedule.wizard')
	type = fields.Char(string='Type', readonly=True)
	reference = fields.Char(string='Reference (From -> To)', readonly=True)
	selected_date = fields.Date(string='Selected Date')
	date_type = fields.Selection([
		('installation', 'Installation'),
		('leveling', 'Leveling'),
		('screeding', 'Screeding'),
		('dismantle', 'Dismantle'),
		('delivery', 'Delivery'),
		('clear', 'Clear Rubbish'),
	], string="Date Type", default=False)
	installer_ids = fields.Many2many('res.users', string="Installers")
	hours_from = fields.Float('Hours (From)')
	hours_to = fields.Float('Hours (To)')