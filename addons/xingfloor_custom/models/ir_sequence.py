# -*- coding: utf-8 -*-

from odoo import api, fields, models, _

class IrSequence(models.Model):
    _inherit = 'ir.sequence'

    def reset_next_number(self):
        companies = self.env['res.company'].sudo().search([])
        for company in companies:
            sequences = company.sequence_ids
            for seq in sequences:
                seq.sudo().write({'number_next_actual': 1})