# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import UserError, ValidationError

class XfSupplyType(models.Model):
	_name = "xf.supply.type"
	_description = "Xingfloor Site Survey"
	_inherit = ['mail.thread', 'mail.activity.mixin']

	_sql_constraints = [
		('unique_name', 'unique(name)', 'The reference must be unique.')
	]

	name = fields.Char('Name', tracking=True)
	supply_type = fields.Selection(selection=[
		('supply_install_a', 'Supply & Install'),
		('supply_only_a', 'Supply Only'),
		('service', 'Service'),
		('repair', 'Repair'),
		('other', 'Other'),
	], string='Supply Type', tracking=True)
	is_supply = fields.Boolean('Supply', default=True)
	is_install = fields.Boolean('Install', default=False)

	def unlink(self):
		for data in self:
			sale_lines = self.env['sale.order.line'].search([('supply_type_id','=',data.id),('state','!=','cancel')])
			if sale_lines:
				raise ValidationError("This type "+ data.name + " already used in sales order. Please cancel it first!")
			supply_install_types = self.env['xf.supply.and.installation.type'].search([('supply_type_id','=',data.id)])
			for line in supply_install_types:
				line.unlink()
		return super().unlink()

	@api.depends('name', 'supply_type')
	def _compute_display_name(self):
		for template in self:
			context = self.env.context
			company = self.env.company
			user_type = self.env.user.xf_user_type_ids.mapped('type')
			if company.xf_supply_tye_ids:
				line = company.xf_supply_tye_ids.filtered(lambda x: x.supply_type_id.name == template.name)
				if line and line[0] and user_type and 'salesperson' in user_type:
					name_for_salesperson = line[0].name_for_salesperson
					template.display_name = name_for_salesperson
				elif line and line[0]:
					name_for_general = line[0].name_for_general
					template.display_name = name_for_general
				else:
					name = f"{template.name}"	
					template.display_name = name
			else:
				name = f"{template.name}"
				template.display_name = name


	@api.model
	def create(self, vals):
		res = super(XfSupplyType, self).create(vals)
		for rec in res:
			if rec.supply_type == 'supply_install_a' or rec.is_install:
				installation_types = self.env['xf.installation.type'].search([])
				for install in installation_types:
					self.env['xf.supply.and.installation.type'].create({
						'supply_type_id': rec.id,
						'installation_type_id': install.id,
					})
			else:
				self.env['xf.supply.and.installation.type'].create({
					'supply_type_id': rec.id,
					'installation_type_id': False,
				})
		return res