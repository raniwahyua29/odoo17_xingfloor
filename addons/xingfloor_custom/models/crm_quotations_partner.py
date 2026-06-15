# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class Opportunity2Quotation(models.TransientModel):
    _inherit = 'crm.quotation.partner'

    def fields_get(self, allfields=None, attributes=None):
        res = super(Opportunity2Quotation, self).fields_get(allfields, attributes)
        if 'action' in res:
            # Filter out 'create' option
            res['action']['selection'] = [
                ('exist', 'Link to an existing customer'),
                ('nothing', 'Do not link to a customer')
            ]
        return res