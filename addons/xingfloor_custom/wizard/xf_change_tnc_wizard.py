
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class XfChangeTNC(models.TransientModel):
    _name = "xf.change.tnc.wizard"
    _description = 'Xingfloor Change TNC Wizard'

    tnc = fields.Many2one('xf.terms.and.conditions.config', string="Change Terms and Conditions")

    def action_confirm(self):
        sale_id = self.env['sale.order'].with_context(skip_tax_validation=True).sudo().browse(dict(self._context or {}).get('active_id'))

        if sale_id:
            sale_id.write({
                'note': self.tnc.note,
                'main_term_condition': self.tnc.main_term_condition,
            })

        