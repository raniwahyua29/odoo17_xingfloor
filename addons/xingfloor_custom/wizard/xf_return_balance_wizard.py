from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta

class XfReturnBalanceWizard(models.TransientModel):
	_name = "xf.return.balance.wizard"
	_description = "Xingfloor Return Balance Wizard"

	project_task_id = fields.Many2one('project.task', 'Task')
	xf_return_balance_material_ids = fields.One2many('xf.return.balance.material.wizard', 'xf_return_balance_id')
	installer_id = fields.Many2one('res.users', 'Installer')
	admin_id = fields.Many2one('res.users', 'Admin')
	driver_id = fields.Many2one('res.users', 'Driver', domain="[('xf_user_type_ids.type', 'in', ['driver'])]", required=True)
	reason = fields.Text('Reason')
	jobsite_address = fields.Char(string="Jobsite Address", readonly=True)
	delivery_address = fields.Char(string="Delivery Address", readonly=True)
	
	def action_return_balance(self):
		self.project_task_id.action_create_return_balance(self.xf_return_balance_material_ids, self.driver_id, self.reason)
		
class XfReturnBalanceMaterialWizard(models.TransientModel):
	_name = "xf.return.balance.material.wizard"
	_description = "Xingfloor Return Balance Material Wizard"

	product_id = fields.Many2one('product.product', 'Product')
	product_uom_id = fields.Many2one('uom.uom', 'UoM')
	product_uom_qty = fields.Float('Demand')
	used_qty = fields.Float('Used Qty')
	xf_return_balance_id = fields.Many2one('xf.return.balance.wizard')
	material_id = fields.Many2one('xingfloor.project.task.material', 'Material ID')
	return_balance_date = fields.Datetime('Return Balance Date')
	return_ids = fields.Many2many('stock.picking', 'xf_return_balance_pick_rel','xf_return_balance_id','pick_id', string="Return Ref")
	sale_line_id = fields.Many2one('sale.order.line', 'Sale Line Ref')
	balance_qty = fields.Float('Balance Qty')