from odoo import api, fields, models, tools, _

class XfAddFloorPlanWizard(models.Model):
    _name = 'xf.add.floor.plan.wizard'
    _description = 'Add Floor Plan Wizard'

    name = fields.Char('Name')
    image = fields.Binary('Image')
    sale_id = fields.Many2one('sale.order', 'Sale')

    def action_add_floor_plan(self):
        image_gallery = self.env['xf.image.gallery'].sudo().create({'image': self.image, 'sale_order_id': self.sale_id.id})
        return
