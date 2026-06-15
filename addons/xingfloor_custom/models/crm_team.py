from odoo import api, fields, models

class CrmTeam(models.Model):
	_inherit = 'crm.team'

	supply_type_ids = fields.Many2many('xf.supply.type', 'xf_supply_team_rel', 'xf_supply_id','team_id', string="Supply Type", tracking=True)
	supply_type = fields.Selection(selection=[
		('supply_install_a', 'Supply & Install A'),
		('supply_install_b', 'Supply & Install B'),
		('supply_only_a', 'Supply Only A'),
		('supply_only_b', 'Supply Only B'),
	], string='Supply Type Selection', tracking=True)
	approver_lessprice_ids = fields.Many2many('res.users','crm_team_user_rel','crm_team_id','user_id', string="Approver Less Pricelist", tracking=True)
	is_sponsor = fields.Boolean('Sponsor')
	is_default = fields.Boolean('Default')

	@api.depends('name', 'supply_type_ids')
	def _compute_display_name(self):
		for template in self:
			context = self.env.context
			company = self.env.company
			user_type = self.env.user.xf_user_type_ids.mapped('type')
			if company and company.xf_supply_tye_ids and template.supply_type_ids and not template.is_sponsor:
				name = template.name
				line = company.xf_supply_tye_ids.filtered(lambda x: x.supply_type_id.id in template.supply_type_ids.ids)
				
				if line and line[0] and user_type and 'salesperson' in user_type:
					name_for_sales_team = line[0].name_for_sales_team
					name = name_for_sales_team
				elif line and line[0]:
					name_for_team = line[0].name_for_team
					name = name_for_team
				else:
					name = f"{template.name}"
				template.display_name = name
			else:
				name = f"{template.name}"
				template.display_name = name
				


class TeamMember(models.Model):
	_inherit = 'crm.team.member'

	user_id = fields.Many2one(
		'res.users', string='Salesperson',  # TDE FIXME check responsible field
		check_company=True, index=True, ondelete='cascade', required=True,
		domain="[('id', 'not in', user_in_teams_ids), ('company_ids', 'in', user_company_ids)]", copy=True)