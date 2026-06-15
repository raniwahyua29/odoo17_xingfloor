# -*- coding: utf-8 -*-
from odoo import api, fields, models

class ResCompany(models.Model):
    _inherit = 'res.company'

    fw_product_search_ids = fields.Many2many('ir.model.fields', 'fw_product_search_company_rel', 'field_id', 'company_id', domain=[('model', '=', 'product.template')], string='Product Search Options')