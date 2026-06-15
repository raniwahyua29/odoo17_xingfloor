from odoo import _, fields, models, api
from odoo.exceptions import ValidationError

class XfReassignHelperWizard(models.TransientModel):
    _name = 'xf.reassign.helper.wizard'
    _description = 'Xingfloor Reassign Helper wizard'

    helper_ids = fields.Many2many("res.users", string="Helper")
    active_model = fields.Char('Active Model')
    active_id = fields.Integer('Active ID')
    reassign_type = fields.Char('Reassign Type')

    @api.model
    def default_get(self, fields_list):
        res = super(XfReassignHelperWizard, self).default_get(fields_list)
        context = dict(self._context or {})
        active_id = context.get('active_id')
        active_model = context.get('active_model')
        reassign_type = context.get('reassign_type')

        vals = {
            'active_id': active_id,
            'active_model': active_model,
            'reassign_type': reassign_type,
        }
        
        data = self.env[active_model].sudo().browse(active_id)
        
        if data:
            if reassign_type == 'helper':
                vals['helper_ids'] = data.helper_ids
            else:
                pass
        
        res.update(vals)

        return res

    def action_submit_reassign(self):
        data = self.env[self.active_model].sudo().browse(self.active_id)

        if self.reassign_type == 'helper':
            data.write({'helper_ids': [(6, 0, self.helper_ids.ids)]})

        return {'type': 'ir.actions.act_window_close'}
