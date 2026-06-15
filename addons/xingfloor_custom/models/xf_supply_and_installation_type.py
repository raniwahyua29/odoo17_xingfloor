# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import UserError, ValidationError

class XfSupplyAndInstallationType(models.Model):
	_name = "xf.supply.and.installation.type"
	_description = "Xingfloor Supply and Installation Type"
	_inherit = ['mail.thread', 'mail.activity.mixin']

	_sql_constraints = [
		('unique_name', 'unique(name)', 'The reference must be unique.')
	]
	
	name = fields.Char('Name', compute="_compute_name", store=True)
	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')


	@api.depends('supply_type_id','installation_type_id', 'supply_type_id.name', 'installation_type_id.name')
	def _compute_name(self):
		for rec in self:
			if rec.supply_type_id and rec.installation_type_id:
				rec.name = f"{rec.supply_type_id.name} - {rec.installation_type_id.name}"
			elif rec.supply_type_id:
				rec.name = f"{rec.supply_type_id.name}"
			else:
				rec.name = ''


	def action_asisgn_supply_install(self):
		supply_types = self.env['xf.supply.type'].search([])
		installation_types = self.env['xf.installation.type'].search([])

		supply_installs = self.env['xf.supply.and.installation.type'].search([])
		supply_list = supply_installs.mapped('supply_type_id')
		install_list = supply_installs.mapped('supply_type_id')
		name_list = supply_installs.mapped('name')

		for supply in supply_types:
			if supply.supply_type == 'supply_install_a' or supply.is_install:
				for install in installation_types:
					name = f"{supply.name} - {install.name}"
					if name not in name_list:
						self.env['xf.supply.and.installation.type'].create({
							'supply_type_id': supply.id,
							'installation_type_id': install.id,
						})
			else:
				name = f"{supply.name}"
				if name not in name_list:
					self.env['xf.supply.and.installation.type'].create({
						'name': name,
						'supply_type_id': supply.id,
						'installation_type_id': False,
					})