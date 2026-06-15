from odoo import models, fields

class XfCancelSurveyWizard(models.TransientModel):
    _name = 'xf.cancel.survey.wizard'
    _description = 'Xingfloor Cancel Survey Wizard'

    cancel_reason = fields.Selection([
        ('not_available', 'Customer is not available'),
        ('postpone', 'Customer asks to postpone'),
        ('wrong_info', 'Wrong information from Salesperson'),
        ('other', 'Other Reason')],
        string="Cancel Reason", required=True
    )

    other_reason = fields.Char(string="Specify Reason")

    def action_cancel_survey(self):
        survey_id = self.env.context.get('active_id')
        survey = self.env['xf.site.survey'].browse(survey_id)

        if survey:
            if survey.salesperson_id:
                reason_label = dict(self._fields['cancel_reason'].selection).get(self.cancel_reason)

                if self.cancel_reason == 'other' and self.other_reason:
                    reason_label = self.other_reason
                    
                survey.action_cancel_site_survey(reason_label)

        return {'type': 'ir.actions.act_window_close'}
