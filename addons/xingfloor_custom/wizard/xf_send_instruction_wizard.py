
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import pytz

class XfSendInstructionWizard(models.TransientModel):
    _name = "xf.send.instruction.wizard"
    _description = 'Xingfloor Send Instruction Wizard'

    name = fields.Char("Name")
    sale_id = fields.Many2one('sale.order', string="Sale Order")
    instruction_text = fields.Text('Instruction')
    
    @api.model
    def default_get(self, fields):
        res = super(XfSendInstructionWizard, self).default_get(fields)
        context = dict(self._context or {})
        active_id = context.get('active_id')

        sale = self.env['sale.order'].sudo().browse(active_id)
        
        if sale:
            res.update({
                'sale_id': sale.id,
            })
            
        return res

    def action_send_instruction(self):
        self.sale_id.action_save_instruction(self.instruction_text)
        self.sale_id.action_set_related_model_instruction_note()