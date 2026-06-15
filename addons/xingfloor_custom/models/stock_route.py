from odoo import models, fields

class StockRoute(models.Model):
    _inherit = 'stock.route'

    is_for_other_order = fields.Boolean(string="Is For Other Order", help="Indicates if this route for Other Order.")
    touch_up_route = fields.Boolean('Touch Up')
    is_self_collect = fields.Boolean('Self Collect')