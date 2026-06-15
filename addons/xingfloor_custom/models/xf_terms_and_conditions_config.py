from odoo import api, fields, _, models


class XfTermsAndConditionsConfig(models.Model):
	_name = "xf.terms.and.conditions.config"
	_description = "Xingfloor Terms and Conditions Configuration"
	_inherit = ['mail.thread', 'mail.activity.mixin']

	name = fields.Char('Name', tracking=True)
	note = fields.Html(string="Terms and conditions")
	main_term_condition = fields.Html(string="Terms and conditions")