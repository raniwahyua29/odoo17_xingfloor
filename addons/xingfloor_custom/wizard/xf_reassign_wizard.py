from odoo import _, fields, models, api
from odoo.exceptions import ValidationError

class XfReassignWizard(models.TransientModel):
    _name = 'xf.reassign.wizard'
    _description = 'Xingfloor Reassign wizard'

    installer_ids = fields.Many2many("res.users", string="Installer")
    driver_id = fields.Many2one('res.users', string='Driver')
    surveyor_id = fields.Many2one('res.users', string="Surveyor")
    active_model = fields.Char('Active Model')
    active_id = fields.Integer('Active ID')
    reassign_type = fields.Char('Reassign Type')

    @api.model
    def default_get(self, fields_list):
        res = super(XfReassignWizard, self).default_get(fields_list)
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
            if reassign_type == 'driver':
                vals['driver_id'] = data.driver_id
            elif reassign_type == 'installer':
                vals['installer_ids'] = data.installer_ids
            elif reassign_type == 'surveyor':
                vals['surveyor_id'] = data.surveyor_id
            else:
                pass
        
        res.update(vals)

        return res

    def action_submit_reassign(self):
        data = self.env[self.active_model].sudo().browse(self.active_id)

        if self.reassign_type == 'driver':
            data.write({ 'driver_id': self.driver_id.id })
        elif self.reassign_type == 'installer':
            data.write({ 'installer_ids': self.installer_ids.ids })
        elif self.reassign_type == 'surveyor':
            data.write({ 'surveyor_id': self.surveyor_id.id })

        return {'type': 'ir.actions.act_window_close'}