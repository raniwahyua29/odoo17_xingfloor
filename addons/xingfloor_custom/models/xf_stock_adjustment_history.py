# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _

class XfStockAdjustmentHistory(models.Model):
    _name = 'xf.stock.adjustment.history'
    _description = 'XF Stock Adjustment History'


    name = fields.Char('Name', related="product_id.name")
    product_id = fields.Many2one('product.product', 'Product')
    old_qty = fields.Float('Old Quantity')
    adjuast_qty = fields.Float('Adjust Quantity')
    assigner_id = fields.Many2one('res.users', 'Assigner')
    decrease_reason = fields.Char('Decrease Reason')