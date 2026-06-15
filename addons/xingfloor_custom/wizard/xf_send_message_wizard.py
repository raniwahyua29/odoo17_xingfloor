from odoo import models, fields, api
import json

class XfSendMessageWizard(models.TransientModel):
    _name = "xf.send.message.wizard"
    _description = "Xingfloor - Send Message into Driver Form in Calendar Kanban"

    picking_id = fields.Many2one("stock.picking")
    message = fields.Text(string="Message", required=True)
    send_to_work_order = fields.Boolean(string="Send to Work Order")
    task_id = fields.Many2one("project.task", string="Work Order Task")
    task_ids = fields.Many2many('project.task', 'xf_send_msg_wiz_task_rel','xf_snd_msg_id','task_id', string="Tasks")

    @api.model
    def default_get(self, fields):
        res = super(XfSendMessageWizard, self).default_get(fields)
        picking_id = self._context.get("active_id")
        res["picking_id"] = picking_id
        return res

    @api.onchange('send_to_work_order')
    def onchange_send_to_work_order(self):
        picking_id = int(self._context.get("active_id"))
        picking_id = self._context.get("active_id")
        picking = self.env["stock.picking"].browse(int(picking_id))

        if not picking_id:
            return {}

        installer_data = picking.installer_data if picking.installer_data else "{}"
        try:
            installer_data_json = json.loads(installer_data)
            task_ids = [line.get("task_id") for line in installer_data_json.get("lines", []) if line.get("task_id")]
        except Exception:
            task_ids = []
        tasks = self.env['project.task'].search([('id','in',task_ids)])
        self.task_ids = tasks

    def action_send_message(self):
        if not self.message:
            raise ValueError("Message cannot be empty.")
            
        if not self.picking_id:
            raise ValueError("Picking ID must be specified.")
            
        if self.send_to_work_order:
            self.task_id.sudo().message_post(
                body=self.message,
                message_type='comment',
                author_id=self.env.user.partner_id.id,
                subtype_xmlid='mail.mt_comment',
            )

            self.task_id._compute_last_comment()

            wizard_action = self.picking_id.action_assign_installer()

            wizard = self.env[wizard_action['res_model']].with_context(
                wizard_action['context']
            ).create({})

            wizard.action_confirm_assign_installer()

        
        else:
            self.picking_id.message_post(
                body=self.message,
                message_type='comment',
                author_id=self.env.user.partner_id.id,
                subtype_xmlid='mail.mt_comment',
            )

            self.picking_id._compute_last_comment()

        return {
        'type': 'ir.actions.client',
        'tag': 'reload', 
    }
