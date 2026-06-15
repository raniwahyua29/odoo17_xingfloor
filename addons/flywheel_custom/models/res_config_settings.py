# -*- coding: utf-8 -*-
from odoo import api, fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    fw_product_search_ids = fields.Many2many(related='company_id.fw_product_search_ids', readonly=False)