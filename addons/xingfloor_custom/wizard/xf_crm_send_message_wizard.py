from odoo import models, fields, api
from odoo.exceptions import UserError

class CrmSendMessageWizard(models.TransientModel):
    _name = "xf.crm.send.message.wizard"
    _description = "Send Message Wizard for CRM Lead"

    lead_id = fields.Many2one('crm.lead', string="Lead", readonly=True)
    message = fields.Text(string="Message", required=True)

    @api.model
    def default_get(self, fields):
        res = super().default_get(fields)
        active_id = self.env.context.get('active_id')
        if active_id:
            res['lead_id'] = active_id
        return res

    def action_send_message(self):
        if not self.message:
            raise UserError("Message cannot be empty.")

        if not self.lead_id or not self.lead_id.exists():
            raise UserError("CRM Lead record not found.")

        self.lead_id.message_post(
            body=self.message,
            message_type='comment',
            author_id=self.env.user.partner_id.id,
            subtype_xmlid='mail.mt_comment',
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }