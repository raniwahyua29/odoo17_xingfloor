
from odoo import _, api, fields, models
from odoo.exceptions import UserError

class XfAddCommentWizard(models.TransientModel):
	_name = 'xf.add.comment.wizard'

	sale_id = fields.Many2one('sale.order', 'Sale')
	picking_id = fields.Many2one('sale.order', 'Delivery')
	task_id = fields.Many2one('sale.order', 'Installation')
	planning_id = fields.Many2one('planning.slot', 'Planning')
	comment = fields.Text('Comment')

	def action_confirm_add_comment(self):
		if self.picking_id:
			self.picking_id.write({'comment': self.comment})

		if self.task_id:
			self.task_id.write({'comment': self.comment})

		if not self.picking_id and not self.task_id and self.sale_id:
			self.sale_id.write({'comment': self.comment})


		self.planning_id.write({'comment': self.comment})
		return {'type': 'ir.actions.client', 'tag': 'reload'}