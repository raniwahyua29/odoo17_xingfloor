from odoo import models, fields, api, _

class XfCreateSaleWizard(models.TransientModel):
    _name= 'xf.create.sale.wizard'
    _description = 'Xingfloor Create Sale Order Wizard'

    
    reserve_id = fields.Many2one("stock.picking")
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string="Customer",
        required=True, change_default=True, index=True,)
    jobsite_address = fields.Text('Jobsite Address')
    delivery_date = fields.Datetime('Delivery Date')
    installation_date = fields.Datetime('Installation Date')
    driver_id = fields.Many2one("res.users", string="Driver")
    driver_ids = fields.Many2many('res.users', string="Drivers")
    installer_ids = fields.Many2many(
        "res.users",
        "installer_res_users_wizard_rel",
        "sale_id",
        "user_id",
        string="Installer",
    )
    installer_domain = fields.Many2many('res.users', compute="_compute_installer_domain", string="Available Installer")

    def _compute_installer_domain(self):
        for rec in self:
            rec.installer_domain = self.env['res.users'].sudo().get_available_users('installer', rec.installation_date)

    def action_create_so(self):
        for wizard in self:
            reserve = wizard.reserve_id

            sale_order = self.env['sale.order'].sudo().create({
                'partner_id': wizard.partner_id.id,
                'jobsite_address': wizard.jobsite_address,
                'delivery_date': wizard.delivery_date,
                # 'est_delivery_date': wizard.delivery_date,
                'installation_date': wizard.installation_date,
                'driver_id': wizard.driver_id.id,
                'installer_ids': wizard.installer_ids.ids,
            })

            for move in reserve.move_ids_without_package:
                self.env['sale.order.line'].sudo().create({
                    'order_id': sale_order.id,
                    'supply_type_id': move.supply_type_id.id,
                    'installation_type_id': move.installation_type_id.id,
                    'product_template_id': move.product_tmpl_id.id,
                    'product_id': move.product_id.id,
                    'product_uom_qty': move.product_uom_qty,
                    'self_collect_qty': move.self_collect_qty,
                    'is_self_collect': move.is_self_collect,
                    'sqft': move.sqft,
                    'product_uom': move.product_uom.id,
                })

            sale_order.action_confirm()
            reserve.action_cancel()
            reserve.unlink()

            return {
                'type': 'ir.actions.act_window',
                'name': 'Confirmed Sale Order',
                'res_model': 'sale.order',
                'view_mode': 'form',
                'res_id': sale_order.id,
                'target': 'current',
            }
  