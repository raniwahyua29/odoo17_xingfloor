from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import json
from datetime import datetime, timedelta, date

class XfReassignInstallerWizard(models.TransientModel):
    _name = "xf.reassign.installer.wizard"
    _description = "Xingfloor - Reassign Installer Wizard into Driver in Calendar Kanban"

    picking_id = fields.Many2one("stock.picking")
    xf_reassign_installer_ids = fields.One2many('xf.reassign.installer.line.wizard',
                                              'xf_reassign_installer_id')
    wo_details = fields.Html(compute="_compute_wo_details", store=True)
    date_domain = fields.Datetime('Date Domain')
    search_jobsite_address = fields.Char(string="Search Jobsite Address", help="Filter tasks by jobsite address")


    def action_confirm_reassign_installer(self):
        picking = self.env['stock.picking'].browse(self._context.get('active_id'))
        for line in self.xf_reassign_installer_ids:
            if set(line.task_id.installer_ids.ids) != set(line.installer_ids.ids):
                line.task_id.write({'installer_ids': [(6, 0, line.installer_ids.ids)]})

        wizard_action = picking.action_assign_installer()
        wizard = self.env[wizard_action['res_model']].with_context(
            wizard_action['context']
        ).create({})
        wizard.action_confirm_assign_installer()

        return True



class XfReassignInstallerLineWizard(models.TransientModel):
    _name="xf.reassign.installer.line.wizard"
    _description="Xingfloor - Reassign Installer Line Wizard"

    xf_reassign_installer_id = fields.Many2one('xf.reassign.installer.wizard', 'xf_reassign_installer_id', ondelete="cascade")
    installer_ids = fields.Many2many('res.users',
		'reassign_installer_user_rel',
		'xf_reassign_installer_id',
		'user_id', string='Installer')
    installer_domain = fields.Many2many('res.users', compute="_compute_installer_domain", string="Available Installer")
    sqft = fields.Float(string="Sqft", compute="_compute_sqft")
    area = fields.Char('Area', compute="_compute_area")
    task_id = fields.Many2one('project.task', string="Task")
    padlock_no = fields.Char('Lock', compute="_compute_padlock_no")
    categ_display = fields.Char('Product Category', compute="_compute_categ_display")
    categ_id = fields.Many2one('product.category', compute="_compute_categ_id")
    installation_type_display = fields.Char('Installation Types', compute="_compute_installation_type_display")
    installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type', compute="_compute_installation_type_id")
    addition_items = fields.Char(string="Addition items", compute="_compute_addition_items")
    task_ids = fields.Many2many('project.task', 'task_reassigninstallerline_rel', 'task_id', 'xf_reassign_installer_id', compute="_compute_task_ids", string="Tasks")
    jobsite_address = fields.Text('Jobsite Address', compute="_compute_jobsite_address")
    is_touchup_topup_order = fields.Boolean(help="Identify if the WO is from touchup or topup", compute="_compute_is_touchup_topup_order")
    last_comment = fields.Text('Last Comment', compute="_compute_last_comment")
    installation_date = fields.Datetime('Installation Date', compute="_compute_installation_date")
    salesperson_id = fields.Many2one('res.users', string="Salesperson", compute="_compute_salesperson_id" )

    @api.depends('installer_domain')
    def _compute_installer_domain(self):
        for rec in self:
            rec.installer_domain = rec.env['res.users'].search([('xf_user_type_ids.type', '=', 'installer')])

    def _compute_task_ids(self):
        for line in self:
            if line.xf_reassign_installer_id.date_domain:
                start_date = datetime(
                    year=line.xf_reassign_installer_id.date_domain.year,
                    month=line.xf_reassign_installer_id.date_domain.month,
                    day=line.xf_reassign_installer_id.date_domain.day,
                    hour=0, minute=0, second=1
                )
                end_date = datetime(
                    year=line.xf_reassign_installer_id.date_domain.year,
                    month=line.xf_reassign_installer_id.date_domain.month,
                    day=line.xf_reassign_installer_id.date_domain.day,
                    hour=23, minute=59, second=59
                )

                domain = [
                    ('installation_date', '>=', start_date),
                    ('installation_date', '<=', end_date)
                ]

                search_jobsite_address = line.xf_reassign_installer_id.search_jobsite_address
                if search_jobsite_address:
                    domain.append(('jobsite_address', 'ilike', search_jobsite_address))

                task_ids = self.env['project.task'].search(domain)
                pickings = self.env['stock.picking'].search([('state','!=','cancel')])
                pick_task_ids = pickings.mapped('task_ids')
                remaining_task_ids = task_ids.filtered(lambda t: t.id not in pick_task_ids.ids)
                line.task_ids = remaining_task_ids
            else:
                line.task_ids = []

    @api.depends('task_id.salesperson_id')
    def _compute_salesperson_id(self):
        for line in self:
            line.salesperson_id = line.task_id.salesperson_id if line.task_id.salesperson_id else "No Salesperson"

    @api.depends('task_id.installation_date')
    def _compute_installation_date(self):
        for line in self:
            line.installation_date = line.task_id.installation_date if line.task_id.installation_date else ""

    @api.depends('task_id.last_comment')
    def _compute_last_comment(self):
        for line in self:
            line.last_comment = line.task_id.last_comment if line.task_id.last_comment else "No Comment"

    @api.depends('task_id.partner_id')
    def _compute_jobsite_address(self):
        for line in self:
            line.jobsite_address = line.task_id.partner_id.contact_address if line.task_id.partner_id else "No Address"

    @api.depends('task_id.is_topup_order', 'task_id.is_touchup_order')
    def _compute_is_touchup_topup_order(self):
        for line in self:
            line.is_touchup_topup_order = line.task_id.is_touchup_order or line.task_id.is_topup_order or line.task_id.stage_id.name == 'Postpone'
            
    @api.depends('task_id.xingfloor_project_task_materials_ids.product_id.name')
    def _compute_addition_items(self):
        for line in self:
            if line.task_id.xingfloor_project_task_materials_ids:
                product_names = list(set(material.product_id.name for material in line.task_id.xingfloor_project_task_materials_ids if material.product_id.name))
                line.addition_items = product_names
            else:
                line. addition_items = []

    @api.depends('task_id.sale_order_id.order_line.installation_type_id')
    def _compute_installation_type_id(self):
        for line in self:
            if line.task_id.sale_order_id.order_line:
                first_installation_type = next((
                    sale_line.installation_type_id for sale_line in line.task_id.sale_order_id.order_line if sale_line.installation_type_id
                ), None)
                line.installation_type_id = first_installation_type
            else:
                line.installation_type_id = False

    @api.depends('task_id.sale_order_id.order_line.installation_type_id')
    def _compute_installation_type_display(self):
        for line in self:
            if line.task_id.sale_order_id.order_line:
                installation_type_names = list(set(
                    sale_line.installation_type_id.name for sale_line in line.task_id.sale_order_id.order_line if sale_line.installation_type_id
                ))
                line.installation_type_display = ", ".join(installation_type_names) if installation_type_names else "No Installation Types"
            else:
                line.installation_type_display = "No Installation Types"

    @api.depends('task_id.xingfloor_project_task_materials_ids.sqft')
    def _compute_sqft(self):
        for line in self:
            if line.task_id.xingfloor_project_task_materials_ids:
                total_sqft = sum(material.sqft for material in line.task_id.xingfloor_project_task_materials_ids)
                line.sqft = total_sqft
            else:
                line.sqft = 0.0

    @api.depends('task_id.xingfloor_project_task_materials_ids.area')
    def _compute_area(self):
        for line in self:
            if line.task_id.xingfloor_project_task_materials_ids:
                areas = list(set(material.area for material in line.task_id.xingfloor_project_task_materials_ids if material.area))
                line.area = ", ".join(areas)
            else:
                line.area = "No Areas"

    @api.depends('task_id.padlock_no')
    def _compute_padlock_no(self):
        for line in self:
            if line.task_id.padlock_no:
                line.padlock_no = line.task_id.padlock_no
            else:
                line.padlock_no = "No Lock"

    @api.depends('task_id.xingfloor_project_task_materials_ids.categ_id')
    def _compute_categ_id(self):
        for line in self:
            if line.task_id.xingfloor_project_task_materials_ids.categ_id:
                categ_ids = next((material.categ_id for material in line.task_id.xingfloor_project_task_materials_ids if material.categ_id), None)
                line.categ_id = categ_ids
            else:
                line.categ_id = False
    
    @api.depends('task_id.xingfloor_project_task_materials_ids.categ_id')
    def _compute_categ_display(self):
        for line in self:
            if line.task_id.xingfloor_project_task_materials_ids.categ_id:
                categ_names = list(set(
                    material.categ_id.name for material in line.task_id.xingfloor_project_task_materials_ids if material.categ_id
                ))
                line.categ_display = ", ".join(categ_names) if categ_names else "No Product Category"
            else:
                line.categ_display = "No Product Category"