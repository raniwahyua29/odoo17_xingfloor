from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class XfSaleOrderBringTogetherWizard(models.TransientModel):
    _name = 'xf.sale.order.bring.together.wizard'

    xf_sale_order_bring_together_line_wiz_ids = fields.One2many('xf.sale.order.bring.together.line', 'xf_sale_order_bring_together_wiz_id')
    sale_order_id = fields.Many2one('sale.order', string="Sale Order", readonly=True)
    task_id = fields.Many2one(
        'project.task',
        string="Project Task",
        domain="[('sale_order_id', '=', sale_order_id)]",
        readonly=True,
    )
    planning_id = fields.Many2one('planning.slot', string="Planning Slot", required=False, readonly=True)
    xf_domain_task_ids = fields.Many2many(
        'project.task',
        compute='_compute_xf_domain_task_ids',
        string='Tasks for subtask picker',
    )

    @api.depends('sale_order_id', 'sale_order_id.tasks_ids', 'task_id')
    def _compute_xf_domain_task_ids(self):
        for wiz in self:
            if wiz.task_id:
                wiz.xf_domain_task_ids = wiz.task_id
            elif wiz.sale_order_id:
                wiz.xf_domain_task_ids = wiz.sale_order_id.tasks_ids
            else:
                wiz.xf_domain_task_ids = self.env['project.task']

    def action_confirm_bring_together(self):
        for line in self.xf_sale_order_bring_together_line_wiz_ids:
            if line.is_bring_together and not line.xf_project_subtask_ids:
                raise ValidationError(
                    _(
                        'Bring Together is enabled for line "%(product)s" but no sub-task is set. '
                        'Please link at least one sub-task before confirming.',
                        product=line.product_tmpl_id.display_name or line.sale_order_line_id.display_name,
                    )
                )

        for line in self.xf_sale_order_bring_together_line_wiz_ids:
            line.sale_order_line_id.write({
                'is_bring_together': line.is_bring_together,
                'bring_together_quantity': line.bring_together_quantity,
                'xf_project_subtask_ids': [(6, 0, line.xf_project_subtask_ids.ids)],
            })

        # Subtask flag follows linked SOLs: True if any linked line is still bring-together.
        subtasks = self.xf_sale_order_bring_together_line_wiz_ids.mapped(
            'sale_order_line_id.xf_project_subtask_ids'
        )

        for sub in subtasks:
            sub.write({
                'is_bring_together': bool(
                    sub.xf_sale_order_line_ids.filtered('is_bring_together')
                ),
            })

        # Refresh the view behind the dialog (e.g. Planning Gantt) so ribbons/stored
        # related fields show without a full page restart.
        return {
            'type': 'ir.actions.client',
            'tag': 'soft_reload',
        }


class XfSaleOrderBringTogetherLine(models.TransientModel):
    _name = 'xf.sale.order.bring.together.line'
    
    xf_sale_order_bring_together_wiz_id = fields.Many2one('xf.sale.order.bring.together.wizard', string="Bring Together Wizard")
    is_bring_together = fields.Boolean(string="Bring Together")
    sale_order_line_id = fields.Many2one('sale.order.line', string="Sale Order Line")
    default_subtask_id = fields.Many2one(
        'xf.project.subtask',
        string='Default Sub-task',
        readonly=True,
    )
    xf_wizard_domain_task_ids = fields.Many2many(
        'project.task',
        related='xf_sale_order_bring_together_wiz_id.xf_domain_task_ids',
        string='Tasks for subtask domain',
    )
    xf_project_subtask_ids = fields.Many2many(
        'xf.project.subtask',
        'xf_bring_together_wiz_line_subtask_rel',
        'wiz_line_id',
        'subtask_id',
        string='Sub-tasks',
    )
    product_tmpl_id = fields.Many2one('product.template', string="Product Template")
    bring_together_quantity = fields.Float(string="Bring Together Quantity")
    quantity = fields.Float(string="Quantity")
    quantity_reference = fields.Float(string="Quantity Reference")
    uom_id = fields.Many2one('uom.uom', string="Unit of Measure")
    uom_reference_id = fields.Many2one('uom.uom', string="Reference Unit of Measure")

    @api.onchange('is_bring_together')
    def _onchange_is_bring_together(self):
        for rec in self:
            if rec.is_bring_together:
                rec.bring_together_quantity = rec.uom_id._compute_quantity(rec.quantity, rec.uom_reference_id)
                if rec.default_subtask_id and rec.default_subtask_id not in rec.xf_project_subtask_ids:
                    rec.xf_project_subtask_ids = rec.xf_project_subtask_ids | rec.default_subtask_id
                elif not rec.xf_project_subtask_ids and rec.sale_order_line_id:
                    rec.xf_project_subtask_ids = rec.sale_order_line_id.xf_project_subtask_ids
            else:
                rec.bring_together_quantity = 0.0