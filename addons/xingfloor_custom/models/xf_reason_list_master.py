from odoo import fields, api, models, _
from odoo.exceptions import UserError, ValidationError

class XfReasonListMaster(models.Model):
    _name = 'xf.reason.list.master'
    _description = 'Xingfloor Reason List Master'

    name = fields.Char(string="Reason")
    is_other_reason = fields.Boolean('Is Other Reason', default=False)
    is_default = fields.Boolean('Default')

    def unlink(self):
        for data in self:
            sale_lines = self.env['sale.order.line'].search([('supply_type_id','=',data.id),('state','!=','cancel')])
            if sale_lines:
                raise ValidationError("This type "+ data.name + " already used in sales order. Please cancel it first!")
        return super().unlink()
