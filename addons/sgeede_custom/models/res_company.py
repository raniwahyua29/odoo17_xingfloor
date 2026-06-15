from odoo import api, fields, models, tools, _
from datetime import timedelta, date, datetime
from dateutil.relativedelta import relativedelta

class Company(models.Model):
    _inherit = "res.company"

    url_data = fields.Char('Base URL')
    database_name = fields.Char('DB Name')
    username_key = fields.Char('Username')
    password_key = fields.Char('Password')
    contract_document = fields.Binary('Employee Documents')
    contract_sequence = fields.Integer('Contract Sequence', default=1)
    project_document = fields.Binary('Project Documents')
    emails_reminder = fields.Char('Emails Reminder')

    sgeede_server_ids = fields.One2many('sgeede.server', 'company_id', string='Servers')

    aws_region_name = fields.Char('AWS Region Name')
    aws_access_key_id = fields.Char('AWS Access Key ID')
    aws_secret_access_key = fields.Char('AWS Secret Access Key')

    def action_reminder_contract(self, month=2):
        today = datetime.now() + relativedelta(hours=7)
        employee_obj = self.env['hr.employee'].sudo()
        company = self.env.user.company_id
        emails = company.emails_reminder
        employees = employee_obj.search([])
        msg = ""
        for employee in employees:
            if employee.contract_end <= (today.date() + relativedelta(months=month)):
                msg += f"&#x2022; {employee.name} : {employee.contract_end.strftime('%d %B %Y')}<br/>"
        
        if msg and emails:
            try:
                email_to = emails.split(',')[0]
                email_cc = emails
                body_html = f"Dear Recipient,<br/><br/>We would like to bring to your attention that the current contract for the following employees have less than 2 months left on their contracts:<br/>{msg}"
                mail_values = {
                    'email_to': email_to,
                    'email_cc': email_cc,
                    'subject': f"SGEEDE Contract Reminder",
                    'body_html': body_html,
                }
                mail = self.env['mail.mail'].create(mail_values)
                mail.send()
            except Exception as e:
                pass
            
        return True
        
    def action_reminder_probation(self, month=1):
        today = datetime.now() + relativedelta(hours=7)
        employee_obj = self.env['hr.employee'].sudo()
        company = self.env.user.company_id
        emails = company.emails_reminder
        employees = employee_obj.search([])
        msg = ""
        for employee in employees:
            probation_end = employee.date_join + relativedelta(months=3)
            if probation_end >= today.date() and probation_end <= (today.date() + relativedelta(months=month)):
                msg += f"&#x2022; {employee.name} : {probation_end.strftime('%d %B %Y')}<br/>"
        
        if msg and emails:
            try:
                email_to = emails.split(',')[0]
                email_cc = emails
                body_html = f"Dear Recipient,<br/><br/>We would like to bring to your attention that the probation period of the following employees is almost finished:<br/>{msg}"
                mail_values = {
                    'email_to': email_to,
                    'email_cc': email_cc,
                    'subject': f"SGEEDE Probation Reminder",
                    'body_html': body_html,
                }
                mail = self.env['mail.mail'].create(mail_values)
                mail.send()
            except Exception as e:
                pass
            
        return True

    def cron_sync_aws_server(self):
        syncAWSObj = self.env['sgeede.sync.aws.server'].sudo()

        awsData = syncAWSObj.create({})
        awsData.action_sync_aws_server()
        return True

