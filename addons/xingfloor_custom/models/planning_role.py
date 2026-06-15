from odoo import models, fields, api
from odoo.exceptions import ValidationError


class PlanningRole(models.Model):
    _inherit = 'planning.role'

    date_type = fields.Selection(
        selection='_selection_date_type',
        string='Type'
    )
    is_shaded = fields.Boolean(
        string='Shaded',
        help='If checked, the planning slots with this role will be displayed with a shaded/striped background in the Gantt view.'
    )

    def _selection_date_type(self):
        subtask_field = self.env['xf.project.subtask']._fields['date_type']
        selection = subtask_field.selection
        if callable(selection):
            selection = selection(self.env['xf.project.subtask'].new({}))

        selection = [item for item in selection if item[0] != 'installation']

        extra = [('touch_up', 'Touch Up'), ('repair', 'Repair')]
        existing_keys = {k for k, _ in selection}
        for item in extra:
            if item[0] not in existing_keys:
                selection = list(selection) + [item]

        return selection

    @api.constrains('date_type')
    def _check_date_type_unique(self):
        for rec in self:
            if rec.date_type:
                duplicate = self.search([
                    ('date_type', '=', rec.date_type),
                    ('id', '!=', rec.id),
                ], limit=1)
                if duplicate:
                    date_type_label = dict(
                        rec._selection_date_type()
                    ).get(rec.date_type, rec.date_type)
                    raise ValidationError(
                        f"Type '{date_type_label}' is already assigned to role '{duplicate.name}'!"
                    )