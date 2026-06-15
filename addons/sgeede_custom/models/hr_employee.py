from odoo import api, fields, models, tools, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError
from docx import Document
import os
import re
import io
import base64

class HrEmployee(models.Model):
    _inherit = "hr.employee"

    bank_account = fields.Char('Bank Account')
    bank = fields.Char('Bank')
    beneficiary_name = fields.Char('Beneficiary Name')
    date_join = fields.Date('Join Date')
    npwp = fields.Char('NPWP')
    blood_type = fields.Char('Blood Type')
    mother_name = fields.Char('Mother Name')
    contract_end = fields.Date(string='Contract End', compute='_compute_contract_detail', store=True)
    contract_start = fields.Date(string='Contract Start', compute='_compute_contract_detail', store=True)
    contract_wage = fields.Float(string='Contract Wage', compute='_compute_contract_detail', store=True)

    @api.depends('contract_id', 'contract_id.wage' , 'contract_id.date_end', 'contract_id.date_start', 'contract_ids')
    def _compute_contract_detail(self):
        for employee in self:
            employee.contract_start = False
            employee.contract_end = False
            employee.contract_wage = False
            if employee.contract_id:
                employee.contract_start = employee.contract_id.date_start
                employee.contract_end = employee.contract_id.date_end
                employee.contract_wage = employee.contract_id.wage
    
    def action_open_generate_contract(self):
        self.ensure_one()
        sgeedeContractObj = self.env['sgeede.contract'].sudo()
        sgeedeContractlineObj = self.env['sgeede.contract.line'].sudo()
        sgeedeContractFieldObj = self.env['sgeede.contract.field'].sudo()
        employeeObj = self.env['hr.employee'].sudo()
        company = self.env.user.company_id
        contract_doc = company.contract_document
        if not contract_doc:
            raise UserError(_('Please upload contract document first!'))

        sgeedeContract = sgeedeContractObj.create({
            'employee_id': self.id
        })
        for key in employeeObj.fields_get():
            if employeeObj._fields[key].type not in ['one2many', 'many2one', 'binary', 'many2many', 'properties', 'boolean']:
                sgeedeContractFieldObj.create({
                    'field_key': key,
                    'field_name': employeeObj._fields[key].string,
                    'field_type': employeeObj._fields[key].type,
                    'contract_id': sgeedeContract.id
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
            if search_word not in ['today', 'today_date', 'sequence', 'today_month', 'today_year']:
                field = sgeedeContractFieldObj.search([('contract_id', '=', sgeedeContract.id), ('field_key', '=', search_word)], limit=1)
                sgeedeContractlineObj.create({
                    'name': word,
                    'field_id' : field.id,
                    'contract_id': sgeedeContract.id
                })
        
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_contract')
        action['res_id'] = sgeedeContract.id
        action['context'] = {'default_contract_ids': self.ids}
        
        return action