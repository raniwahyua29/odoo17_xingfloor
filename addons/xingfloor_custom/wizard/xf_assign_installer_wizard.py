from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import json
from datetime import datetime, timedelta, date, time
from pytz import timezone, UTC

class XfAssignInstallerWizard(models.TransientModel):
    _name = "xf.assign.installer.wizard"
    _description = "Xingfloor - Assign Installer Wizard into Driver in Calendar Kanban"

    picking_id = fields.Many2one("stock.picking")
    xf_assign_installer_ids = fields.One2many('xf.assign.installer.line.wizard',
                                              'xf_assign_installer_id')
    wo_details = fields.Html(compute="_compute_wo_details", store=True)
    date_domain = fields.Datetime('Date Domain')
    search_jobsite_address = fields.Char(string="Search Jobsite Address", help="Filter tasks by jobsite address")

    @api.model
    def default_get(self, fields):
        res = super(XfAssignInstallerWizard, self).default_get(fields)
        picking_id = self.env.context.get('default_picking_id')
        if picking_id:
            picking = self.env['stock.picking'].browse(picking_id)
            res['date_domain'] = picking.scheduled_date
            res['picking_id'] = picking_id
            installer_data = json.loads(picking.installer_data) if picking.installer_data else {"lines": []}
            lines = []
            for line_data in installer_data.get("lines", []):
                lines.append((0, 0, {
                    'task_id': line_data.get('task_id'),
                    'installer_ids': [(6, 0, line_data.get('installers', []))],
                    'sqft': line_data.get('sqft', 0.0),
                    'area': line_data.get('area', 'No Areas'),
                    'installation_type_id': line_data.get('installation_type_id'),
                    'is_touchup_topup_order': line_data.get('is_touchup_topup_order'),
                    'last_comment': line_data.get('last_comment')
                }))
            res['xf_assign_installer_ids'] = lines
        return res

    def _compute_wo_details(self, installer_data):
        user_tz = self.env.user.tz
        tz = timezone(user_tz) 
        for wizard in self:
            details = '<strong>==== Work Order Info ====</strong><br>'
            if installer_data.get("lines"):
                sorted_lines = sorted(installer_data["lines"], key=lambda line: self.env['project.task'].browse(line["task_id"]).installation_date or datetime.max)

                for idx, line in enumerate(sorted_lines, start=1):
                    task = self.env['project.task'].browse(line["task_id"]) if line.get("task_id") else None
                    task_name = task.name if task else "No Task"
                    salesperson = task.salesperson_id.name if task else "No Salesperson"
                    if task and task.installation_date:
                        local_time = task.installation_date.astimezone(tz)  # Convert directly to user timezone
                        installation_date = local_time.strftime('%Y-%m-%d %H:%M:%S')  # Format as string
                    else:
                        installation_date = "No Date"
                    jobsite_address = task.jobsite_address if task else "No Address"
                    task_url = "/web/#id=%s&view_type=form&model=project.task" % task.id if task else ""
                    installers = ", ".join(installer.name for installer in self.env['res.users'].browse(line["installers"])) if line.get("installers") else "No Installers"
                    sqft = line.get("sqft", 0.0)
                    area = line.get("area", "No Areas")
                    padlock_no = line.get("padlock_no", "No Lock")
                    categ_display = line.get("categ_display", "No Product Category")
                    addition_items = "\n".join(f"- {item.strip()}" for item in line.get("addition_items", "").strip('[]').split(',')) if line.get("addition_items") else "No Additional Items"
                    installation_type_display = line.get("installation_type_display", "No Installation Type")
                    is_touchup_topup_order = line.get("is_touchup_topup_order", False)
                    task_name_html = f'<span style="color: red;">{task_name}</span>' if is_touchup_topup_order else task_name
                    last_comment = line.get("last_comment", "No Comment")

                    details += f"""
                        <strong>Task {idx}</strong><br>
                        <strong>Task Name:</strong> {task_name_html}<br>
                        <strong>Salesperson:</strong> {salesperson}<br>
                        <span class="jobsite-address"><strong>Installation Date:</strong> {installation_date}<br>
                        <strong>Jobsite Address:</strong> {jobsite_address}<br>
                        <strong>Installers:</strong> {installers}<br>
                        <strong>Installation Type:</strong> {installation_type_display}<br>
                        <strong>Sqft:</strong> {sqft}<br>
                        <strong>Area:</strong> {area}<br>
                        <strong>Lock No:</strong> {padlock_no}<br>
                        <strong>Product Category:</strong> {categ_display}<br>
                        <strong>Addition Item:</strong><br>{addition_items}<br>
                        <strong>Comment :</strong><br>{last_comment}<br>
                    """

                    if task_url:
                        details += f'<a href="{task_url}" target="_blank">View Task Form</a></span><hr>'

                wizard.wo_details = details
            else:
                wizard.wo_details = "No Work Orders assigned"

    def action_confirm_assign_installer(self):
        self.picking_id.write({'installer_data': json.dumps({"lines": []})})

        installer_data = {"lines": []}

        for line in self.xf_assign_installer_ids:
            if line.task_id and line.installer_ids:
                existing_line_index = next(
                    (index for index, l in enumerate(installer_data["lines"]) if l["task_id"] == line.task_id.id), 
                    None
                )

                if existing_line_index is not None:
                    del installer_data["lines"][existing_line_index]

                installer_data["lines"].append({
                    "task_id": line.task_id.id,
                    "installers": line.installer_ids.ids,
                    "installation_type_id": line.installation_type_id.id if line.installation_type_id else None,
                    "sqft": line.sqft,
                    "area": line.area,
                    "padlock_no": line.padlock_no,  
                    "categ_display": line.categ_display,  
                    "addition_items": line.addition_items,  
                    "installation_type_display": line.installation_type_display,
                    "is_touchup_topup_order": line.is_touchup_topup_order,
                    "last_comment": line.last_comment
                })

        self.picking_id.write({
            'installer_data': json.dumps(installer_data),
        })
        self._compute_wo_details(installer_data)
        self.picking_id.write({
            'wo_details': self.wo_details
        })

        return True



class XfAssignInstallerLineWizard(models.TransientModel):
    _name="xf.assign.installer.line.wizard"
    _description="Xingfloor - Assign Installer Line Wizard"

    xf_assign_installer_id = fields.Many2one('xf.assign.installer.wizard', 'xf_assign_installer_id', ondelete="cascade")
    installer_ids = fields.Many2many('res.users',
		'installer_task_user_rel',
		'task_id',
		'user_id', related='task_id.installer_ids')
    sqft = fields.Float(string="Sqft", compute="_compute_sqft")
    area = fields.Char('Area', compute="_compute_area")
    task_id = fields.Many2one('project.task', string="Task")
    padlock_no = fields.Char('Lock', compute="_compute_padlock_no")
    categ_display = fields.Char('Product Category', compute="_compute_categ_display")
    categ_id = fields.Many2one('product.category', compute="_compute_categ_id")
    installation_type_display = fields.Char('Installation Types', compute="_compute_installation_type_display")
    installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type', compute="_compute_installation_type_id")
    addition_items = fields.Char(string="Addition items", compute="_compute_addition_items")
    task_ids = fields.Many2many('project.task', 'task_assigninstallerline_rel', 'task_id', 'xf_assign_installer_id', compute="_compute_task_ids", string="Tasks")
    jobsite_address = fields.Text('Jobsite Address', compute="_compute_jobsite_address")
    is_touchup_topup_order = fields.Boolean(help="Identify if the WO is from touchup or topup", compute="_compute_is_touchup_topup_order")
    last_comment = fields.Text('Last Comment', compute="_compute_last_comment")
    installation_date = fields.Datetime('Installation Date', compute="_compute_installation_date")
    salesperson_id = fields.Many2one('res.users', string="Salesperson", compute="_compute_salesperson_id" )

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

    @api.depends('xf_assign_installer_id.date_domain', 'xf_assign_installer_id.search_jobsite_address')
    def _compute_task_ids(self):
        for line in self:
            if line.xf_assign_installer_id.date_domain:
                start_date = datetime.combine(line.xf_assign_installer_id.date_domain, time.min)
                end_date = datetime.combine(line.xf_assign_installer_id.date_domain, time.max)
                
                user_timezone = timezone(self.env.user.tz)  
                start_date_user_timezone = user_timezone.localize(start_date) 
                end_date_user_timezone = user_timezone.localize(end_date) 

                start_date_utc = start_date_user_timezone.astimezone(UTC)
                end_date_utc = end_date_user_timezone.astimezone(UTC)


                domain = [
                    ('installation_date', '>=', start_date_utc),
                    ('installation_date', '<=', end_date_utc)
                ]

                search_jobsite_address = line.xf_assign_installer_id.search_jobsite_address
                if search_jobsite_address:
                    domain.append(('jobsite_address', 'ilike', search_jobsite_address))

                task_ids = self.env['project.task'].search(domain)
                pickings = self.env['stock.picking'].search([('state','!=','cancel')])
                pick_task_ids = pickings.mapped('task_ids')
                remaining_task_ids = task_ids.filtered(lambda t: t.id not in pick_task_ids.ids)
                line.task_ids = remaining_task_ids
            else:
                line.task_ids = []
    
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