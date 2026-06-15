from odoo import models, fields, api
from odoo.exceptions import ValidationError

class XfShowIncomingOrderWizard(models.TransientModel):
    _name = "xf.show.incoming.order.wizard"
    _description = 'Xingfloor Show Incoming Order Wizard'

    xf_incoming_order_line_wiz_ids = fields.One2many('xf.show.incoming.order.line.wizard', 'xf_incoming_order_wiz_id')


class XfShowIncomingOrderLineWizard(models.TransientModel):
    _name = "xf.show.incoming.order.line.wizard"
    _description = 'Xingfloor Show Incoming Order Line Wizard'

    xf_incoming_order_wiz_id = fields.Many2one('xf.show.incoming.order.wizard')
    purchase_id = fields.Many2one('purchase.order', 'Purchase')
    product_id = fields.Many2one('product.product', 'Product')
    date_planned = fields.Datetime('Expected Arrival')
    quantity = fields.Float('Quantity')
    uom_id = fields.Many2one('uom.uom', 'UoM')
    qty_received = fields.Float('Received Qty')