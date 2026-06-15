from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

class HrLeave(models.Model):
    _inherit = 'hr.leave'

    @api.model
    def create(self, vals):
        res = super(HrLeave, self).create(vals)

        user = res.employee_id.user_id

        date_to = res.date_to
        date_from = res.date_from

        if 'surveyor' in user.xf_user_type_ids.mapped('type'):
            survey = self.env['xf.site.survey'].search([
                ('surveyor_id', '=', user.id),
                ('survey_date', '>=', date_from),
                ('survey_date', '<=', date_to),
            ], limit=1)

            if survey:
                raise ValidationError(_(f"You cannot take leave on this date as you have a scheduled survey - {survey.name}"))
            
        if 'driver' in user.xf_user_type_ids.mapped('type'):
            delivery = self.env['stock.picking'].search([
                ('driver_id', '=', user.id),
                ('picking_type_code', '=', 'outgoing'),
                ('scheduled_date', '>=', date_from),
                ('scheduled_date', '<=', date_to),
                ('state', 'not in', ['cancel', 'done'])
            ], limit=1)

            if delivery:
                raise ValidationError(_(f"You cannot take leave on this date as you have a scheduled delivery task - {delivery.name}"))
            
        if 'installer' in user.xf_user_type_ids.mapped('type'):
            installation = self.env['project.task'].search([
                ('project_task_type', '=', 'installation'),
                ('installer_ids', '=', [user.id]),
                ('installation_date', '>=', date_from),
                ('installation_date', '<=', date_to),
                ('state', '!=', 'done')
            ], limit=1)

            if installation:
                raise ValidationError(_(f"You cannot take leave on this date as you have a scheduled installation task - {installation.name}"))

        return res