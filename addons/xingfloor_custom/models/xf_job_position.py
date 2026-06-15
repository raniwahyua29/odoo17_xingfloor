from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError


class XfJobPosition(models.Model):
    _name = 'xf.job.position'
    _description = 'Job Position'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char('Job Position Name')
    is_home_owner = fields.Boolean('Is Home Owner')

    def unlink(self):
        for data in self:
            contacts = self.env['res.partner'].sudo().search([('job_position_id','=',data.id)])
            if contacts:
                raise ValidationError("This type "+ data.name + " already used in contact. Please change it first!")
        return super().unlink()