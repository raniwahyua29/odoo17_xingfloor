from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime

class XfLendSoftReservationWizard(models.TransientModel):
    _name = 'xf.lend.soft.reservation.wizard'
    _description = 'Lend Soft Reservation Wizard'

    order_id = fields.Many2one('sale.order', string="Order", required=True)
    line_ids = fields.One2many('xf.lend.soft.reservation.line.wizard', 'wizard_id', string="Lines")
    is_salesperson_restricted = fields.Boolean(compute='_compute_is_salesperson_restricted')

    def _compute_is_salesperson_restricted(self):
        for rec in self:
            rec.is_salesperson_restricted = self.env.user.has_group('xingfloor_custom.xf_group_salesperson_1') or self.env.user.has_group('xingfloor_custom.xf_group_salesperson_2')

    def action_wait_shipment(self):
        lines_data = self.env.context.get('lines_data')
        proceed_planning = self.order_id.so_state != 'waiting_admin_approval' and not self.order_id.is_reserve_order
        return self.order_id.with_context(wait_shipment=True, proceed_planning=proceed_planning, status='waiting')._confirmation_soft_reservation(lines_data)

    def action_lend(self):
        if self.is_salesperson_restricted:
            raise ValidationError("You do not have permission to lend stock. Please request an administrator.")
            
        lines_data = self.env.context.get('lines_data')
        short_product_ids = self.line_ids.mapped('product_id').ids
        
        valid_reservation_ids = []
        best_seq_dict = {}
        borrowed_from_orders = []
        lend_qty_dict = {}

        for line in self.line_ids:
            confirm_data = line.lend_confirmation_ids.filtered(lambda x: x.selected_line)
            wrong_quantities = line.lend_confirmation_ids.filtered(lambda x: x.lend_qty > x.reserve_qty)
            count = sum(confirm_data.mapped('lend_qty'))
            if not confirm_data:
                raise ValidationError("Please select the date and input lend quantity first!")
            if count > line.needed_qty:
                raise ValidationError("The total lend qty cannot be more than the needed qty.")
            if wrong_quantities:
                raise ValidationError("Sorry, you cannot input lend quantity more than queue quantity.")

            lend_qty_dict[line.product_id.id] = count
            borrowed_from = []

            lender_srs = confirm_data.mapped('soft_reservation_id')
            borrower_sr = self.env['xf.soft.reservation'].sudo().search([
                ('product_id', '=', line.product_id.id),
                ('order_id', '=', self.order_id.id)
            ], limit=1)
            borrower_old_seq = borrower_sr.sequence if borrower_sr else None

            if borrower_old_seq is not None:
                effective_borrower_seq = borrower_old_seq
            else:
                last_sr = self.env['xf.soft.reservation'].sudo().search([
                    ('product_id', '=', line.product_id.id)
                ], order='sequence desc', limit=1)
                effective_borrower_seq = (last_sr.sequence or 0) + 1

            lenders_sorted = lender_srs.sorted(key=lambda r: r.sequence)
            worst_lender = lenders_sorted[-1] if lenders_sorted else None
            
            lender_seq_map = {}
            if worst_lender:
                best_seq = worst_lender.sequence
                for lender in lenders_sorted:
                    if lender.id == worst_lender.id:
                        lender_seq_map[lender.id] = effective_borrower_seq
                    else:
                        lender_seq_map[lender.id] = lender.sequence
            else:
                best_seq = effective_borrower_seq

            for sr in confirm_data:
                lend_amount = sr.lend_qty
                if lend_amount <= 0:
                    continue
                    
                prev_sr = sr.soft_reservation_id
                prev_seq = prev_sr.sequence
                next_seq = lender_seq_map[prev_sr.id]

                borrowed_from.append(prev_sr.order_id.name)
                borrowed_from_orders.append(prev_sr.order_id.name)

                sale_line = prev_sr.sale_line_id
                if sale_line:
                    moves = sale_line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
                    move_orig_ids = moves.mapped('move_orig_ids')
                    if move_orig_ids:
                        for mv in move_orig_ids:
                            mv.write({'quantity': 0})
                        move_orig_ids._do_unreserve()
                    else:
                        for mv in moves:
                            mv.write({'quantity': 0})
                        moves._do_unreserve()

                eta_date = False
                po_details = False
                incoming_pos = self.env['purchase.order.line'].sudo().search([
                    ('product_id', '=', line.product_id.id),
                    ('state', 'in', ['purchase', 'done'])
                ], order='date_planned asc')
                incoming_po = incoming_pos.filtered(lambda p: p.qty_received < p.product_qty)
                
                prior_queued = self.env['xf.soft.reservation'].sudo().search([
                    ('product_id', '=', line.product_id.id),
                    ('queue_qty', '>', 0),
                    ('sequence', '<', prev_seq)
                ])
                prior_queue_qty = sum(prior_queued.mapped('queue_qty'))
                total_incoming = sum(p.product_qty - p.qty_received for p in incoming_po)
                available_for_this = total_incoming - prior_queue_qty
                
                if incoming_po and available_for_this > 0:
                    first_po = incoming_po[0]
                    eta_date = first_po.date_planned or first_po.order_id.date_planned
                    if available_for_this >= (prev_sr.queue_qty + lend_amount):
                        po_details = f"Covered by PO {first_po.order_id.name}"
                    else:
                        po_details = f"Partially covered by PO {first_po.order_id.name}"
                else:
                    po_details = "Need to do adjustment or Purchase Order"

                prev_sr.sudo().write({
                    'sequence': next_seq,
                    'status': 'waiting',
                    'reserve_date': datetime.now(),
                    'reserve_qty': prev_sr.reserve_qty - lend_amount,
                    'queue_qty': prev_sr.queue_qty + lend_amount,
                    'eta_date': eta_date,
                    'po_details': po_details
                })
                
                # Log history for lent out stock
                history_amount = int(lend_amount) if float(lend_amount).is_integer() else lend_amount
                self.env['xf.soft.reservation.history'].sudo().create({
                    'reservation_id': prev_sr.id,
                    'action_type': 'lent',
                    'description': f"Stock of {history_amount} {prev_sr.uom_id.name} in {prev_sr.name} lend to {self.order_id.name}",
                    'user_id': self.env.user.id,
                    'recipient_id': prev_sr.salesperson_id.id
                })

            if best_seq is not None:
                if line.product_id.id not in best_seq_dict or best_seq < best_seq_dict[line.product_id.id]:
                    best_seq_dict[line.product_id.id] = best_seq

            # Update the reserve_date of the borrower SO lines to now
            for l_data in lines_data:
                so_line = self.env['sale.order.line'].sudo().browse(l_data['line'])
                if so_line.product_id.id == line.product_id.id:
                    so_line.write({'reserve_date': datetime.now()})



        unique_borrowed = list(set(borrowed_from_orders))
        new_so = self.order_id._origin.with_context(
            confirm_lend=True,
            best_seq_dict=best_seq_dict,
            borrowed_from_order=", ".join(unique_borrowed),
            lend_qty_dict=lend_qty_dict
        ).sudo()._confirmation_soft_reservation(lines_data)

        # Re-sequence all reservations for these products to keep them contiguous
        for product_id in short_product_ids:
            all_srs = self.env['xf.soft.reservation'].sudo().search([
                ('product_id', '=', product_id),
            ], order='sequence asc, id asc')
            for i, sr in enumerate(all_srs, 1):
                if sr.sequence != i:
                    sr.sudo().write({'sequence': i})

        pickings = self.order_id.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        for picking in pickings:
            picking.action_assign()
            
        if self.order_id.so_state != 'waiting_admin_approval' and not self.order_id.is_reserve_order and not self.env.context.get('from_soft_reservation'):
            return self.order_id.action_confirm_planning()

    def action_cancel(self):
        if self.env.context.get('is_from_soft_reservation_list'):
            return True
        return self.action_wait_shipment()


class XfLendSoftReservationLineWizard(models.TransientModel):
    _name = 'xf.lend.soft.reservation.line.wizard'
    _description = 'Lend Soft Reservation Line Wizard'

    wizard_id = fields.Many2one('xf.lend.soft.reservation.wizard', string="Wizard")
    product_id = fields.Many2one('product.product', string="Product")
    needed_qty = fields.Float(string="Needed Stock")
    uom_id = fields.Many2one('uom.uom', 'UoM')
    lend_confirmation_ids = fields.One2many('xf.lend.confirmation.wizard','lend_soft_reservation_line_id')

class XfLendConfirmationWizard(models.TransientModel):
    _name = 'xf.lend.confirmation.wizard'
    _description = 'Lend Confirmation Wizard'

    lend_soft_reservation_line_id = fields.Many2one('xf.lend.soft.reservation.line.wizard')
    product_id = fields.Many2one('product.product', 'Product')
    reserve_qty = fields.Float('Queue Qty')
    salesperson_id = fields.Many2one('res.users', 'Salesperson')
    selected_line = fields.Boolean()
    uom_id = fields.Many2one('uom.uom', 'UoM')
    lend_qty = fields.Float('Lend Qty')
    soft_reservation_id = fields.Many2one('xf.soft.reservation')
    queue = fields.Integer('Queue No.')
    sale_id = fields.Many2one('sale.order')
    delivery_date = fields.Datetime('Delivery Date')
    is_salesperson_restricted = fields.Boolean(compute='_compute_is_salesperson_restricted')

    def _compute_is_salesperson_restricted(self):
        for rec in self:
            rec.is_salesperson_restricted = self.env.user.has_group('xingfloor_custom.xf_group_salesperson_1') or self.env.user.has_group('xingfloor_custom.xf_group_salesperson_2')

    @api.onchange('lend_qty')
    def _onchange_lend_qty(self):
        if self.lend_qty > 0:
            self.selected_line = True
        else:
            self.selected_line = False