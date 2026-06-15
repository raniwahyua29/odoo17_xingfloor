from odoo import api, fields, Command, models, _
from bs4 import BeautifulSoup
from odoo.exceptions import UserError, ValidationError

class CrmLead(models.Model):
    _inherit = 'crm.lead'

    is_homeowner = fields.Selection([('no','No'),('yes','Yes')],string="Homeowner")
    company_name_id = fields.Many2one('res.partner', string="Your Company Name", domain=[('is_company','=',True)])
    name = fields.Char(default="New Customer")

    hide_sensitive_info = fields.Boolean(string="Hide Sensitive Info", default=False)
    last_comment = fields.Text(string="Last Comment", compute="_compute_last_comment", store=True)
    comment_is_new = fields.Boolean(string="Is New Comment", default=False, store=True)
    crm_type = fields.Selection([
        ('indoor', 'Indoor'),
        ('outdoor', 'Outdoor')
    ], string="CRM Type", tracking=True)

    date_crm = fields.Date(
        string="CRM Date", 
        default=fields.Date.context_today, tracking=True
    )

    prospect_name = fields.Char(string="Prospect Name", tracking=True)

    response_on = fields.Date(
        string="Response On", 
        default=fields.Date.context_today, tracking=True
    )

    date_of_visit = fields.Date(string="Date of Visit", tracking=True)
    purpose = fields.Char(string="Purpose", tracking=True)

    quality_selection = fields.Selection([
        ('a', 'A'),
        ('b', 'B'),
        ('c', 'C'),
        ('closed', 'Closed'),
    ], string="Quality", tracking=True)

    product_type_ids = fields.Many2many(
        'product.category',
        'crm_lead_product_category_rel',
        'lead_id',
        'category_id',
        string="Product Types", tracking=True
    )

    remark = fields.Char(string="Remark", tracking=True)

    follow_up = fields.Selection([
        ('yes', 'Yes'),
        ('no', 'No'),
    ], string="Follow Up", tracking=True)
    partners = fields.Many2many('res.partner', compute="_compute_partners", string="Partners", tracking=True)
    is_partner_have_child = fields.Boolean('Is Partner Have Child', compute="_compute_is_partner_have_child", store=True)
    attention = fields.Char('Attention', tracking=True)
    source_id = fields.Many2one('utm.source', string='Source', ondelete='set null', copy=True, tracking=True)
    date_deadline = fields.Date('Expected Closing', help="Estimate of the date on which the opportunity will be won.", tracking=True)
    tag_ids = fields.Many2many(
        'crm.tag', 'crm_tag_rel', 'lead_id', 'tag_id', string='Tags',
        help="Classify and analyze your lead/opportunity categories like: Training, Service", tracking=True)
    color = fields.Integer('Color Index', default=0)
    filtered_partner_ids = fields.Many2many('res.partner', compute='_compute_filtered_partner_ids')
    
    @api.depends('partner_id','partner_id.child_ids')
    def _compute_is_partner_have_child(self):
        for order in self:
            if order.partner_id:
                if order.partner_id.child_ids:
                    order.is_partner_have_child = True
                else:
                    order.is_partner_have_child = False
            else:
                order.is_partner_have_child = False

    def action_search_more_partner(self):
        xf_select_partnerline_wiz_ids = []
        user = self.env.user
        childs = self.partner_id.mapped('child_ids')
        user_type = self.env.user.xf_user_type_ids.mapped('type')
        param = self.env['ir.config_parameter'].sudo()
        raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
        restrict_to_own = raw_value.lower() in ['true', '1']

        if not self.is_partner_have_child:
            parent_id = self.partner_id.parent_id
            if restrict_to_own and 'salesperson' in user_type:
                if 'assistant' in user_type and user.supervisor_ids:
                    spv_id = user.supervisor_ids.mapped('id')
                    spv_childs = self.env['res.partner'].sudo().search([
                        ('id', 'child_of', parent_id.id),
                        ('salesperson_ids', 'in', spv_id),
                        ('approval_state', 'in', ['approved', False])
                    ])
                    childs = self.env['res.partner'].sudo().search([
                        ('id', 'child_of', parent_id.id),
                        ('salesperson_ids', 'in', self.env.user.id),
                        ('approval_state', 'in', ['approved', False])
                    ])
                    childs += spv_childs

                else:
                    childs = self.env['res.partner'].sudo().search([
                        ('id', 'child_of', parent_id.id),
                        ('salesperson_ids', 'in', self.env.user.id),
                        ('approval_state', 'in', ['approved', False])
                    ])
            else:
                childs = self.env['res.partner'].sudo().search([
                    ('id', 'child_of', parent_id.id),
                    ('id', '!=', parent_id.id),
                    ('approval_state', 'in', ['approved', False])
                ])
            # raise ValidationError("Sorry, this customer does not have any other contact persons.")
        else:
            if restrict_to_own and 'salesperson' in user_type:
                if 'assistant' in user_type and user.supervisor_ids:
                    spv_id = user.supervisor_ids.mapped('id')
                    spv_childs = self.env['res.partner'].sudo().search([
                        ('id', 'child_of', self.partner_id.id),
                        ('salesperson_ids', 'in', spv_id),
                        ('approval_state', 'in', ['approved', False])
                    ])
                    childs = self.env['res.partner'].sudo().search([
                        ('id', 'child_of', self.partner_id.id),
                        ('salesperson_ids', 'in', self.env.user.id),
                        ('approval_state', 'in', ['approved', False])
                    ])
                    childs += spv_childs

                else:
                    childs = self.env['res.partner'].sudo().search([
                        ('id', 'child_of', self.partner_id.id),
                        ('salesperson_ids', 'in', self.env.user.id),
                        ('approval_state', 'in', ['approved', False])
                    ])
            else:
                childs = self.env['res.partner'].sudo().search([
                    ('id', 'child_of', self.partner_id.id),
                    ('id', '!=', self.partner_id.id),
                    ('approval_state', 'in', ['approved', False])
                ])



        for child in childs:
            values = {
                'partner_id': child.id,
                'phone': child.phone,
                'email': child.email,
                'company_id': child.company_id.id,
                'salesperson_ids': child.salesperson_ids,
                'parent_id': child.parent_id.id,
                'crm_lead_id': self.id,
            }
            xf_select_partnerline_wiz_ids.append((0,0,values))

        wiz = self.env['xf.select.partner.wizard'].create({'xf_select_partnerline_wiz_ids': xf_select_partnerline_wiz_ids})
        return {
            "name": "Search: Customer",
            "type": "ir.actions.act_window",
            "res_model": "xf.select.partner.wizard",
            'view_mode': 'form',
            'res_id': wiz.id,
            'target': 'new',
        }

    @api.depends('team_id', 'partner_id')
    def _compute_partners(self):
        for lead in self:
            if not lead.team_id:
                lead.partners = self.env['res.partner']
                continue

            param = self.env['ir.config_parameter'].sudo()
            raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
            restrict_to_own = raw_value.lower() in ['true', '1']

            user = self.env.user
            user_types = user.xf_user_type_ids.mapped('type')

            if restrict_to_own:
                # Restrict aktif → filter ketat berdasar salesperson
                if 'salesperson' in user_types and 'assistant' in user_types and 'admin' not in user_types and user.supervisor_ids:
                    spv_ids = self.env.user.supervisor_ids.mapped('id')
                    supervisor_contacts = self.env['res.partner'].sudo().search([('has_salesperson','=',True),('salesperson_ids','in',spv_ids)])
                    supervisor_contacts = list(set(supervisor_contacts.mapped('parent_id.id')))
                    supervisor_contacts = [spv for spv in supervisor_contacts if spv]

                    # Cari child yang salesperson = user
                    child_namecards = self.env['res.partner'].sudo().search([
                        ('salesperson_ids', 'in', user.id),
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    company_ids = list(set(child_namecards.mapped('parent_id.id')))
                    company_ids = [cid for cid in company_ids if cid]

                    # Ambil individual tanpa parent, salesperson sama user atau kosong
                    individuals = self.env['res.partner'].sudo().search([
                        ('company_type', '=', 'person'),
                        ('parent_id', '=', False),
                        '|',
                        ('salesperson_ids', 'in', user.id),
                        ('salesperson_ids', '=', False),
                        ('approval_state', 'in', ['approved', False]),
                    ])

                    partner_ids = company_ids + individuals.ids + supervisor_contacts
                    partners = self.env['res.partner'].browse(partner_ids)
                elif 'salesperson' in user_types and 'admin' not in user_types:
                    # Cari child yang salesperson = user
                    child_namecards = self.env['res.partner'].sudo().search([
                        ('salesperson_ids', 'in', user.id),
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    company_ids = list(set(child_namecards.mapped('parent_id.id')))
                    company_ids = [cid for cid in company_ids if cid]

                    # Ambil individual tanpa parent, salesperson sama user atau kosong
                    individuals = self.env['res.partner'].sudo().search([
                        ('company_type', '=', 'person'),
                        ('parent_id', '=', False),
                        '|',
                        ('salesperson_ids', 'in', user.id),
                        ('salesperson_ids', '=', False),
                        ('approval_state', 'in', ['approved', False]),
                    ])

                    partner_ids = company_ids + individuals.ids
                    partners = self.env['res.partner'].browse(partner_ids)
                else:
                    # Admin user → ambil semua parent & individual tanpa filter salesperson
                    partners = self.env['res.partner'].sudo().search([
                        '|',
                        ('parent_id', '=', False),
                        ('company_type', '=', 'company'),
                        ('approval_state', 'in', ['approved', False]),
                    ])
            else:
                # Restrict tidak aktif → gunakan filter dari kode yang kamu beri (gabungan child person & company)
                user_type = user_types
                if 'salesperson' in user_types and 'assistant' in user_types and 'admin' not in user_types and user.supervisor_ids:
                    spv_ids = self.env.user.supervisor_ids.mapped('id')
                    supervisor_contacts = self.env['res.partner'].sudo().search([('has_salesperson','=',True),('salesperson_ids','in',spv_ids)])
                    supervisor_contacts = list(set(supervisor_contacts.mapped('parent_id.id')))
                    supervisor_contacts = [spv for spv in supervisor_contacts if spv]

                    # Filter ketika user salesperson tapi restrict off, gabungan dari kode kamu
                    contact_persons = self.env['res.partner'].sudo().search([
                        ('parent_id', '!=', False),
                        ('salesperson_ids', '=', []),
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    parents = self.env['res.partner'].sudo().search([
                        ('salesperson_ids', '=', False),
                        ('company_type', '=', 'person'),
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    all_parents = self.env['res.partner'].sudo().search([
                        ('company_type', '=', 'company'),
                        ('salesperson_ids', '=', False),
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    independent_individuals = self.env['res.partner'].sudo().search([
                        ('company_type', '=', 'person'),  # harus person/individual
                        ('parent_id', '=', False),        # TIDAK boleh punya parent company
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.ids + supervisor_contacts))
                    partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
                elif user_type and 'salesperson' in user_type:
                    # Filter ketika user salesperson tapi restrict off, gabungan dari kode kamu
                    contact_persons = self.env['res.partner'].sudo().search([
                        ('parent_id', '!=', False),
                        ('salesperson_ids', '=', []),
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    parents = self.env['res.partner'].sudo().search([
                        ('salesperson_ids', '=', False),
                        ('company_type', '=', 'person'),
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    all_parents = self.env['res.partner'].sudo().search([
                        ('company_type', '=', 'company'),
                        ('salesperson_ids', '=', False),
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    independent_individuals = self.env['res.partner'].sudo().search([
                        ('company_type', '=', 'person'),  # harus person/individual
                        ('parent_id', '=', False),        # TIDAK boleh punya parent company
                        ('approval_state', 'in', ['approved', False]),
                    ])
                    partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.ids))
                    partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
                else:
                    # User lain (admin misal) dapat semua individual & company utama (bukan child)
                    partners = self.env['res.partner'].sudo().search([
                        '|',
                        '&',
                            ('company_type', '=', 'person'),
                            ('parent_id', '=', False),
                        '&',
                            ('company_type', '=', 'company'),
                            ('parent_id', '=', False),
                        ('approval_state', 'in', ['approved', False])
                    ])

            lead.partners = partners

    def get_filtered_partners(self):
        self.ensure_one()
        
        param = self.env['ir.config_parameter'].sudo()
        raw_value = param.get_param('xingfloor_custom.xf_sales_namecard_security', 'False')
        restrict_to_own = raw_value.lower() in ['true', '1']

        user = self.env.user
        user_types = user.xf_user_type_ids.mapped('type')

        if restrict_to_own:
            # Restrict aktif → filter ketat berdasar salesperson
            if 'salesperson' in user_types and 'assistant' in user_types and 'admin' not in user_types and self.env.user.supervisor_ids:
                spv_ids = self.env.user.supervisor_ids.mapped('id')
                supervisor_contacts = self.env['res.partner'].sudo().search([('has_salesperson','=',True),('salesperson_ids','in',spv_ids)])
                supervisor_contacts = list(set(supervisor_contacts.mapped('parent_id.id')))
                supervisor_contacts = [spv for spv in supervisor_contacts if spv]

                childs = self.env['res.partner'].sudo().search([
                    ('id', 'child_of', self.partner_id.id),
                    ('salesperson_ids', 'in', supervisor_contacts),
                    ('approval_state', 'in', ['approved', False])
                ])
                # Cari child yang salesperson = user
                child_namecards = self.env['res.partner'].sudo().search([
                    ('salesperson_ids', 'in', user.id),
                    ('approval_state', 'in', ['approved', False]),
                ])
                company_ids = list(set(child_namecards.mapped('parent_id.id')))
                company_ids = [cid for cid in company_ids if cid]

                # Ambil individual tanpa parent, salesperson sama user atau kosong
                individuals = self.env['res.partner'].sudo().search([
                    ('company_type', '=', 'person'),
                    ('parent_id', '=', False),
                    '|',
                    ('salesperson_ids', 'in', user.id),
                    ('salesperson_ids', '=', False),
                    ('approval_state', 'in', ['approved', False]),
                ])

                partner_ids = company_ids + individuals.ids + supervisor_contacts
                partners = self.env['res.partner'].browse(partner_ids)
            elif 'salesperson' in user_types and 'admin' not in user_types:
                # Cari child yang salesperson = user
                child_namecards = self.env['res.partner'].sudo().search([
                    ('salesperson_ids', 'in', user.id),
                    ('approval_state', 'in', ['approved', False]),
                ])
                company_ids = list(set(child_namecards.mapped('parent_id.id')))
                company_ids = [cid for cid in company_ids if cid]

                # Ambil individual tanpa parent, salesperson sama user atau kosong
                individuals = self.env['res.partner'].sudo().search([
                    ('company_type', '=', 'person'),
                    ('parent_id', '=', False),
                    '|',
                    ('salesperson_ids', 'in', user.id),
                    ('salesperson_ids', '=', False),
                    ('approval_state', 'in', ['approved', False]),
                ])

                partner_ids = company_ids + individuals.ids
                partners = self.env['res.partner'].browse(partner_ids)
            else:
                # Admin user → ambil semua parent & individual tanpa filter salesperson
                partners = self.env['res.partner'].sudo().search([
                    '|',
                    ('parent_id', '=', False),
                    ('company_type', '=', 'company'),
                    ('approval_state', 'in', ['approved', False]),
                ])
        else:
            # Restrict tidak aktif → gunakan filter dari kode yang kamu beri (gabungan child person & company)
            user_type = user_types
            if 'salesperson' in user_types and 'assistant' in user_types and 'admin' not in user_types and self.env.user.supervisor_ids:
                spv_ids = self.env.user.supervisor_ids.mapped('id')
                supervisor_contacts = self.env['res.partner'].sudo().search([('has_salesperson','=',True),('salesperson_ids','in',spv_ids)])

                # Filter ketika user salesperson tapi restrict off, gabungan dari kode kamu
                contact_persons = self.env['res.partner'].sudo().search([
                    ('parent_id', '!=', False),
                    ('salesperson_ids', '=', []),
                    ('approval_state', 'in', ['approved', False]),
                ])
                parents = self.env['res.partner'].sudo().search([
                    ('salesperson_ids', '=', False),
                    ('company_type', '=', 'person'),
                    ('approval_state', 'in', ['approved', False]),
                ])
                all_parents = self.env['res.partner'].sudo().search([
                    ('company_type', '=', 'company'),
                    ('salesperson_ids', '=', False),
                    ('approval_state', 'in', ['approved', False]),
                ])
                independent_individuals = self.env['res.partner'].sudo().search([
                    ('company_type', '=', 'person'),  # harus person/individual
                    ('parent_id', '=', False),        # TIDAK boleh punya parent company
                    ('approval_state', 'in', ['approved', False]),
                ])
                partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.ids + supervisor_contacts.ids))
                partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
            elif user_type and 'salesperson' in user_type:
                # Filter ketika user salesperson tapi restrict off, gabungan dari kode kamu
                contact_persons = self.env['res.partner'].sudo().search([
                    ('parent_id', '!=', False),
                    ('salesperson_ids', '=', []),
                    ('approval_state', 'in', ['approved', False]),
                ])
                parents = self.env['res.partner'].sudo().search([
                    ('salesperson_ids', '=', False),
                    ('company_type', '=', 'person'),
                    ('approval_state', 'in', ['approved', False]),
                ])
                all_parents = self.env['res.partner'].sudo().search([
                    ('company_type', '=', 'company'),
                    ('salesperson_ids', '=', False),
                    ('approval_state', 'in', ['approved', False]),
                ])
                independent_individuals = self.env['res.partner'].sudo().search([
                    ('company_type', '=', 'person'),  # harus person/individual
                    ('parent_id', '=', False),        # TIDAK boleh punya parent company
                    ('approval_state', 'in', ['approved', False]),
                ])
                partner_list = list(set(parents.ids + contact_persons.ids + all_parents.ids + independent_individuals.ids))
                partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
            else:
                # User lain (admin misal) dapat semua individual & company utama (bukan child)
                partners = self.env['res.partner'].sudo().search([
                    '|',
                    '&',
                        ('company_type', '=', 'person'),
                        ('parent_id', '=', False),
                    '&',
                        ('company_type', '=', 'company'),
                        ('parent_id', '=', False),
                    ('approval_state', 'in', ['approved', False])
                ])

        return partners



    @api.depends('user_id')
    def _compute_filtered_partner_ids(self):
        for lead in self:
            lead.filtered_partner_ids = lead.get_filtered_partners()
            
    @api.model
    def default_get(self, fields_list):
        res = super(CrmLead, self).default_get(fields_list)
        user = self.env.user

        if user.xf_user_crm_type:
            res['crm_type'] = user.xf_user_crm_type
        return res

    @api.model_create_multi
    def create(self, vals_list):
        res = super(CrmLead, self).create(vals_list)
        for vals in vals_list:
            res.partner_id.parent_id = res.company_name_id
        return res

    @api.depends('message_ids','message_ids.message_type')
    def _compute_last_comment(self):
        for lead in self:
            if lead.message_ids:
                comment_lines = lead.message_ids.filtered(lambda x: x.message_type == 'comment')
                last_three_comments = comment_lines.sorted(key=lambda x: x.id, reverse=True)[:3]
                last_comment = ''
                lead.comment_is_new = True
                for comment in last_three_comments:
                    author = comment.author_id.name or ''
                    comment_date = comment.date.strftime('%d/%m/%Y') if comment.date else ''
                    clean_comment = BeautifulSoup(comment.body or '', "html.parser").get_text(strip=True)
                    last_comment += f"{author} - {comment_date} {clean_comment}<br />"
                lead.last_comment = last_comment
            else:
                lead.last_comment = ''

    @api.model
    def reset_comment_flag(self, lead_id):
        lead = self.browse(int(lead_id))
        if lead.exists():
            lead.comment_is_new = False
        return True

    @api.model
    def search(self, args, offset=0, limit=None, order=None, **kwargs):
        user = self.env.user
        user_roles = user.xf_user_type_ids.mapped('type')
        if 'salesperson' in user_roles and 'admin' not in user_roles:
            args = list(args) + [('user_id', '=', user.id)]
        return super().search(args, offset=offset, limit=limit, order=order, **kwargs)

    @api.model
    def read_group(self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True):
        user = self.env.user
        user_roles = user.xf_user_type_ids.mapped('type')
        if 'salesperson' in user_roles and 'admin' not in user_roles:
            domain = list(domain) + [('user_id', '=', user.id)]
        return super().read_group(domain, fields, groupby, offset=offset, limit=limit, orderby=orderby, lazy=lazy)
    
    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None):
        user = self.env.user
        user_roles = user.xf_user_type_ids.mapped('type')
        if 'salesperson' in user_roles and 'admin' not in user_roles:
            domain = list(domain or []) + [('user_id', '=', user.id)]
        return super().search_read(domain, fields, offset=offset, limit=limit, order=order)

    def read(self, fields=None, load='_classic_read'):
        user = self.env.user
        user_roles = user.xf_user_type_ids.mapped('type')
        if 'salesperson' in user_roles and 'admin' not in user_roles:
            records = self.filtered(lambda r: r.user_id == user)
            return super(CrmLead, records).read(fields, load=load)
        return super().read(fields, load=load)

class XFAnnouncement(models.Model):
    _name = 'xf.announcement'
    _description = 'Xingfloor Announcement'

    name = fields.Char(string='Name', required=True)
    body = fields.Text(string='Text', required=True)
    is_active = fields.Boolean('Is Active', default=False)