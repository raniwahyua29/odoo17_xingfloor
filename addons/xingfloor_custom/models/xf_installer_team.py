from odoo import models, fields, api, _
from datetime import datetime
from math import ceil
from odoo.exceptions import UserError, ValidationError

class XfInstallerTeam(models.Model):
	_name = 'xf.installer.team'
	_description = "Xingfloor installer Team"

	name = fields.Char('Team Name')
	team_leader_id = fields.Many2one('res.users')
	member_ids = fields.Many2many('res.users','installer_team_users_rel','installer_team_id','users', string="Members")

	def add_installer_member(self):
		return