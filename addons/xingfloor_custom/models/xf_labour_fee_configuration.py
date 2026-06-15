from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import UserError, ValidationError

class XfLabourFeeConfiguration(models.Model):
    _name = 'xf.labour.fee.configuration'
    _description = 'XF Labour Fee Configuration'

    product_tmpl_id = fields.Many2one('product.template', 'Product')
    uom_id = fields.Many2one('uom.uom', 'UoM Reference', compute="_compute_labour_uom_reference", store=True)
    price = fields.Float('Cost', compute="_compute_labour_uom_reference", store=True)
    sale_uom_id = fields.Many2one('uom.uom', related="product_tmpl_id.uom_id")
    sale_uom_categ_id = fields.Many2one('uom.category', related="sale_uom_id.category_id")


    @api.depends('product_tmpl_id','product_tmpl_id.uom_id', 'product_tmpl_id.categ_id','product_tmpl_id.categ_id.labour_fee')
    def _compute_labour_uom_reference(self):
        for labour in self:
            labour.uom_id = labour.product_tmpl_id.uom_id
            if labour.product_tmpl_id and labour.product_tmpl_id.uom_id:
                labour.uom_id = labour.product_tmpl_id.uom_id
            if labour.product_tmpl_id and labour.product_tmpl_id.categ_id and labour.product_tmpl_id.categ_id.labour_fee > 0:
                labour.price = labour.product_tmpl_id.categ_id.labour_fee