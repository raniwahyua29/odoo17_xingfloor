from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class XfProjectTaskRemarks(models.Model):
    _name = "xf.project.task.remarks"
    _description = "Xingfloor Project Task Remarks"

    task_id = fields.Many2one('project.task', string="Task", required=True)
    remark_text = fields.Text(string="Remark", required=True)
    user_id = fields.Many2one('res.users', string="User", default=lambda self: self.env.user, required=True)

    def _prepare_unlink_message(self):
        return f"Remark '{self.remark_text}' by {self.user_id.name} deleted"

    def unlink(self):
        for record in self:
            task_id = record.task_id
            unlink_message = record._prepare_unlink_message()

            if self.env.user.id != record.user_id.id:
                raise ValidationError(_("You can only delete your own remarks."))

            super(XfProjectTaskRemarks, record).unlink()

            if task_id:
                task_id.message_post(body=unlink_message)