from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class UoMCategory(models.Model):
    _inherit = 'uom.category'

    is_local = fields.Boolean('Local')

class UoM(models.Model):
    _inherit = 'uom.uom'

    is_sqft = fields.Boolean(string="Is Sqft", help="Indicates if this unit represents square feet.")
    is_sales_reference_uom_id = fields.Boolean(string="Is Sales Reference UOM", help="indicates if this unit would be the default uom upon adding new product on sales product configurator, ensure select only one row.")

    @api.onchange('is_sales_reference_uom_id')
    def _onchange_is_sales_reference_uom_id(self):
        if self.is_sales_reference_uom_id:
            others = self.env['uom.uom'].search([
                ('is_sales_reference_uom_id', '=', True),
                ('name', '!=', self.name),
                ('category_id', '=', self.category_id._origin.id)
                ])
            others.sudo().write({'is_sales_reference_uom_id': False})
