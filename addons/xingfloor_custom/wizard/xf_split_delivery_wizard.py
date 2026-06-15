from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)

class XfSplitDeliveryWizard(models.TransientModel):
    _name = "xf.split.delivery.wizard"
    _description = 'Xingfloor Split Delivery Wizard'

    split_count = fields.Integer('Split Into')
    split_delivery_list_ids = fields.One2many('xf.split.delivery.list.wizard','split_delivery_id')
    picking_id = fields.Many2one('stock.picking', 'Picking')

    @api.model
    def default_get(self, fields):
        res = super(XfSplitDeliveryWizard, self).default_get(fields)
        context = dict(self._context or {})
        active_id = context.get('active_id')
        picking_id = self.env['stock.picking'].browse(active_id)

        if picking_id:
            res.update({
                'picking_id': picking_id.id,
            })
        return res

    def _ensure_unique_picking_name(self, base_name, number, company_id):
        """
        Ensure picking name is unique by adding suffix if necessary
        """
        proposed_name = f"{base_name}-{number}"

        existing = self.env['stock.picking'].search([
            ('name', '=', proposed_name),
            ('company_id', '=', company_id)
        ], limit=1)

        if not existing:
            return proposed_name

        suffix_ord = ord('A')
        while suffix_ord <= ord('Z'):
            suffix = chr(suffix_ord)
            unique_name = f"{proposed_name}{suffix}"

            existing = self.env['stock.picking'].search([
                ('name', '=', unique_name),
                ('company_id', '=', company_id)
            ], limit=1)

            if not existing:
                return unique_name

            suffix_ord += 1

        import time
        timestamp = str(int(time.time()))[-4:]
        return f"{proposed_name}T{timestamp}"

    def _get_split_sequence_numbers(self, base_name, sale_order_id, current_picking_name, count):
        """
        Get sequential numbers for split pickings - replace current picking number + add consecutive numbers
        """
        existing_pickings = self.env['stock.picking'].search([
            ('sale_id', '=', sale_order_id),
            ('name', 'like', f"{base_name}-%")
        ])

        used_numbers = []
        current_number = None

        for picking in existing_pickings:
            name_parts = picking.name.split('-')
            if len(name_parts) >= 4:
                try:
                    last_part = name_parts[-1]
                    if last_part.isdigit():
                        number = int(last_part)
                        if picking.name == current_picking_name:
                            current_number = number
                        else:
                            used_numbers.append(number)
                except (ValueError, IndexError):
                    continue

        if current_number is None:
            current_number = 1

        result_numbers = []
        next_number = current_number

        for i in range(count):
            while next_number in used_numbers:
                next_number += 1

            result_numbers.append(next_number)
            used_numbers.append(next_number)
            next_number += 1

        return result_numbers

    def action_split(self):
        if self.split_count == 1:
            raise ValidationError("Please input the split count!")

        # Hitung total original qty
        original_product_totals = {}
        for move in self.picking_id.move_ids_without_package:
            product_id = move.product_id.id
            original_product_totals[product_id] = original_product_totals.get(product_id, 0) + move.product_uom_qty

        # Hitung total wizard qty dan fix inconsistent fields jika ada
        wizard_product_totals = {}
        inconsistent_lines = []
        for pick in self.split_delivery_list_ids:
            for line in pick.split_delivery_list_line_ids:
                product_id = line.product_id.id

                if abs(line.quantity - line.product_uom_qty) > 0.01:
                    inconsistent_lines.append(line)
                    _logger.warning(
                        "Inconsistency detected for product %s: quantity=%s, product_uom_qty=%s. Auto-fixing by using quantity field.",
                        line.product_id.name, line.quantity, line.product_uom_qty
                    )
                    line.product_uom_qty = line.quantity

                wizard_product_totals[product_id] = wizard_product_totals.get(product_id, 0) + line.quantity

        # Validasi total qty
        for product_id in original_product_totals:
            original_total = original_product_totals[product_id]
            wizard_total = wizard_product_totals.get(product_id, 0)
            if abs(original_total - wizard_total) > 0.01:
                product = self.env['product.product'].browse(product_id)
                raise ValidationError(
                    _("Total quantity for product '%s' must be exactly %.2f. Current total is %.2f.")
                    % (product.display_name, original_total, wizard_total)
                )

        if inconsistent_lines:
            _logger.info("Auto-fixed %s inconsistent quantity lines.", len(inconsistent_lines))

        # Inisialisasi
        new_transfers = self.env['stock.picking']
        picking_name_list = []
        prepare_name_list = []

        current_name = self.picking_id.name
        name_parts = current_name.split('-')
        base_name = '-'.join(name_parts[:-1]) if len(name_parts) >= 4 and name_parts[-1].isdigit() else current_name

        split_count = len(self.split_delivery_list_ids)
        sequential_numbers = self._get_split_sequence_numbers(
            base_name,
            self.picking_id.sale_id.id if self.picking_id.sale_id else False,
            self.picking_id.name,
            split_count
        )

        sorted_picks = self.split_delivery_list_ids.sorted('delivery_date')

        # Cari PICK yang terkait dengan DO yang sedang di-split (SEMUA status)
        move_orig_ids = self.picking_id.move_ids_without_package.mapped('move_orig_ids')
        prepare_ids = move_orig_ids.mapped('picking_id')
        linked_pick = self.env['stock.picking'].search([
            ('id', 'in', prepare_ids.ids)
        ], order='id desc', limit=1)

        _logger.info("Splitting DO: %s", self.picking_id.name)
        if linked_pick:
            _logger.info("Found linked PICK: %s with state: %s", linked_pick.name, linked_pick.state)
        else:
            _logger.info("No linked PICK found")

        prepares = self.env['stock.picking']  # default empty
        for i, pick in enumerate(sorted_picks):
            current_seq = sequential_numbers[i]
            final_pick_name = f"{base_name}-{current_seq}"

            # Hanya buat PICK baru jika PICK asli belum done
            prepares = self.env['stock.picking']
            if linked_pick and linked_pick.state != 'done':
                prepares = linked_pick

            import uuid
            temp_name = f"TEMP-SPLIT-{uuid.uuid4().hex[:8]}"
            new_pick = self.picking_id.with_context(is_split=True).copy({
                'name': temp_name,
                'scheduled_date': pick.delivery_date,
            })

            new_prepare = self.env['stock.picking']
            if prepares:
                temp_prepare_name = f"TEMP-PREP-{uuid.uuid4().hex[:8]}"
                new_prepare = prepares.with_context(is_split=True).copy({
                    'name': temp_prepare_name,
                    'scheduled_date': pick.delivery_date,
                })

            new_transfers += new_pick + new_prepare

            # Cek qty nol semua
            zero_quantity = pick.split_delivery_list_line_ids.filtered(lambda x: x.quantity == 0)
            if len(zero_quantity) == len(pick.split_delivery_list_line_ids):
                raise ValidationError("You cannot assign 0 quantity for all lines!")

            # Kelompokkan per produk
            wizard_product_lines = {}
            for line in pick.split_delivery_list_line_ids:
                wizard_product_lines.setdefault(line.product_id.id, []).append(line)

            # Update move sesuai wizard
            for product_id, wizard_lines in wizard_product_lines.items():
                move_lines = new_pick.move_ids_without_package.filtered(lambda x: x.product_id.id == product_id)
                prepare_lines = new_prepare.move_ids_without_package.filtered(lambda x: x.product_id.id == product_id)
                total_wizard_qty = sum(line.quantity for line in wizard_lines)

                if move_lines:
                    if len(move_lines) == 1:
                        move_line = move_lines[0]
                        prepare_line = prepare_lines[0] if prepare_lines else False
                        move_line.write({
                            'product_uom_qty': total_wizard_qty,
                            'move_orig_ids': [(6,0,[prepare_line.id])] if prepare_line else False,
                        })
                        if prepare_line:
                            prepare_line.write({
                                'product_uom_qty': total_wizard_qty,
                                'move_dest_ids': [(6,0,[move_line.id])]
                            })
                    else:
                        for j, move_line in enumerate(move_lines):
                            assigned_qty = total_wizard_qty if j == 0 else 0
                            prepare_line = prepare_lines[j] if j < len(prepare_lines) else False
                            move_line.write({
                                'product_uom_qty': assigned_qty,
                                'move_orig_ids': [(6,0,[prepare_line.id])] if prepare_line else False,
                            })
                            if prepare_line:
                                prepare_line.write({
                                    'product_uom_qty': assigned_qty,
                                    'move_dest_ids': [(6,0,[move_line.id])]
                                })

            # Confirm + assign DO dan PICK baru
            new_pick.action_confirm()
            new_pick.action_assign()
            if new_prepare:
                new_prepare.action_confirm()
                new_prepare.action_assign()

            # LOGIKA UTAMA: Set prepared_qty dan quantity berdasarkan status PICK yang terkait atau status DO sendiri (jika 1-step)
            has_internal = any(p.picking_type_code == 'internal' for p in self.picking_id.sale_id.picking_ids) if self.picking_id.sale_id else False
            is_prepared_logic = False
            if has_internal:
                if linked_pick and linked_pick.state == 'done':
                    is_prepared_logic = True
            else:
                if self.picking_id.is_prepared or self.picking_id.state == 'done':
                    is_prepared_logic = True

            for move in new_pick.move_ids_without_package:
                if move.state != 'done':  # Hanya update jika move belum done
                    if is_prepared_logic:
                        # PICK yang terkait DONE atau 1-step DO prepared -> DO qty = product_uom_qty
                        _logger.info("Setting DO quantities to %s for product %s", move.product_uom_qty, move.product_id.name)
                        move.write({
                            'prepared_qty': move.product_uom_qty,
                            'quantity': move.product_uom_qty,
                        })
                        for move_line in move.move_line_ids:
                            if move_line.state != 'done':
                                move_line.write({'quantity': move.product_uom_qty})
                    else:
                        # PICK yang terkait belum DONE atau 1-step DO unprepared -> DO qty = 0
                        _logger.info("Setting DO quantities to 0 for product %s", move.product_id.name)
                        move.write({
                            'prepared_qty': 0,
                            'quantity': 0,
                        })
                        for move_line in move.move_line_ids:
                            if move_line.state != 'done':
                                move_line.write({'quantity': 0})

            # Set quantity untuk PICK baru jika ada
            if new_prepare:
                for move in new_prepare.move_ids_without_package:
                    if move.state != 'done':
                        move.write({
                            'prepared_qty': move.product_uom_qty,
                            'quantity': move.product_uom_qty,
                        })
                        for move_line in move.move_line_ids:
                            if move_line.state != 'done':
                                move_line.write({'quantity': move.product_uom_qty})

            # Set products_availability berdasarkan status PICK yang terkait atau status DO sendiri (jika 1-step)
            if is_prepared_logic:
                new_pick.sudo().write({'products_availability': 'available'})
            else:
                new_pick.sudo().write({'products_availability': 'waiting'})

            # Simpan nama final
            picking_name_list.append((new_pick.id, final_pick_name))
            if new_prepare:
                prepare_base_name = '-'.join((prepares.name or '').split('-')[:3])
                final_prepare_name = f"{prepare_base_name}-{current_seq}"
                prepare_name_list.append((new_prepare.id, final_prepare_name))

        # Posting message
        for new in new_transfers:
            body = "This picking has been split from %s" % (self.picking_id.name)
            new.message_post(body=body)

        sale_id = self.picking_id.sale_id.id if self.picking_id.sale_id else False

        if self.split_delivery_list_ids:
            self.split_delivery_list_ids.unlink()
        if self.picking_id:
            self.picking_id.with_context(split_delivery=True).unlink()
        if prepares:
            prepares.with_context(split_delivery=True).unlink()

        # Update nama DO dan PREP secara langsung via SQL (efektif untuk bulk rename)
        for pick_id, final_name in picking_name_list:
            self.env.cr.execute("""
                UPDATE stock_picking 
                SET name = %s 
                WHERE id = %s
            """, (final_name, pick_id))

        for prep_id, final_name in prepare_name_list:
            self.env.cr.execute("""
                UPDATE stock_picking 
                SET name = %s 
                WHERE id = %s
            """, (final_name, prep_id))

        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    @api.onchange('split_count')
    def onchange_split_count(self):
        if self.split_count > 0:
            if self.split_count == 1:
                raise ValidationError("Please split more than 1")

            self.update({'split_delivery_list_ids': False})
            deliveries = self.env['xf.split.delivery.list.wizard']
            for i in range(self.split_count):
                number = i + 1
                name = self.picking_id.name
                check_name = name.split('-')
                if len(check_name) > 3:
                    name = self.picking_id.name[:-2]
                delivery = self.env['xf.split.delivery.list.wizard'].create({
                    'picking_name': f"{name}-{number}",
                    'delivery_date': self.picking_id.scheduled_date,
                    'split_delivery_id': self.id
                })
                split_delivery_list_line_ids = []
                for move in self.picking_id.move_ids_without_package:
                    values = {
                        'product_id': move.product_id.id,
                        'quantity': move.quantity,
                        'product_uom_qty': move.product_uom_qty
                    }
                    split_delivery_list_line_ids.append((0,0,values))
                delivery.update({'split_delivery_list_line_ids': split_delivery_list_line_ids})
                deliveries += delivery
            self.update({'split_delivery_list_ids': deliveries})
        else:
            self.split_delivery_list_ids = False


# keep the list and line wizard classes as they are
class XfSplitDeliveryListWizard(models.TransientModel):
    _name = "xf.split.delivery.list.wizard"
    _description = 'Xingfloor Split Delivery List Wizard'

    picking_name = fields.Char('Picking')
    delivery_date = fields.Datetime('Delivery Date')
    split_delivery_list_line_ids = fields.One2many('xf.split.delivery.list.line.wizard','split_delivery_list_id')
    split_delivery_id = fields.Many2one('xf.split.delivery.wizard')
    split_delivery_transfer_id = fields.Many2one('xf.split.delivery.wizard.transfer', ondelete='set null')


class XfSplitDeliveryListLineWizard(models.TransientModel):
    _name = "xf.split.delivery.list.line.wizard"
    _description = 'Xingfloor Split Delivery List Line Wizard'

    split_delivery_list_id = fields.Many2one('xf.split.delivery.list.wizard')
    product_id = fields.Many2one('product.product', 'Product')
    quantity = fields.Float('Quantity')
    product_uom_qty = fields.Float('Demand')
