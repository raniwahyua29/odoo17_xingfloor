from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime, timedelta

class XfRequestPostponeWizard(models.TransientModel):
    _name = "xf.request.postpone.wizard"
    _description = 'Xingfloor Request Postpone Wizard'

    task_id = fields.Many2one('project.task', string="Task")
    picking_id = fields.Many2one('stock.picking', string="Picking")
    postpone_reason = fields.Text(string="Postpone Reason")
    is_request_date = fields.Boolean("Request New Date", help="If you don't request a new date, the administrator's confirmation of this postponement will result in the task date being deleted")
    postpone_request_date = fields.Datetime(string="Requested Installation Date")
    show_postpone_request_date = fields.Boolean(compute='_compute_field_visibility')
    hide_is_request_date = fields.Boolean(compute='_compute_field_visibility')
    is_rejected_work_permit = fields.Boolean('Is Rejected Work Permit')

    @api.depends('picking_id')
    def _compute_field_visibility(self):
        for record in self:
            record.show_postpone_request_date = bool(record.picking_id)
            record.hide_is_request_date = bool(record.picking_id)

    @api.model
    def default_get(self, fields):
        res = super().default_get(fields)
        if self.env.context.get("default_task_id"):
            res["task_id"] = self.env.context.get("default_task_id")

        if self.env.context.get("default_picking_id"):
            res["picking_id"] = self.env.context.get("default_picking_id")
        return res

    def action_submit_postpone_request(self):
        self.ensure_one()
        recipients = self.env.ref('xingfloor_custom.xf_group_admin').users
        summary = "Postpone Request"
        notes = "You have received new postpone request."
        requestor = self.env.user

        if self.task_id:
            if self.is_request_date:
                is_red = self.task_id._check_red_installation_date(self.postpone_request_date)
                if is_red:
                    raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")
                
                vals = {
                    'state': '06_postpone_requested',
                    'postpone_reason': self.postpone_reason,
                    'postpone_request_date': self.postpone_request_date if self.is_request_date else False,
                    'is_rejected_work_permit': self.is_rejected_work_permit,
                    'postpone_requestor': requestor,
                }
                
                if self.task_id.state not in ['06_postpone_requested', '05_postpone', '07_continue_next_time', '08_continue_next_time_requested']:
                    vals['previous_state'] = self.task_id.state
                    
                self.task_id.sudo().write(vals)
                self.task_id.send_notification(recipients, summary, notes)
            if not self.is_request_date:
                vals = {
                    'state': '05_postpone',
                    'installation_date': '',
                    'postpone_requestor': requestor,
                }
                
                if self.task_id.state not in ['06_postpone_requested', '05_postpone', '07_continue_next_time', '08_continue_next_time_requested']:
                    vals['previous_state'] = self.task_id.state
                    
                self.task_id.sudo().write(vals)
                self.task_id.sudo().action_rejected_work_permit()
                self.task_id.send_notification(recipients, summary, notes)
        
        if self.picking_id:
            is_red = self.picking_id._check_red_date(self.postpone_request_date)
            if is_red:
                raise ValidationError("The delivery date exceeds the maximum daily deliveries. Please select another date or ask administrator to overwrite maximum daily deliveries.")
            self.picking_id.sudo().write({
                'state': 'postpone_requested',
                'previous_state': self.picking_id.state,
                'postpone_reason': self.postpone_reason,
                'postpone_request_date': self.postpone_request_date,
                'postpone_requestor': requestor,
            })
            self.picking_id.send_notification(recipients, summary, notes)

        return 
    