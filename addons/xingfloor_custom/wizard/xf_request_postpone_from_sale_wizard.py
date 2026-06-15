from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime, timedelta

class XfRequestPostponeFromSaleWizard(models.TransientModel):
    _name = "xf.request.postpone.from.sale.wizard"
    _description = 'Xingfloor Request Postpone From Sale Wizard'

    postpone_type = fields.Selection([
        ('task', 'Work Order'),
        ('picking', 'Delivery Order'),
    ], string="Postpone Task Type")
    task_id = fields.Many2one('project.task', string="Task")
    picking_ids = fields.Many2many('stock.picking', string="Deliveries")
    picking_ids_readonly = fields.Boolean("Picking Readonly", compute="_compute_picking_ids_readonly")
    available_picking_ids = fields.Many2many( 'stock.picking','xf_postpone_wizard_available_picking_rel','wizard_id','picking_id',string="Available Pickings")
    postpone_reason = fields.Text(string="Postpone Reason")
    is_request_date = fields.Boolean("Request New Date", help="If you don't request a new date, the administrator's confirmation of this postponement will result in the task date being deleted")
    installation_date = fields.Datetime(string="Requested Installation Date")
    delivery_date = fields.Datetime(string="Requested Delivery Date")
    is_rejected_work_permit = fields.Boolean('Is Rejected Work Permit')

    def action_submit_postpone_request(self):
        self.ensure_one()
        recipients = self.env.ref('xingfloor_custom.xf_group_admin').users
        summary = "Postpone Request"
        notes = "You have received new postpone request."
        requestor = self.env.user
        
        tomorrow = datetime.now() + timedelta(days=1)

        if self.postpone_type == 'task':
            if self.is_request_date:
                is_red = self.task_id._check_red_installation_date(self.installation_date)
                if is_red:
                    raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")
                self.task_id.sudo().write({
                    'state': '06_postpone_requested',
                    'previous_state': self.task_id.state,
                    'postpone_reason': self.postpone_reason,
                    'postpone_request_date': self.installation_date if self.installation_date else tomorrow,
                    'is_rejected_work_permit': self.is_rejected_work_permit,
                    'postpone_requestor': requestor,
                })
                self.task_id.send_notification(recipients, summary, notes)
            if not self.is_request_date:
                self.task_id.sudo().write({
                    'state': '06_postpone_requested',
                    'previous_state': self.task_id.state,
                    'postpone_reason': self.postpone_reason,
                    'postpone_request_date': self.installation_date if self.installation_date else tomorrow,
                    'is_rejected_work_permit': self.is_rejected_work_permit,
                    'postpone_requestor': requestor,
                })
                self.task_id.sudo().action_rejected_work_permit()
                self.task_id.send_notification(recipients, summary, notes)
        
        if self.postpone_type == 'picking' and self.picking_ids:
            for picking in self.picking_ids:
                is_red = picking._check_red_date(self.delivery_date)
                if is_red:
                    raise ValidationError(
                        "The delivery date exceeds the maximum daily deliveries. "
                        "Please select another date or ask administrator to overwrite."
                    )
                picking.sudo().write({
                    'state': 'postpone_requested',
                    'previous_state': picking.state,
                    'postpone_reason': self.postpone_reason,
                    'postpone_request_date': self.delivery_date if self.delivery_date else tomorrow,
                    'postpone_requestor': requestor,
                })
                picking.send_notification(recipients, summary, notes)

        return
    
    @api.depends("available_picking_ids")
    def _compute_picking_ids_readonly(self):
        for rec in self:
            rec.picking_ids_readonly = len(rec.available_picking_ids) == 1

    @api.depends('picking_ids')
    def _compute_available_pickings(self):
        for rec in self:
            # Ambil hanya DO dari picking_ids (misal outgoing dan tidak cancel)
            rec.available_picking_ids = rec.picking_ids.filtered(
                lambda p: p.picking_type_id.code == 'outgoing' and p.state != 'cancel'
            )