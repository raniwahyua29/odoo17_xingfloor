from odoo import api, fields, models, tools, _
from collections import defaultdict
from datetime import timedelta, date, datetime
from odoo.exceptions import UserError
from docx import Document
import os
import re
import io
import base64

class Project(models.Model):
    _inherit = "project.project"

    project_update_count = fields.Integer( compute='_compute_project_update_count', string='Project Update Count')
    customer_name = fields.Char(related='partner_id.name', string='Customer Name', readonly=True)
    company_name = fields.Char(related='company_id.name', string='Company Name', readonly=True)

    # Comment: Override func default to avoid bug 
    @api.onchange('date_start', 'date')
    def _onchange_planned_date(self):
        for project in self:
            pass

    def _compute_project_update_count(self):
        project_and_state_counts = self.env['project.update'].with_context(
            active_test=any(project.active for project in self)
        )._read_group(
            [('project_id', 'in', self.ids)],
            ['project_id', 'status'],
            ['__count'],
        )

        update_count_per_project_id = defaultdict(lambda: {
            'update_count': 0,
        })

        for project, state, count in project_and_state_counts:
            update_count_per_project_id[project.id]['update_count'] += count
        for project in self:
            [update_count] = update_count_per_project_id[project.id].values()
            project.project_update_count = update_count

    def action_open_generate_contract_project(self):
        self.ensure_one()
        sgeedeProjectObj = self.env['sgeede.project'].sudo()
        sgeedeProjectlineObj = self.env['sgeede.project.line'].sudo()
        sgeedeProjectFieldObj = self.env['sgeede.project.field'].sudo()
        projectObj = self.env['project.project'].sudo()
        company = self.env.user.company_id
        contract_doc = company.project_document
        if not contract_doc:
            raise UserError(_('Please upload project contract document first!'))

        sgeedeProject = sgeedeProjectObj.create({
            'project_id': self.id
        })
        for key in projectObj.fields_get():
            if projectObj._fields[key].type not in ['one2many', 'many2one', 'binary', 'many2many', 'properties', 'boolean']:
                sgeedeProjectFieldObj.create({
                    'field_key': key,
                    'field_name': projectObj._fields[key].string,
                    'field_type': projectObj._fields[key].type,
                    'project_id': sgeedeProject.id
                })

        matched_words = set()
        search_pattern = r'\$_\w+_\$'
        with io.BytesIO(base64.b64decode(contract_doc)) as f:
            doc = Document(f)
            for paragraph in doc.paragraphs:
                matches = re.findall(search_pattern, paragraph.text)
                matched_words.update(matches)

        for word in matched_words:
            search_word = word
            search_word = search_word.replace('$_', '').replace('_$', '')
            field = sgeedeProjectFieldObj.search([('project_id', '=', sgeedeProject.id), ('field_key', '=', search_word)], limit=1)
            sgeedeProjectlineObj.create({
                'name': word,
                'field_id' : field.id,
                'project_id': sgeedeProject.id
            })
        
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_contract_project')
        action['res_id'] = sgeedeProject.id
        action['context'] = {'default_project_ids': self.ids}
        
        return action

class ProjectUpdate(models.Model):
    _inherit = "project.update"

    project_name_cropped = fields.Char(compute='_compute_project_name_cropped', string='Project Name Cropped')

    @api.depends('project_id.name')
    def _compute_project_name_cropped(self):
        for update in self:
            update.project_name_cropped = (update.project_id.name[:40] + '...') if len(update.project_id.name) > 40 else update.project_id.name