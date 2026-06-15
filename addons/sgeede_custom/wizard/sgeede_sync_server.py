# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.tools.translate import _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, date, timedelta
import requests
import urllib.request
import random
import json
import xmlrpc.client
import ssl

class SgeedeSyncServer(models.TransientModel):
    _name = 'sgeede.sync.server'

    results = fields.Html('Result')
    server_ids = fields.One2many('sgeede.sync.server.line', 'sgeede_server_id', string='Servers')
    is_update = fields.Boolean('Update Lock Dates', default=False)

    def action_sync(self):
        context = dict(self._context or {})
        company = self.env.user.company_id
        serverLineObj = self.env['sgeede.sync.server.line'].sudo()
        results = """
            <table class="table table-borderless" style='width:100%;'>
                <thead>
                    <tr>
                        <th style="width:20%"></th>
                        <th class="text-center" style="width:40%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">Journal Entries Lock Date</th>
                        <th class="text-center" style="width:40%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">All Users Lock Date</th>
                    </tr>
                </thead>
                <tbody>
        """
        for server in company.sgeede_server_ids.filtered(lambda x: x.apply_lock_date):
            name = server.name
            base_url = server.base_url
            db_name = server.database_name
            username = server.username_key
            password = server.password_key
            if not base_url or not db_name or not username or not password:
                continue
            
            try:
                common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
                models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
                common.version()
                uid = common.authenticate(db_name, username, password, {})
                [syncLockDate] = models.execute_kw(db_name, uid, password,
                    'res.company', 'search_read', [[]], {'fields': ['fiscalyear_lock_date', 'period_lock_date', 'tax_lock_date'], 'limit': 1})
                results += """
                    <tr>
                        <td class="text-center" style="width:20%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{name}</td>
                        <td class="text-center" style="width:40%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{period_lock_date}</td>
                        <td class="text-center" style="width:40%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{fiscalyear_lock_date}</td>
                    </tr>
                """.format(name=name, period_lock_date=syncLockDate['period_lock_date'], fiscalyear_lock_date=syncLockDate['fiscalyear_lock_date'])

                serverLineObj.create({
                    'name': name,
                    'base_url': base_url,
                    'database_name': db_name,
                    'username': username,
                    'password': password,
                    'company_id': syncLockDate['id'],
                    'period_lock_date': syncLockDate['period_lock_date'],
                    'fiscalyear_lock_date': syncLockDate['fiscalyear_lock_date'],
                    'sgeede_server_id': self.id
                })
            except Exception as e:
                results += """
                    <tr>
                        <td class="text-center" style="width:20%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{name}</td>
                        <td class="text-center" style="width:40%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);" colspan="2">{msg} Refused to connect: please check configuration</td>
                    </tr>
                """.format(name=name, msg=e)

        results += """</tbody>
                    </table>"""
        self.results = results
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_sync_server')
        action['res_id'] = self.id
        return action
    
class SgeedeSyncServerLine(models.TransientModel):
    _name = 'sgeede.sync.server.line'

    name = fields.Char('Name')
    period_lock_date = fields.Date('Journal Entries Lock Date')
    fiscalyear_lock_date = fields.Date('All Users Lock Date')
    sgeede_server_id = fields.Many2one('sgeede.sync.server', string='SGEEDE Server')
    base_url = fields.Char('Base URL')
    database_name = fields.Char('Database Name')
    username = fields.Char('Username')
    password = fields.Char('Password')
    company_id = fields.Integer('Company ID')

    def action_set_date(self):
        self.ensure_one()
        common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(self.base_url))
        models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(self.base_url))
        common.version()
        uid = common.authenticate(self.database_name, self.username, self.password, {})
        try:
            wizard_id = models.execute_kw(self.database_name, uid, self.password, 'account.change.lock.date', 'create', [{
                    'period_lock_date': self.period_lock_date,
                    'fiscalyear_lock_date': self.fiscalyear_lock_date
                }])
            models.execute_kw(self.database_name, uid, self.password, 'account.change.lock.date', 'change_lock_date', [wizard_id])
        except Exception as e:
            raise ValidationError(_('Please set your company URL Data!'))
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_sync_server')
        action['res_id'] = self.sgeede_server_id.id
        return action

class SgeedeSyncAccountReport(models.TransientModel):
    _name = 'sgeede.sync.account.report'

    results = fields.Html('Result')
    report_date_id = fields.Many2one('sgeede.sync.account.report.date', string='Date')

    @api.onchange('report_date_id')
    def onchange_report_date_id(self):
        for rec in self:
            if rec.report_date_id and rec.report_date_id.date_start and rec.report_date_id.date_end:
                rec.results = self.generate_results(rec.report_date_id.date_start, rec.report_date_id.date_end)

    def generate_results(self, date_start, date_end):
        company = self.env.user.company_id
        sgeedeReportObj = self.env['sgeede.account.report'].sudo()
        sgeedeReport = sgeedeReportObj.search([])
        results = """
            <table class="table table-borderless" style='width:100%;'>
                <thead>
                    <tr>
                        <th style="width:19%"></th>
                        <th class="text-center" style="width:19%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">Revenue</th>
                        <th class="text-center" style="width:19%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">COGS</th>
                        <th class="text-center" style="width:19%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">Expense</th>
                        <th class="text-center" style="width:19%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">Nett Profit</th>
                        <th style="width:5%"></th>
                    </tr>
                </thead>
                <tbody>
        """
        sum_nett_profit = 0
        for server in company.sgeede_server_ids.filtered(lambda x: x.apply_profit_and_loss):
            serverdata = sgeedeReport.filtered(lambda x: x.sgeede_server_id.id == server.id and x.date_start >= date_start and x.date_end <= date_end)
            total_revenue = sum(data.total_revenue for data in serverdata)
            total_revenue = "{:,.2f}".format(total_revenue)
            total_cogs = sum(data.total_cogs for data in serverdata)
            total_cogs = "{:,.2f}".format(total_cogs)
            total_expense = sum(data.total_expense for data in serverdata)
            total_expense = "{:,.2f}".format(total_expense)
            total_nett_profit = sum(data.total_nett_profit for data in serverdata)
            sum_nett_profit += total_nett_profit
            total_nett_profit = "{:,.2f}".format(total_nett_profit)

            results += """
                <tr>
                    <td class="text-center" style="width:19%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{name}</td>
                    <td style="text-align:right !important;width:19%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{revenue}</td>
                    <td style="text-align:right !important;width:19%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{cogs}</td>
                    <td style="text-align:right !important;width:19%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{expense}</td>
                    <td style="text-align:right !important;width:19%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{nett_profit}</td>
                    <td style="text-align:center !important;width:5%;font-size:20px; line-height:15px"><a href="{href}/web" target="_blank"><i class="o_button_icon fa fa-fw fa-external-link"></i></a></td>
                </tr>
            """.format(name=server.name, revenue=total_revenue, cogs=total_cogs, expense=total_expense, nett_profit=total_nett_profit, href=server.base_url)

        sum_nett_profit = "{:,.2f}".format(sum_nett_profit)
        results += """
            <tr>
                <td class="text-center" style="width:19%;font-weight:500;font-size:15px;">Total</td>
                <td colspan="3" style="text-align:right !important;width:19%;font-weight:400;font-size:15px;"></td>
                <td style="text-align:right !important;width:19%;font-weight:500;font-size:15px;">{sum_nett_profit}</td>
                <td style="text-align:center !important;width:5%;"></td>
            </tr>
        """.format(sum_nett_profit=sum_nett_profit)
        results += """</tbody></table>"""
        return results

    def default_get(self, vals):
        rec = super(SgeedeSyncAccountReport, self).default_get(vals)
        context = dict(self._context or {})
        company = self.env.user.company_id
        sgeedeReportDateObj = self.env['sgeede.sync.account.report.date'].sudo()
        sgeedeReportObj = self.env['sgeede.account.report'].sudo()
        sgeedeReport = sgeedeReportObj.search([])
        if not sgeedeReport:
            return rec
        
        min_date = min(sgeedeReport.mapped('date_start'))
        max_date = max(sgeedeReport.mapped('date_end'))

        month_dict = {}
        current_month = min_date.month
        current_year = min_date.year
        while (current_year < max_date.year or (current_year == max_date.year and current_month <= max_date.month)):
            start_of_month = date(current_year, current_month, 1)

            if current_month == 12:
                end_of_month = date(current_year, 12, 31)
            else:
                next_month = start_of_month.replace(month=start_of_month.month + 1)
                end_of_month = next_month - timedelta(days=1)

            if start_of_month < min_date:
                start_of_month = min_date

            if end_of_month > max_date:
                end_of_month = max_date

            month_dict[start_of_month.strftime('%B %Y')] = [start_of_month, end_of_month]

            current_month += 1
            if current_month > 12:
                current_month = 1
                current_year += 1

        # Search & Delete all existing date
        for key, value in month_dict.items():
            checkDate = sgeedeReportDateObj.search([('name', '=', key), ('date_start', '=', value[0]), ('date_end', '=', value[1])])
            if not checkDate:
                sgeedeReportDateObj.create({
                    'name' : key,
                    'date_start': value[0],
                    'date_end': value[1],
                })
        
        date_query = list(month_dict.values())[-2]
        results = self.generate_results(date_query[0], date_query[1])
        month_key = list(month_dict.keys())[-2]
        report_date_id = sgeedeReportDateObj.search([('name', '=', month_key)], limit=1)
        rec['report_date_id'] = report_date_id.id if report_date_id else False
        rec['results'] = results
        return rec

class SgeedeSyncBalanceSheetReport(models.TransientModel):
    _name = 'sgeede.sync.balance.sheet.report'

    results = fields.Html('Result')
    report_date_id = fields.Many2one('sgeede.sync.account.report.date', string='Date')

    @api.onchange('report_date_id')
    def onchange_report_date_id(self):
        for rec in self:
            if rec.report_date_id and rec.report_date_id.date_start and rec.report_date_id.date_end:
                rec.results = self.generate_results(rec.report_date_id.date_start, rec.report_date_id.date_end)

    def generate_results(self, date_start, date_end):
        company = self.env.user.company_id
        sgeedeReportObj = self.env['sgeede.account.report'].sudo()
        sgeedeReport = sgeedeReportObj.search([])
        results = """
            <table class="table table-borderless" style='width:100%;'>
                <thead>
                    <tr>
                        <th style="width:26%"></th>
                        <th class="text-center" style="width:23%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">Asset</th>
                        <th class="text-center" style="width:23%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">Liability</th>
                        <th class="text-center" style="width:23%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">Equity</th>
                        <th style="width:5%"></th>
                    </tr>
                </thead>
                <tbody>
        """
        sum_asset = 0
        sum_liability = 0
        sum_equity = 0
        for server in company.sgeede_server_ids.filtered(lambda x: x.apply_balance_sheet):
            serverdata = sgeedeReport.filtered(lambda x: x.sgeede_server_id.id == server.id and x.date_start >= date_start and x.date_end <= date_end)
            total_asset = sum(data.total_asset for data in serverdata)
            sum_asset += total_asset
            total_asset = "{:,.2f}".format(total_asset)
            total_liability = sum(data.total_liability for data in serverdata)
            sum_liability += total_liability
            total_liability = "{:,.2f}".format(total_liability)
            total_equity = sum(data.total_equity for data in serverdata)
            sum_equity += total_equity
            total_equity = "{:,.2f}".format(total_equity)
            
            results += """
                <tr>
                    <td class="text-center" style="width:26%;font-weight:500;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{name}</td>
                    <td style="text-align:right !important;width:23%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{asset}</td>
                    <td style="text-align:right !important;width:23%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{liability}</td>
                    <td style="text-align:right !important;width:23%;font-weight:400;font-size:15px;border: 1px solid rgba(48, 48, 48, 0.2);">{equity}</td>
                    <td style="text-align:center !important;width:5%;font-size:20px; line-height:15px"><a href="{href}/web" target="_blank"><i class="o_button_icon fa fa-fw fa-external-link"></i></a></td>
                </tr>
            """.format(name=server.name, asset=total_asset, liability=total_liability, equity=total_equity, href=server.base_url)

        sum_asset = "{:,.2f}".format(sum_asset)
        sum_liability = "{:,.2f}".format(sum_liability)
        sum_equity = "{:,.2f}".format(sum_equity)
        results += """
            <tr>
                <td class="text-center" style="width:26%;font-weight:500;font-size:15px;">Total</td>
                <td style="text-align:right !important;width:23%;font-weight:500;font-size:15px;">{sum_asset}</td>
                <td style="text-align:right !important;width:23%;font-weight:500;font-size:15px;">{sum_liability}</td>
                <td style="text-align:right !important;width:23%;font-weight:500;font-size:15px;">{sum_equity}</td>
                <td style="text-align:center !important;width:5%;"></td>
            </tr>
        """.format(sum_asset=sum_asset, sum_liability=sum_liability, sum_equity=sum_equity)
        results += """</tbody></table>"""
        return results

    def default_get(self, vals):
        rec = super(SgeedeSyncBalanceSheetReport, self).default_get(vals)
        context = dict(self._context or {})
        company = self.env.user.company_id
        sgeedeReportDateObj = self.env['sgeede.sync.account.report.date'].sudo()
        sgeedeReportObj = self.env['sgeede.account.report'].sudo()
        sgeedeReport = sgeedeReportObj.search([])
        if not sgeedeReport:
            return rec
        
        min_date = min(sgeedeReport.mapped('date_start'))
        max_date = max(sgeedeReport.mapped('date_end'))

        month_dict = {}
        current_month = min_date.month
        current_year = min_date.year
        while (current_year < max_date.year or (current_year == max_date.year and current_month <= max_date.month)):
            start_of_month = date(current_year, current_month, 1)

            if current_month == 12:
                end_of_month = date(current_year, 12, 31)
            else:
                next_month = start_of_month.replace(month=start_of_month.month + 1)
                end_of_month = next_month - timedelta(days=1)

            if start_of_month < min_date:
                start_of_month = min_date

            if end_of_month > max_date:
                end_of_month = max_date

            month_dict[start_of_month.strftime('%B %Y')] = [start_of_month, end_of_month]

            current_month += 1
            if current_month > 12:
                current_month = 1
                current_year += 1

        # Search all existing date
        for key, value in month_dict.items():
            checkDate = sgeedeReportDateObj.search([('name', '=', key), ('date_start', '=', value[0]), ('date_end', '=', value[1])])
            if not checkDate:
                sgeedeReportDateObj.create({
                    'name' : key,
                    'date_start': value[0],
                    'date_end': value[1],
                })
        
        date_query = list(month_dict.values())[-2]
        results = self.generate_results(date_query[0], date_query[1])
        month_key = list(month_dict.keys())[-2]
        report_date_id = sgeedeReportDateObj.search([('name', '=', month_key)], limit=1)
        rec['report_date_id'] = report_date_id.id if report_date_id else False
        rec['results'] = results
        return rec

class SgeedeSyncAccountReportDate(models.TransientModel):
    _name = 'sgeede.sync.account.report.date'
    _rec_name = 'name'
    _order = 'date_start desc'

    name = fields.Char('name')
    date_start = fields.Date('Start Date')
    date_end = fields.Date('End Date')