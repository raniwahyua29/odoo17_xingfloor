# -*- coding: utf-8 -*-
from odoo import api, fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    ai_intro_msg = fields.Text(related='company_id.ai_intro_msg', readonly=False)
    ai_system_prompt = fields.Text(related='company_id.ai_system_prompt', readonly=False)
    ai_s3_bucket = fields.Char(related='company_id.ai_s3_bucket', readonly=False)
    ai_knowledge_ids = fields.One2many(related='company_id.ai_knowledge_ids', readonly=False)