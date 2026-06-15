from odoo import api, fields, models
from datetime import datetime, timedelta

class ProductCategory(models.Model):
	_inherit = 'product.category'

	is_material_category  = fields.Boolean('Category for Materials')
	labour_fee = fields.Float('Labour Fee')
	trip_fee = fields.Float('Trip Fee')
	labour_uom_ref_id = fields.Many2one('uom.uom', 'Ref Labour UoM')
	xf_contractor_labour_config_ids = fields.One2many('xf.contractor.labour.fee.configuration','categ_id')
	installation_group_ids = fields.Many2many('xf.installation.group', string="Installation Groups")
	material_update_value = fields.Char('Update Value')

	def write(self, vals):
		date = str(datetime.now())
		if vals.get('is_material_category') == True:
			material_update_value = f"Material Change from False to True at {date}"
			vals['material_update_value'] = material_update_value
		if vals.get('is_material_category') == False:
			material_update_value = f"Material Change from True to False at {date}"
			vals['material_update_value'] = material_update_value

		return super(ProductCategory, self).write(vals)