# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.tools.translate import _
from odoo.exceptions import UserError
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import requests
import xmlrpc.client
from docx import Document
import os
import re
import io
import base64


class SgeedeProject(models.TransientModel):
    _name = 'sgeede.project'

    data_ids = fields.One2many('sgeede.project.line', 'project_id', string='Project')
    project_id = fields.Many2one('project.project', 'Project')
    file = fields.Binary('File')
    filename = fields.Char('Filename')

    def action_generate_contract_project(self):
        company = self.env.user.company_id
        if any(not data.field_id for data in self.data_ids):
            raise UserError(_('Project field cannot be empty!'))
        with io.BytesIO(base64.b64decode(company.project_document)) as f:
            doc = Document(f)
            for data in self.data_ids:
                replaced_str = ''
                field_type = data.field_id.field_type
                field_key = data.field_id.field_key
                if self.project_id[field_key]:
                    if field_type in ['integer', 'float']:
                        replaced_str = str(self.project_id[field_key])
                    elif field_type == 'selection':
                        replaced_str = dict(self.project_id._fields[field_key].selection).get(self.project_id[field_key])
                    elif field_type in ['date', 'datetime']:
                        date_row = self.project_id[field_key]
                        date_row = date_row.strftime('%d %B %Y')
                        replaced_str = date_row
                    else:
                        replaced_str = str(self.project_id[field_key])
                
                
                for paragraph in doc.paragraphs:
                    if data.name in paragraph.text:
                        paragraph.text = paragraph.text.replace(data.name, replaced_str)

                for table in doc.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            if data.name in cell.text:
                                cell.text = cell.text.replace(data.name, replaced_str)

            filename = f"Contract - {self.project_id.name}.docx"
            doc.save(f'/tmp/{filename}')
            buf = base64.b64encode(open('/tmp/' + filename, 'rb+').read())
            self.file = buf
            self.filename = filename
        
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_contract_project')
        action['res_id'] = self.id

        return action

class SgeedeProjectLine(models.TransientModel):
    _name = 'sgeede.project.line'
    _rec_name = 'name'
    
    name = fields.Char('Name')
    field_id = fields.Many2one(comodel_name='sgeede.project.field', string='Project Field', domain="[('project_id', '=', project_id)]")
    project_id = fields.Many2one(comodel_name='sgeede.project', string='Project ID')

class SgeedeProjectField(models.TransientModel):
    _name = 'sgeede.project.field'
    _rec_name = 'field_name'
    _order = 'field_name asc'

    project_id = fields.Many2one(comodel_name='sgeede.project', string='Project ID')
    field_name = fields.Char('Name')
    field_key = fields.Char('Key')
    field_type = fields.Char('Type')


