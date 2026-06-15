# -*- coding: utf-8 -*-
from odoo import api, fields, models

class ResCompany(models.Model):
    _inherit = 'res.company'

    ai_intro_msg = fields.Text('AI Introductory Message')
    ai_system_prompt = fields.Text('AI System Prompt', default='Formulate your response to the customer in a clear, professional and friendly tone. Provide the answer directly, without any unnecessary preamble or qualifiers like "Based on the information provided" or "According to the context". Write the response as if you already had the relevant knowledge to answer the question.\n\nIf the tools do not provide enough information to answer the question, simply inform the customer that you do not have enough information to provide a complete answer, and offer to look into their query further if needed. Do not make up any information or speculate.')
    ai_s3_bucket = fields.Char('S3 Bucket Name')
    ai_knowledge_ids = fields.One2many('emmerxion.ai.knowledge', 'company_id', 'AI Knowledge')