from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime, timedelta, date

class XfRequestContinueNextTimeWizard(models.TransientModel):
    _name = "xf.request.continue.next.time.wizard"
    _description = "Xf Request Continue Next Time Wizard"

    task_id = fields.Many2one('project.task', string="Task")
    reason = fields.Text(string="Reason")
    installation_date = fields.Datetime("Installation Date")
    requestor = fields.Many2one('res.users', string="Requestor")
    continue_next_time_request_date = fields.Datetime('Requested Installation Date')
    
    def default_get(self, fields):
        res = super(XfRequestContinueNextTimeWizard, self).default_get(fields)
        context = dict(self._context or {})
        
        active_id = context.get('active_id')

        task = self.env['project.task'].sudo().browse(active_id)
        if task:
            res.update({
                'task_id': task.id, 
                'installation_date': task.installation_date, 
                'requestor': self.env.user.id,
                'continue_next_time_request_date': datetime.now() + timedelta(days=1),
            })
            
        return res
    
    def action_request_continue_next_time(self):
        self.ensure_one()
        recipients = self.env.ref('xingfloor_custom.xf_group_admin').users
        summary = "Continue Next TIme Request"
        notes = "You have received new continue next time request."

        if self.task_id and self.installation_date:
            is_red = self.task_id._check_red_installation_date(self.installation_date)
            if is_red:
                raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")
            
            vals = {
                'state': '08_continue_next_time_requested',
                'continue_next_time_reason': self.reason,
                'installation_date': self.installation_date,
                'continue_next_time_requestor': self.requestor,
                'continue_next_time_request_date': self.continue_next_time_request_date,
            }
            
            formatted_date = self.continue_next_time_request_date.strftime('%d/%m/%Y')
            values = {
                'name': str(formatted_date),
                'user_ids': self.env.user,
                'is_continue_next_time': True,
                'project_task_id': self.task_id.id,
            }
            subtask = self.env['xf.project.subtask'].create(values)
            subtask.write({'state': 'continue'})

            if self.task_id.state not in ['06_postpone_requested', '05_postpone', '07_continue_next_time', '08_continue_next_time_requested']:
                vals['previous_state'] = self.task_id.state
                
            self.task_id.sudo().write(vals)
            self.task_id.send_notification(recipients, summary, notes)