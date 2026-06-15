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


class SgeedeContract(models.TransientModel):
    _name = 'sgeede.contract'

    data_ids = fields.One2many('sgeede.contract.line', 'contract_id', string='Invoices')
    employee_id = fields.Many2one('hr.employee', 'Employee')
    file = fields.Binary('File')
    filename = fields.Char('Filename')

    def action_generate_contract(self):
        company = self.env.user.company_id
        sequence = company.contract_sequence
        list_day = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu']
        list_month = [None, 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']
        if any(not data.field_id for data in self.data_ids):
            raise UserError(_('Employee field cannot be empty!'))
        with io.BytesIO(base64.b64decode(company.contract_document)) as f:
            doc = Document(f)
            for word in ['$_today_$', '$_today_date_$', '$_sequence_$', '$_today_month_$', '$_today_year_$']:
                today = datetime.now() + relativedelta(hours=7)
                today_day = list_day[today.weekday()]
                today_month = list_month[today.month]
                replaced_str = ''
                if word == '$_today_$':
                    replaced_str = "{}, {} {} {}".format(today_day, today.day, today_month, today.year)
                elif word == '$_today_date_$':
                    replaced_str = "{} {} {}".format(today.day, today_month, today.year)
                elif word == '$_sequence_$':
                    replaced_str = str(sequence).zfill(3)
                elif word == '$_today_month_$':
                    replaced_str = today.strftime("%m")
                elif word == '$_today_year_$':
                    replaced_str = today.strftime("%Y")

                for paragraph in doc.paragraphs:
                    if word in paragraph.text:
                        paragraph.text = paragraph.text.replace(word, replaced_str)
                        if 'PKWT' in paragraph.text:
                            for run in paragraph.runs:
                                run.bold = True

                for table in doc.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            if word in cell.text:
                                cell.text = cell.text.replace(word, replaced_str)

            for data in self.data_ids:
                replaced_str = ''
                field_type = data.field_id.field_type
                field_key = data.field_id.field_key
                if self.employee_id[field_key]:
                    if field_type in ['integer', 'float']:
                        replaced_str = str(self.employee_id[field_key])
                        if field_key == 'contract_wage':
                            int_val = int(self.employee_id[field_key])
                            replaced_str = f"{self.employee_id.currency_id.symbol} {int_val:,}"
                    elif field_type == 'selection':
                        replaced_str = dict(self.employee_id._fields[field_key].selection).get(self.employee_id[field_key])
                    elif field_type in ['date', 'datetime']:
                        date_row = self.employee_id[field_key]
                        get_month = list_month[date_row.month]
                        replaced_str = "{} {} {}".format(date_row.day, get_month, date_row.year)
                    else:
                        replaced_str = str(self.employee_id[field_key])
                
                for paragraph in doc.paragraphs:
                    if data.name in paragraph.text:
                        paragraph.text = paragraph.text.replace(data.name, replaced_str)

                for table in doc.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            if data.name in cell.text:
                                cell.text = cell.text.replace(data.name, replaced_str)

            filename = f"Contract - {self.employee_id.name}.docx"
            doc.save(f'/tmp/{filename}')
            buf = base64.b64encode(open('/tmp/' + filename, 'rb+').read())
            self.file = buf
            self.filename = filename
        
        company.contract_sequence = sequence + 1
        
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_contract')
        action['res_id'] = self.id

        return action

class SgeedeContractLine(models.TransientModel):
    _name = 'sgeede.contract.line'
    _rec_name = 'name'
    
    name = fields.Char('Name')
    field_id = fields.Many2one(comodel_name='sgeede.contract.field', string='Employee Field', domain="[('contract_id', '=', contract_id)]")
    contract_id = fields.Many2one(comodel_name='sgeede.contract', string='Contract ID')

class SgeedeContractField(models.TransientModel):
    _name = 'sgeede.contract.field'
    _rec_name = 'field_name'
    _order = 'field_name asc'

    contract_id = fields.Many2one(comodel_name='sgeede.contract', string='Contract ID')
    field_name = fields.Char('Name')
    field_key = fields.Char('Key')
    field_type = fields.Char('Type')


