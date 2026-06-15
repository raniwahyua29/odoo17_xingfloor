# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _

class XfTopUpProductPartial(models.Model):
    _name = "xf.top.up.product.partial"
    _description = "Xingfloor Top Up Product Partial"
    _inherit = ['mail.thread', 'mail.activity.mixin']

    product_id = fields.Many2one('product.product', 'Product')
    quantity = fields.Float('Quantity')
    price_unit = fields.Float('Price Unit')
    product_uom = fields.Many2one('uom.uom', 'Unit of Measure')
    sale_id = fields.Many2one('sale.order', 'Sale Order')
    sale_line_ids = fields.Many2many('sale.order.line','xf_topup_product_sale_rel','xf_topup_product_id','sale_id')