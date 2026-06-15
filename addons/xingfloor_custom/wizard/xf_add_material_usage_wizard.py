from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError

class XfAddMaterialUsage(models.TransientModel):
    _name = "xf.add.material.usage.wizard"
    _description = "Add Material Usage Wizard"

    project_task_material_id = fields.Many2one('xingfloor.project.task.material', string='Project Task Material', required=True)
    user_id = fields.Many2one('res.users', string='User', required=True)
    material_usage_ids = fields.Many2many('xingfloor.material.usage')
    used_qty = fields.Float('Used Qty', required=True)

    def _validate_used_qty(self, material_usage_id):
        xf_material_usage_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_material_usage_validation')

        if material_usage_id.used_qty == self.used_qty:
            return

        if xf_material_usage_validation:
            if self.used_qty < 0:
                raise UserError('Used Qty must be greater than or equal to 0')
            elif self.used_qty == 0 and material_usage_id:
                material_usage_id.unlink()
    
    def action_add_material_usage(self):
        material_usage_id = self.env['xingfloor.material.usage'].search([
            ('project_task_material_id', '=', self.project_task_material_id.id),
            ('user_id', '=', self.user_id.id)
        ], limit=1)

        self._validate_used_qty(material_usage_id)

        if not material_usage_id and self.used_qty != 0:
            material_usage_id = self.env['xingfloor.material.usage'].create({
                'project_task_material_id': self.project_task_material_id.id,
                'user_id': self.user_id.id,
                'used_qty': self.used_qty
            })
            material_usage_id.project_task_material_id.action_update_return_balance()
        else:
            material_usage_id.write({
                'used_qty': self.used_qty
            })

            if self.project_task_material_id.return_ids:
                return_ids = self.project_task_material_id.return_ids[0]
                if return_ids.state != 'cancel':
                    move_exist = return_ids.move_ids_without_package.filtered(lambda x: x.product_id.id == self.project_task_material_id.product_id.id and x.material_line_id.id == self.project_task_material_id.id)[:1]
                    return_qty = self.project_task_material_id.quantity - self.used_qty
                    print(move_exist, '/////////////')
                    # a+1
                    if move_exist:
                        self.project_task_material_id.action_update_return_balance()
                    else:
                        stock_moves = []
                        self.env['stock.move'].sudo().create({
                            'name': self.project_task_material_id.product_id.name,
                            'product_id': self.project_task_material_id.product_id.id,
                            'location_id': return_ids.location_id.id,
                            'location_dest_id': return_ids.location_dest_id.id,
                            'sale_line_id': self.project_task_material_id.sale_line_id.id,
                            'material_line_id': self.project_task_material_id.id,
                            'product_uom_qty': return_qty,
                            'prepared_qty': return_qty,
                            'quantity': return_qty,
                            'picking_id': return_ids.id
                        })