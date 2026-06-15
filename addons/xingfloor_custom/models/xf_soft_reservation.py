from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import datetime

AVAILABLE_PRIORITIES = [
    ('0', 'Normal'),
    ('1', 'Good'),
    ('2', 'Very Good'),
    ('3', 'Excellent')
]

class XfSoftReservation(models.Model):
    _name = 'xf.soft.reservation'
    _description = 'Soft Reservation'
    _order = 'sequence asc, delivery_date asc'

    name = fields.Char(string='Name', default=lambda self: _('New'))
    product_id = fields.Many2one('product.product', string='Product')
    salesperson_id = fields.Many2one('res.users', string='Salesperson', default=lambda self: self.env.user)
    reserve_qty = fields.Float(string='Reserve Qty')
    queue_qty = fields.Float(string='Queue Qty')
    effective_qty = fields.Float(string='Effective Qty')
    reserve_date = fields.Datetime(string='Reserve Date')
    jobsite_address = fields.Text(string='Jobsite Address')
    partner_id = fields.Many2one('res.partner', string='Partner')
    delivery_date = fields.Date(string='Delivery Date')
    po_details = fields.Text(string='Purchase Details')
    status = fields.Selection([
        ('reserved', 'Reserved'),
        ('waiting', 'In Queue'),
        ('partial', 'Partial Queue'),
    ], string='Status', compute="_compute_queue_status", store=True)
    sequence = fields.Integer('Sequence')
    priority = fields.Selection(AVAILABLE_PRIORITIES, "Evaluation", default='0')
    eta_date = fields.Datetime('ETA Date')
    uom_id = fields.Many2one('uom.uom', string="UoM")
    order_id = fields.Many2one('sale.order', string="Order", ondelete='cascade')
    lend_qty = fields.Float('Lend Qty')
    sale_line_id = fields.Many2one('sale.order.line')
    qty_available = fields.Float('On Hand', related="product_id.qty_available")

    @api.depends('queue_qty','reserve_qty')
    def _compute_queue_status(self):
        for rec in self:
            if rec.reserve_qty > 0 and rec.queue_qty == 0:
                rec.status = 'reserved'
            elif rec.reserve_qty == 0 and rec.queue_qty > 0:
                rec.status = 'waiting'
            else:
                rec.status = 'partial'



    def action_lend_to_order(self):
        self.ensure_one()
        order_id = self.env.context.get('lending_order_id')
        if not order_id:
            return
        order = self.env['sale.order'].browse(order_id)
        
        # Capture sequence and change status
        lent_sequence = self.sequence
        self.status = 'waiting'
        
        # Resume confirmation of the order, passing the stolen sequence
        return order.with_context(
            skip_soft_reserve_check=True,
            lent_product_id=self.product_id.id,
            lent_sequence=lent_sequence
        ).action_confirm()

    def action_view_history(self):
        self.ensure_one()
        return {
            'name': _('Soft Reservation History'),
            'type': 'ir.actions.act_window',
            'res_model': 'xf.soft.reservation.history',
            'view_mode': 'tree',
            'domain': [('reservation_id', '=', self.id)],
            'context': {'default_reservation_id': self.id},
            'target': 'new'
        }

    def action_open_lend_wizard(self):
        self.ensure_one()
        if not self.order_id:
            raise ValidationError("No sales order linked to this reservation.")
            
        
        lend_confirmation_ids = []
        reservations = self.env['xf.soft.reservation'].sudo().search([
            ('product_id', '=', self.product_id.id),
            ('status', 'in', ['reserved', 'partial']),
            ('id', '!=', self.id)
        ])
        
        for rv in reservations:
                
            confirm_vals = {
                'product_id': rv.product_id.id,
                'reserve_qty': rv.reserve_qty,
                'salesperson_id': rv.salesperson_id.id,
                'selected_line': False,
                'uom_id': rv.uom_id.id,
                'soft_reservation_id': rv.id,
                'queue': rv.sequence,
                'sale_id': rv.order_id.id if rv.order_id else False,
                'delivery_date': datetime.combine(rv.delivery_date, datetime.min.time()) if rv.delivery_date else False
            }
            lend_confirmation_ids.append((0, 0, confirm_vals))
            
        wiz_lines = [(0, 0, {
            'product_id': self.product_id.id,
            'needed_qty': self.queue_qty,
            'uom_id': self.uom_id.id,
            'lend_confirmation_ids': lend_confirmation_ids,
        })]
        
        wiz = self.env['xf.lend.soft.reservation.wizard'].sudo().create({
            'order_id': self.order_id.id,
            'line_ids': wiz_lines
        })
        
        lines_data = [{
            'line': self.sale_line_id.id,
            'reserve_qty': self.reserve_qty + self.queue_qty, # full qty needed
            'effective_qty': self.effective_qty,
            'status': self.status,
            'sequence': self.sequence
        }]
        
        return {
            'name': 'Lend Soft Reservation',
            'type': 'ir.actions.act_window',
            'res_model': 'xf.lend.soft.reservation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'form_view_ref': 'xingfloor_custom.view_xf_lend_soft_reservation_wizard_form', 'lines_data': lines_data},
            'res_id': wiz.id
        }