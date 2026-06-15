from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError


class XfUserType(models.Model):
    _name = 'xf.user.type'
    _description = 'Xingfloor User Type'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char('Name', tracking=True)
    type = fields.Selection([
        ('admin', 'Admin'),
        ('worker', 'Worker'),
        ('driver', 'Driver'),
        ('surveyor', 'Surveyor'),
        ('installer', 'Installer'),
        ('salesperson', 'Salesperson'),
        ('preparer', 'Preparer'),
        ('touch_up','Touch Up'),
        ('assistant','Personal Assistant'),
        ('other', 'Other'),
    ], string="Type", tracking=True)
    groups_ids = fields.Many2many('res.groups', string="Groups")
    company_pre_confirm_ids = fields.Many2many(
        'res.company', 
        'user_pre_confirm_user_rel',
        'xf_user_type_id',
        'company_id',
        string="Companies Before Confirmation"
    )
    company_post_confirm_ids = fields.Many2many(
        'res.company',
        'user_post_confirm_user_rel',
        'xf_user_type_id',
        'company_id',
        string="Companies After Confirmation"
    )
    
    _sql_constraints = [
        ('unique_name', 'unique(name)', 'The name must be unique.')
    ]
    
    def write(self, vals):
        for record in self:
            if vals.get('groups_ids'):
                command = vals.get('groups_ids')
                users = self.env['res.users'].sudo().search([('xf_user_type_ids', 'in', [record.id])])
                
                groups_to_remove = [entry[1] for entry in command if entry[0] == 3]
                if groups_to_remove:
                    for user in users:
                        remove_groups_ids = []
                        other_role = user.mapped('xf_user_type_ids') - record
                        if other_role:
                            existing_groups = other_role.mapped('groups_ids.id')
                            remove_groups_ids = list(set(groups_to_remove) - set(existing_groups))
                        else:
                            remove_groups_ids = groups_to_remove
                            
                        user.groups_id = [(3, group_id) for group_id in remove_groups_ids]
                    
                groups_to_add = [entry[1] for entry in command if entry[0] in [4, 6]]
                if groups_to_add:
                    users.groups_id = [(4, group_id) for group_id in groups_to_add]
                
        return super(XfUserType, self).write(vals)

    def unlink(self):
        for data in self:
            sale_lines = self.env['sale.order.line'].search([('installation_type_id','=',data.id),('state','!=','cancel')])
            if sale_lines:
                raise ValidationError("This type "+ data.name + " already used in sales order. Please cancel it first!")
        return super().unlink()