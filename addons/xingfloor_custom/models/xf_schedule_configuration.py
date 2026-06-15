# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import ValidationError


class XfScheduleConfiguration(models.Model):
	_name = "xf.schedule.configuration"
	_description = "Xingfloor Schedule Configuration"
	_inherit = ['mail.thread', 'mail.activity.mixin']

	def _get_default_do_number_of_task(self):
		return int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries', default=15))

	def _get_default_wo_number_of_task(self):
		return int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_installations', default=15))

	name = fields.Char('Name', tracking=True)
	date = fields.Date(default=fields.Date.context_today)
	do_number_of_task = fields.Integer('Number of Delivery',
									default=_get_default_do_number_of_task,
									help="This is the maximum number of driver can do Delivery Order. Overwriting the configuration settings", tracking=True)
	wo_number_of_task = fields.Integer('Number of Installation', 
									default=_get_default_wo_number_of_task,
									help="This is the maximum number of installers can do Work Order. Overwriting the configuration settings", tracking=True)

	_sql_constraints = [
		('unique_date', 'unique(date)', 'The date must be unique.')
	]

class XfScheduleConfigurationLine(models.Model):
	_name = "xf.schedule.configuration.line"
	_description = "Xingfloor Schedule Configuration Line"
	_inherit = ['mail.thread', 'mail.activity.mixin']

	name = fields.Char('Name', tracking=True)
	xf_schedule_config_id = fields.Many2one('xf.schedule.configuration', 'Parent')
	driver_id = fields.Many2one('res.users', 'Driver', tracking=True)
	installer_id = fields.Many2one('res.users', 'Installer', tracking=True)
	number_of_task = fields.Integer('Number of Task', help="This is the maximum number of driver can do task / installation.", tracking=True)
	driver_number_of_task = fields.Integer('Number of Task (Driver)', help="This is the maximum number of driver can do task / installation.", tracking=True)
	installer_number_of_task = fields.Integer('Number of Task (Installer)', help="This is the maximum number of installer can do task / installation.", tracking=True)

	@api.model
	def write(self, vals):
		for line in self:
			config = self.env['xf.schedule.configuration'].search([('id','=',line.xf_schedule_config_id.id)],limit=1)
			if vals.get('driver_id') and vals.get('driver_number_of_task') > 0 and config:
				driver = self.env['res.users'].browse(vals.get('driver_id'))
				old = line.driver_id.name
				new = driver.name
				if old != new:
					old_number = line.driver_number_of_task
					new_number = vals['driver_number_of_task']
					display_message = f"Driver: {old} -> {new}"
					display_message2 = f"Driver Number of Task: {old_number} -> {new_number}"
					config.message_post(body=display_message2)
					config.message_post(body=display_message)
			if vals.get('installer_id') and vals.get('installer_number_of_task') > 0 and config:
				installer = self.env['res.users'].browse(vals.get('installer_id'))
				old = line.installer_id.name
				new = installer.name
				old_number = line.installer_number_of_task
				new_number = vals['installer_number_of_task']
				if old != new:
					display_message = f"Installer: {old} -> {new}"
					config.message_post(body=display_message)
					display_message2 = f"Installer Number of Task: {old_number} -> {new_number}"
					config.message_post(body=display_message2)
			if vals.get('driver_id') and config:
				driver = self.env['res.users'].browse(vals.get('driver_id'))
				old = line.driver_id.name
				new = driver.name
				if old != new:
					display_message = f"Driver: {old} -> {new}"
					config.message_post(body=display_message)
			if vals.get('installer_id') and config:
				installer = self.env['res.users'].browse(vals.get('installer_id'))
				old = line.installer_id.name
				new = installer.name
				if old != new:
					display_message = f"Installer: {old} -> {new}"
					config.message_post(body=display_message)

			if vals.get('driver_id') == False and config:
				driver = self.env['res.users'].browse(vals.get('driver_id'))
				old = line.driver_id.name
				new = False
				if old != new:
					display_message = f"Driver: {old} -> {new}"
					config.message_post(body=display_message)
			if vals.get('installer_id') == False and config:
				installer = self.env['res.users'].browse(vals.get('installer_id'))
				old = line.installer_id.name
				new = False
				if old != new: 
					display_message = f"Installer: {old} -> {new}"
					config.message_post(body=display_message)

			if vals.get('driver_number_of_task') == 0 and config:
				old = line.driver_number_of_task
				new = vals['driver_number_of_task']
				if old != new:
					display_message = f"Driver Number of Task: {old} -> {new}"
					config.message_post(body=display_message)
			if vals.get('installer_number_of_task') == 0 and config:
				old = line.installer_number_of_task
				new = vals['installer_number_of_task']
				if old != new:
					display_message = f"Installer Number of Task: {old} -> {new}"
					config.message_post(body=display_message)
		
		res = super(XfScheduleConfigurationLine, self).write(vals)
		return res