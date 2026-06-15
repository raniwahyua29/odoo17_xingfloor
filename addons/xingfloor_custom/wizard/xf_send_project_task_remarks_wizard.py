from odoo import _, api, fields, models

class XfProjectTaskRemarksWizard(models.TransientModel):
    _name = "xf.send.project.task.remarks.wizard"
    _description = "Xingfloor Send Project Task Remarks Wizard"

    task_id = fields.Many2one('project.task', string="Task", required=True)
    remark_text = fields.Text(string="Remark", required=True)
    user_id = fields.Many2one('res.users', string="User", default=lambda self: self.env.user, required=True)

    @api.model
    def default_get(self, fields):
        res = super(XfProjectTaskRemarksWizard, self).default_get(fields)
        context = dict(self._context or {})
        active_id = context.get('active_id')

        project_task_id = self.env['project.task'].sudo().browse(active_id)
        
        if project_task_id:
            res.update({
                'task_id': project_task_id.id,
            })
            
        return res

    def action_send_remark(self):
        self.task_id.action_save_remark(self.remark_text)