from odoo import models, fields, api
from odoo.exceptions import ValidationError

class XfAddDeliveryFeeWizard(models.TransientModel):
    _name = "xf.add.delivery.fee.wizard"
    _description = 'Xingfloor Add Delivery Fee Wizard'

    product_id = fields.Many2one('product.product', 'Product')
    amount = fields.Float('Amount')
    sale_id = fields.Many2one('sale.order', 'Sale Order')

    def action_confirm_delivery_fee(self):
        if self.sale_id and self.product_id:
            order_line = []
            lines = {
                'product_id': self.product_id.id,
                'product_template_id': self.product_id.product_tmpl_id.id,
                'name': self.product_id.display_name,
                'product_uom_qty': 1,
                'price_unit': self.amount
            }
            order_line.append((0,0,lines))
            self.sale_id.write({'order_line': order_line})
        return