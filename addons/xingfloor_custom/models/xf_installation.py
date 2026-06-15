from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError


class XfInstallationType(models.Model):
    _name = 'xf.installation.type'
    _description = 'Installation Type'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    _sql_constraints = [
        ('unique_name', 'unique(name)', 'The reference must be unique.')
    ]

    name = fields.Char('Installation Type')


    def unlink(self):
        for data in self:
            sale_lines = self.env['sale.order.line'].search([('installation_type_id','=',data.id),('state','!=','cancel')])
            if sale_lines:
                raise ValidationError("This type "+ data.name + " already used in sales order. Please cancel it first!")

            supply_install_types = self.env['xf.supply.and.installation.type'].search([('installation_type_id','=',data.id)])
            for line in supply_install_types:
                line.unlink()
        return super().unlink()

    @api.model
    def create(self, vals):
        res = super(XfInstallationType, self).create(vals)
        for rec in res:
            supply_types = self.env['xf.supply.type'].search([('is_supply','=',True),('is_install','=',True)])
            for supply in supply_types:
                self.env['xf.supply.and.installation.type'].create({
                    'supply_type_id': supply.id,
                    'installation_type_id': rec.id,
                })
        return res


class XfInstallationTypePricelist(models.Model):
    _name = 'xf.installation.type.pricelist'
    _description = 'Xingfloor Installation Pricelist'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    product_tmpl_id = fields.Many2one('product.template', 'Product Template')
    product_id = fields.Many2one('product.product', 'Product')
    price = fields.Float('Price')
    installation_type_id = fields.Many2one('xf.installation.type')
    name = fields.Char('Name', related="installation_type_id.name")