from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.exceptions import UserError, ValidationError

class XfContractor(models.Model):
    _name = 'xf.contractor'
    _description = 'Contractor'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True, tracking=True)
    active = fields.Boolean("Active", default=True, tracking=True)
    is_default = fields.Boolean("Default", default=False, tracking=True)
    subcon_report_sequence = fields.Integer("Subcon Report Sequence", default=0, tracking=True)
    code = fields.Char("Code", tracking=True, required=True)

    def _default_validation(self):
        default_contractor_ids = self.env['xf.contractor'].search([('is_default', '=', True)])

        if default_contractor_ids:
            raise UserError(_("There is already a default contractor. Please disable the default to set this contractor as default."))
        
    def create(self, vals):
        if vals.get('is_default') == True:
            self._default_validation()

        res = super(XfContractor, self).create(vals)
        return res

    def write(self, vals):
        if vals.get('is_default') == True:
            self._default_validation()
            
        res = super(XfContractor, self).write(vals)
        return res
