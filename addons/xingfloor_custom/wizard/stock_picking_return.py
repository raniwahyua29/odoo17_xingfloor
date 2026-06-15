from odoo import _, api, fields, models
from odoo.exceptions import UserError

class ReturnPicking(models.TransientModel):
	_inherit = 'stock.return.picking'

	def _create_returns(self):
		for record in self:
			new_picking_id, pick_type_id = super(ReturnPicking, self)._create_returns()
			group = self.env.ref('account.group_account_manager')
			return_picking = self.env['stock.picking'].browse(new_picking_id)

			return_picking.write({'preparation_state': 'unprepared', 'is_prepared': False})

			if group and group.users and return_picking.picking_type_code:
				summary = "Return Stock"
				note = "A stock return has been created. Please check the details."

				for user in group.users:
					return_picking.activity_schedule(
						summary=summary,
						note=note,
						user_id=user.id,
					)
			else:
				pass

			return new_picking_id, pick_type_id

	def _prepare_move_default_values(self, return_line, new_picking):
		vals = {
			'product_id': return_line.product_id.id,
			'product_uom_qty': return_line.quantity,
			'product_uom': return_line.product_id.uom_id.id,
			'picking_id': new_picking.id,
			'state': 'draft',
			'date': fields.Datetime.now(),
			'location_id': return_line.move_id.location_dest_id.id,
			'location_dest_id': return_line.location_id.id,
			'picking_type_id': new_picking.picking_type_id.id,
			'warehouse_id': self.picking_id.picking_type_id.warehouse_id.id,
			'origin_returned_move_id': return_line.move_id.id,
			'procure_method': 'make_to_stock',
		}
		if new_picking.picking_type_id.code == 'outgoing':
			vals['partner_id'] = new_picking.partner_id.id
		return vals


class ReturnPickingLine(models.TransientModel):
	_inherit = 'stock.return.picking.line'

	location_id = fields.Many2one('stock.location', 'Destination Location', compute="_compute_location", store=True)

	@api.depends('move_id','move_id.sale_line_id')
	def _compute_location(self):
		for line in self:
			if line.move_id and not line.move_id.sale_line_id:
				line.location_id = line.move_id.location_id
			else:
				location = line.move_id.move_orig_ids.filtered(lambda x: x.picking_id.state == 'done')[:1]
				if location:
					line.location_id = location.location_id
				else:
					line.location_id = False