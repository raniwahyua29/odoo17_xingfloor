from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT, float_utils, format_datetime

import re

class XfJobsiteAddress(models.Model):
	_name = 'xf.jobsite.address'
	_description = 'Jobsite Address List'
	_order = 'name'

	name = fields.Char(string="Address", required=True)
	task_list = fields.Char(string="Work Orders", compute="_compute_task_list")

	_sql_constraints = [
	('name_uniq', 'unique(name)', 'Address must be unique!'),
	]

	@api.model
	def init(self):
		super(XfJobsiteAddress, self).init()
		self._auto_sync_addresses()

	@api.model
	def _auto_sync_addresses(self):
		task_groups = self.env['project.task'].read_group(
			domain=[('jobsite_address', '!=', False), ('jobsite_address', '!=', '')],
			fields=['jobsite_address'],
			groupby=['jobsite_address']
		)
		for group in task_groups:
			addr_text = group.get('jobsite_address').strip()
			if addr_text and not self.search([('name', '=', addr_text)], limit=1):
				self.create({'name': addr_text})

	@api.model
	def get_or_create_address(self, address_name):
		clean_name = address_name.strip() if address_name else False
		if not clean_name:
			return False
			
		existing = self.search([('name', '=', clean_name)], limit=1)
		if not existing:
			return self.create({'name': clean_name})
		return existing

	def _compute_task_list(self):
		for rec in self:
			search_name = rec.name.strip() if rec.name else ''
			
			tasks = self.env['project.task'].sudo().search([
				('jobsite_address', 'ilike', search_name)
			])
			
			valid_tasks = tasks.filtered(lambda t: t.jobsite_address and t.jobsite_address.strip().lower() == search_name.lower())
			
			if valid_tasks:
				names = list(set(valid_tasks.mapped('name')))
				rec.task_list = ", ".join(names)
			else:
				rec.task_list = "-"