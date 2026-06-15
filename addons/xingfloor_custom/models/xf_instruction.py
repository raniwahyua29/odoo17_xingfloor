from odoo import models, fields, api, _
from datetime import datetime
from math import ceil
from odoo.exceptions import UserError, ValidationError

class XfInstruction(models.Model):
    _name = "xf.instruction"
    _description = 'Xingfloor Instruction'
    
    sale_id = fields.Many2one('sale.order')
    xf_user_type_id = fields.Many2one('xf.user.type',string="User Type")
    instruction_text = fields.Text('Instruction')
    user_id = fields.Many2one('res.users', string="Sender of the Instruction")
    state = fields.Selection(related="sale_id.state", store=False)

    def _prepare_unlink_message(self):
        return f"Instruction '{self.instruction_text}' by {self.user_id.name} deleted"

    def unlink(self):
        for record in self:
            sale_id = record.sale_id
            unlink_message = record._prepare_unlink_message()

            super(XfInstruction, record).unlink()

            if sale_id:
                sale_id.action_set_related_model_instruction_note()
                sale_id.message_post(body=unlink_message)