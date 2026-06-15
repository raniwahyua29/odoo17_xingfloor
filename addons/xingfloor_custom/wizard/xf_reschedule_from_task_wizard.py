from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta

class XfRescheduleFromTaskWizard(models.TransientModel):
    _name = "xf.reschedule.from.task.wizard"
    _description = "Xingfloor Reschedule From Task Wizard"

    sale_order_id = fields.Many2one('sale.order', string="Sales Order")
    installation_date = fields.Datetime('Installation Date')
    reason_id = fields.Many2one('xf.reason.list.master','Reason')
    reschedule_text_reason = fields.Char('Other Reason')
    xf_reschedule_from_task_line_wiz_ids = fields.One2many('xf.reschedule.from.task.line.wizard', 'xf_reschedule_from_task_wiz_id')
    is_other_reason = fields.Boolean('Is Other Reason', related="reason_id.is_other_reason")
    installer_ids = fields.Many2many('res.users', string='Installer')



    @api.model
    def default_get(self, fields):
        res = super(XfRescheduleFromTaskWizard, self).default_get(fields)
        context = dict(self._context or {})
        active_id = context.get('active_id')

        task = self.env['project.task'].browse(active_id)
        user_type = self.env.user.xf_user_type_ids.mapped('type')
        if 'admin' not in user_type:
            raise ValidationError("Sorry, you are not allowed to reschedule. Please contact the admin.")

        if task:

            lines = []
            values = {
                'task_id': task.id,
                'installation_date': task.installation_date,
            }
            lines.append((0,0,values))


            res.update({ 
                'sale_order_id' : task.sale_order_id.id,
                'installation_date': task.sale_order_id.installation_date,
                'installer_ids': task.sale_order_id.installer_ids,
                'xf_reschedule_from_task_line_wiz_ids': lines
            })

        return res
    
    def action_submit_reassign(self):
        for task in self:
            context = dict(task._context or {})
            active_id = context.get('active_id')
            task_id = task.env['project.task'].browse(active_id)
            if set(task_id.installer_ids.ids) != set(self.installer_ids.ids):
                task_id.write({'installer_ids': self.installer_ids.ids})

    def action_submit_reschedule(self):
        self.ensure_one()
        context = dict(self.env.context or {})
        active_id = context.get("active_id")

        if not active_id:
            raise ValidationError(_("No active task found."))

        task = self.env["project.task"].browse(active_id)

        if not task:
            raise ValidationError(_("Invalid project task record."))

        if not self.installation_date:
            raise ValidationError(_("Please select a new installation date."))
        is_red = task._check_red_installation_date(self.installation_date)
        if is_red:
            raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")

        reschedule_reason = self.reason_id.name
        if self.is_other_reason and self.reschedule_text_reason:
            reschedule_reason += f". {self.reschedule_text_reason}"

        task.write({
            "installation_date": self.installation_date,
        })

        if task.sale_order_id:
            task.sale_order_id.with_context(
                reschedule_reason=reschedule_reason,
                skip_planning_onchange_sale=True,
            ).write({
                "installation_date": self.installation_date,
            })

        return {"type": "ir.actions.act_window_close"}
    
    
class XfRescheduleFromTaskLineWizard(models.TransientModel):
    _name = 'xf.reschedule.from.task.line.wizard'
    _description = 'Xingfloor Reschedule From Task Line Wizard'

    xf_reschedule_from_task_wiz_id = fields.Many2one('xf.reschedule.from.task.wizard')
    task_id = fields.Many2one('project.task', string="Work Orders")
    installation_date = fields.Datetime('Installation Date')
