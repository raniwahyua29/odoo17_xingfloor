from odoo import api, fields, models
from datetime import timedelta, datetime
from odoo.exceptions import ValidationError

class XfAddSurveyWizard(models.TransientModel):
    _name = "xf.add.survey.wizard"
    _description = "Xingfloor Add Survey Wizard"

    customer_id = fields.Many2one("res.partner", string="Customer")
    address = fields.Char(string="Address")
    contact = fields.Char(string="Phone Number")
    
    def _get_default_company(self):
        company = self.env['res.company'].sudo().search([('is_contractor','=',True)], limit=1)
        return company

    def _get_default_contractor(self):
        contractor_id = self.env['xf.contractor'].sudo().search([('is_default','=', True)], limit=1)
        return contractor_id
    
    xf_contractor_id = fields.Many2one('xf.contractor', string="Contractor", default=_get_default_contractor)
    contractor_id = fields.Many2one('res.company', string="Contractor (Company)", default=_get_default_company)
    salesperson_id = fields.Many2one("res.users", string="Salesperson", default=lambda self: self.env.user.id)
    sale_id = fields.Many2one("sale.order", string="SO Reference", domain="[('partner_id', '=', customer_id), ('user_id', '=', salesperson_id)]")
    survey_date = fields.Datetime(string="Survey Start Date")
    survey_date_to = fields.Datetime(string="Survey End Date")
    surveyor_id = fields.Many2one("res.users", string="Surveyor")
    installation_date = fields.Datetime(string="Installation Date")
    installation_date_to = fields.Datetime(string="Installation Date To")
    surveyor_id = fields.Many2one('res.users', 'Surveyor')
    padlock_no = fields.Char(string="Lock No.")
    remark = fields.Char(string="Remark")
    state = fields.Selection(
        [
            ("posted", "Posted"),
            ("ongoing", "On Going"),
            ("completed", "Completed"),
            ("cancelled", "Cancel"),
        ],
        default="posted",
    )
    jobsite_address = fields.Text('Jobsite Address')
    jobsite_address_id = fields.Many2one('res.partner', 'List Jobsite Address')
    area_ids = fields.One2many('xf.add.survey.area.wizard', 'survey_id', string='Area')
    attention = fields.Char('Attention')
    is_floor_uneven = fields.Boolean()

    house_type = fields.Selection([
        ('condo', 'Condo'),
        ('hdb', 'HDB'),
        ('commercial', 'Commercial')], 
        string='House Type')
    
    dismantle_vinyl = fields.Boolean(string='Dismantle Vinyl')
    dismantle_skirting = fields.Boolean(string='Dismantle Skirting')
    protection_sheet = fields.Boolean(string='Protection Sheet')
    shifting_furniture = fields.Boolean(string='Shifting Furniture')
    clear_rubbish = fields.Boolean(string='Clear Rubbish')
    floor_uneven = fields.Boolean(string='Floor Uneven')
    leveling = fields.Boolean(string='Leveling')
    bring_patty = fields.Boolean(string='Bring Patty')
    bring_hand_cutter = fields.Boolean(string='Bring Hand Cutter')
    code_pvc_l = fields.Char(string='Code + PVC (L)')
    code_pvc_t = fields.Char(string='Code + PVC (T)')
    code_pvc_d = fields.Char(string='Code + PVC (D)')
    alum_1 = fields.Char(string='Code + Alum 1')
    alum_2 = fields.Char(string='Code + Alum 2')
    edging = fields.Char(string='Edging')
    trim_door = fields.Char(string='Trim Door')
    floor_plan_image_ids = fields.One2many('xf.add.survey.floor.plan.wizard', 'wizard_id', string='Floor Plan Image')
    metal_door = fields.Selection([
		("yes", "Yes"),
		("no", "No"),
	], string="Metal Door")
    platform_ids = fields.One2many('xf.add.survey.platform.wizard', 'wizard_id', string='Platform')
    led_concept = fields.Selection([
        ("yes", "Yes"),
        ("no", "No"),
    ], string="LED Concept")
    estimate_total_plywood_needed = fields.Char(string="Estimate Total Plywood Needed (mm²)")

    @api.onchange('is_floor_uneven')
    def onchange_is_floor_uneven(self):
        if self.area_ids:
            self.area_ids.write({ 'is_floor_uneven':  self.is_floor_uneven })

    @api.constrains("survey_date")
    def _check_survey_date(self):
        for record in self:
            if record.survey_date and record.survey_date.date() < fields.Date.today():
                raise ValidationError("Survey date cannot be in the past.")


    @api.model
    def default_get(self, fields):
        res = super(XfAddSurveyWizard, self).default_get(fields)
        
        context = dict(self._context or {})
        active_id = context.get('active_id')

        if not active_id:
            return res

        sale_order = self.env['sale.order'].browse(active_id)
        
        res.update({
            'customer_id': sale_order.partner_id.id,
            'salesperson_id': sale_order.user_id.id,
            'installation_date': sale_order.installation_date,
            'installation_date_to': sale_order.installation_date_to,
            'contact': sale_order.partner_id.phone,
            'jobsite_address': sale_order.jobsite_address,
            'address': sale_order.partner_id.street,
            'survey_date': sale_order.survey_date,
            'surveyor_id': sale_order.surveyor_id.id,
            'sale_id': sale_order.id,
            'padlock_no': sale_order.padlock_no,
            'attention': sale_order.attention,
            'xf_contractor_id': sale_order.xf_contractor_id.id,
        })

        return res

    @api.onchange('installation_date')
    def onchange_installation_date(self):
        if self.installation_date and self.installation_date_to and self.installation_date_to < self.installation_date:
            self.installation_date_to = self.installation_date
    
    def _validate_floor_plan(self):
        is_mandatory_floor_plan = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_is_mandatory_floor_plan')
        sale_order_supply_install_type = self.sale_id.mapped('order_line.supply_type_id').filtered(lambda x: x.is_install)

        if is_mandatory_floor_plan and not self.floor_plan_image_ids and sale_order_supply_install_type:
            raise ValidationError("Floor Plan is mandatory.")
    
    def action_add_survey(self):
        is_red = self._check_red_installation_date(self.installation_date)
        if is_red:
            raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")

        is_survey_red = self._check_red_survey_date(self.survey_date)
        if is_survey_red:
             raise ValidationError("The Survey date exceeds the maximum daily limit. Please select another date or ask administrator to overwrite maximum daily surveys.")

        for survey in self:

            if not len(survey.area_ids):
                survey.is_floor_uneven = False

            survey._validate_floor_plan()

            result = self.env['xf.site.survey'].create({
                'customer_id': survey.customer_id.id,
                'xf_contractor_id': survey.xf_contractor_id.id,
                'salesperson_id': survey.salesperson_id.id,
                'survey_date': survey.survey_date,
                'surveyor_id': survey.surveyor_id.id,
                'padlock_no': survey.padlock_no,
                'is_floor_uneven': survey.is_floor_uneven,
                'installation_date': survey.installation_date,
                'installation_date_to': survey.installation_date_to,
                'contact': survey.contact,
                'address': survey.address,
                'jobsite_address': survey.jobsite_address,
                'attention': survey.attention,
                'house_type': survey.house_type,
                'dismantle_vinyl': survey.dismantle_vinyl,
                'dismantle_skirting': survey.dismantle_skirting,
                'shifting_furniture': survey.shifting_furniture,
                'floor_uneven': survey.floor_uneven,
                'leveling': survey.leveling,
                "bring_hand_cutter": survey.bring_hand_cutter,
				"bring_patty": survey.bring_patty,
                'code_pvc_l': survey.code_pvc_l,
                'code_pvc_d': survey.code_pvc_d,
                'code_pvc_t': survey.code_pvc_t,
                'alum_1': survey.alum_1,
                'alum_2': survey.alum_2,
                'trim_door': survey.trim_door,
                'edging': survey.edging,
                'sale_id': survey.sale_id.id,
                'metal_door': survey.metal_door,
                'led_concept': survey.led_concept,
                'estimate_total_plywood_needed': survey.estimate_total_plywood_needed,
                'floor_plan_image_ids': [(0, 0, {
                    'image': floor_plan.image,
                    'sale_order_id': survey.sale_id.id,
                }) for floor_plan in survey.floor_plan_image_ids],
                'area_ids': [(0, 0, {
                    'area_id': area.area_id.id,
                    'area_name': area.area_name,
                    'product_category_id': area.product_category_id.id,
                    'floor_type_id': area.floor_type_id.id,
                    'floor_condition_id': area.floor_condition_id.id,
                    'color_code_id': area.color_code_id.id,
                    'skirting_id': area.skirting_id.id,
                    'floor_length': area.floor_length,
                    'floor_width': area.floor_width,
                    'dismantle_vinyl': area.dismantle_vinyl,
                    'dismantle_skirting': area.dismantle_skirting,
                    'leveling': area.leveling,
                    'is_floor_uneven': area.is_floor_uneven,
                }) for area in survey.area_ids],
                'platform_ids': [(0, 0, {
                    'thickness_of_plywood': platform.thickness_of_plywood,
                    'area': platform.area,
                    'height': platform.height,
                    'full_pcs': platform.full_pcs,
                    'half_pcs': platform.half_pcs,
                    'cut_pcs': platform.cut_pcs,
                }) for platform in survey.platform_ids],
            })
            if survey.padlock_no:
                message = f"Padlock No added: {survey.padlock_no}"
                result.message_post(body=message)
            self.env.cr.execute(f"UPDATE xf_image_gallery SET site_survey_id = {result.id} WHERE sale_order_id = {survey.sale_id.id}")

        active_id = self._context.get('active_id')
        if active_id:
            sale_order = self.env['sale.order'].browse(active_id)
            sale_order.sudo().with_context(skip_tax_validation=True).write({
                'survey_id' : result.id,
                'survey_date' : result.survey_date,
                'installation_date' : result.installation_date,
                'installation_date_to' : result.installation_date_to,
                'surveyor_id' : result.surveyor_id,
                'padlock_no': result.padlock_no
            })
            if result.padlock_no:
                if not sale_order.padlock_no:
                    message = f"Padlock No: {result.padlock_no} added from site survey {result.name}"
                    sale_order.message_post(body=message)
                    if sale_order.tasks_ids:
                        for task in sale_order.tasks_ids:
                            task.message_post(body=message)
                    if sale_order.picking_ids:
                        for pick in sale_order.picking_ids:
                            pick.message_post(body=message)
            if sale_order.xf_instruction_ids:
                surveyor_instruction = self.env['xf.instruction'].sudo().search([('sale_id', '=', sale_order.id)], limit=1, order="create_date desc")
                if surveyor_instruction:
                    result.action_send_instruction(surveyor_instruction.instruction_text)
            
            if result.is_floor_uneven and sale_order.tasks_ids:
                for task in sale_order.tasks_ids:
                    if task.project_task_type == 'installation':
                        note = f"The floor is uneven. Need approval from Salesperson - {sale_order.user_id.name}"
                        task.activity_schedule(
                            'xingfloor_custom.xf_mail_activity_installation_approve',
                            note=note,
                            user_id=sale_order.user_id.id,
                        )
                        sale_order.user_id.firebase_fcm_send(body=note)
            
                        task.is_approved = 'to_approve'

        return result
    
    def _check_red_installation_date(self, installation_date):
        if not installation_date:
            return False 
        default_max_installation = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_installations'))
        schedule_config = self.env['xf.schedule.configuration'].sudo().search([('date', '=', installation_date)], limit=1)
        max_installation_limit = schedule_config.do_number_of_task if schedule_config else default_max_installation
        start_of_day = datetime.combine(installation_date, datetime.min.time())
        end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
        sale_orders = self.env['sale.order'].sudo().search_count([
            ('installation_date', '>=', start_of_day),
            ('installation_date', '<=', end_of_day),
            ('state', '!=', 'cancel'),
        ])
        if sale_orders >= max_installation_limit:
            return True
        return False

    def _check_red_survey_date(self, survey_date):
        if not survey_date:
            return False
        default_max_survey = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_site_survey', default=0))
        schedule_config = self.env['xf.schedule.configuration'].sudo().search([('date', '=', survey_date)], limit=1)
        max_survey_limit = default_max_survey 
        start_of_day = datetime.combine(survey_date, datetime.min.time())
        end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
        existing_surveys_count = self.env['xf.site.survey'].sudo().search_count([
            ('survey_date', '>=', start_of_day),
            ('survey_date', '<=', end_of_day),
            ('state', '!=', 'cancel'),
        ])
        if existing_surveys_count >= max_survey_limit:
            return True
        return False
    
class XfAddSurveyAreaWizard(models.TransientModel):
    _name = 'xf.add.survey.area.wizard'
    _description = "Xingfloor Add Survey Area"

    floor_type_id = fields.Many2one('xf.floor.type',string="Floor Type")
    floor_condition_id = fields.Many2one('xf.floor.condition', "Floor/Wall's Condition")
    color_code_id = fields.Many2one('xf.color.code', string='Color Code')
    area_id = fields.Many2one('xf.area.master', string="Area")
    area_name = fields.Char(string="Area Name")
    skirting_id = fields.Many2one('xf.skirting.type', string="Skirting Type")
    survey_id = fields.Many2one('xf.add.survey.wizard', 'Site Survey')
    floor_length = fields.Char(string="Length (ft)")
    floor_width = fields.Char(string="Width (ft)")
    floor_height = fields.Char(string="Height (ft)")
    floor_total = fields.Char(string="Total (ft)")
    dismantle_vinyl = fields.Char(string="Dismantle Vinyl")
    dismantle_skirting = fields.Char(string="Dismantle Skirting")
    protection_sheet = fields.Char(string="Protection Sheet")
    shifting_furniture = fields.Char(string="Shifting Furniture")
    clear_rubbish = fields.Char(string="Clear Rubbish")
    leveling = fields.Char(string="Leveling")
    is_floor_uneven = fields.Boolean()
    product_category_id = fields.Many2one('product.category', "Product Category")
    summary = fields.Text(string="Summary")

    @api.model
    def create(self, vals):
        res = super(XfAddSurveyAreaWizard, self).create(vals)
        for record in res:
            if record.survey_id:
                record.survey_id.is_floor_uneven = any(area.is_floor_uneven == True for area in record.survey_id.area_ids)
        return res
    
    @api.model
    def write(self, vals):
        res = super(XfAddSurveyAreaWizard, self).write(vals)
        for record in self:
            if record.survey_id:
                record.survey_id.is_floor_uneven = any(area.is_floor_uneven == True for area in record.survey_id.area_ids)

        return res
    
class XfAddSurveyFloorPlanWizard(models.TransientModel):
    _name = 'xf.add.survey.floor.plan.wizard'
    _description = "Xingfloor Add Survey Floor Plan Image"

    image = fields.Binary('Image')
    wizard_id = fields.Many2one('xf.add.survey.wizard', 'Wizard')

class XfAddSurveyPlatformWizard(models.TransientModel):
    _name = 'xf.add.survey.platform.wizard'
    _description = "Xingfloor Add Survey Platform"

    wizard_id = fields.Many2one('xf.add.survey.wizard', 'Wizard')
    sale_id = fields.Many2one("sale.order", "Sale Order")
    thickness_of_plywood = fields.Char(string="Thickness of Plywood (mm)")
    area = fields.Char(string="Area (mm²)")
    height = fields.Char(string="Height (mm)")
    full_pcs = fields.Char(string='Full Pcs 8" x 2"')
    half_pcs = fields.Char(string='Half Pcs 8" x 2"')
    cut_pcs = fields.Char(string="Cut Pcs (mm / pcs)")