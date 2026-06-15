from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import UserError, ValidationError

class XfContractorLabourFeeConfiguration(models.Model):
	_name = 'xf.contractor.labour.fee.configuration'
	_description = 'Contractor Labour Fee Configuration'
	_inherit = ['mail.thread', 'mail.activity.mixin']

	categ_id = fields.Many2one('product.category', 'Product Category')
	contractor_id = fields.Many2one('xf.contractor', 'Contractor')
	labour_fee = fields.Float('Labour Fee')