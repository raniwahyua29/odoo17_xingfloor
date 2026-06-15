from odoo import fields, models, api, _
from datetime import timedelta, datetime, date

class XfSubconReportXlsx(models.AbstractModel):
    _name = 'report.xingfloor_custom.xf_subcon_report_xlsx'
    _description = 'Xingfloor Subcon Report Xlsx'
    _inherit = 'report.report_xlsx.abstract'
    
    def generate_xlsx_report(self, workbook, data, wizard):
        contractor_ids = self.env['xf.contractor'].search([], order='subcon_report_sequence asc')

        for obj in wizard:
            start_date = obj.start_date
            end_date = obj.end_date
            sheet = workbook.add_worksheet('Subcon Report')
            sheet.set_column(0, 0, 20)
            sheet.set_column(1, 1, 20)
            sheet.set_column(2, 2, 20)
            sheet.set_column(3, 3, 20)
            sheet.set_column(4, 4, 20)
            sheet.set_column(5, 5, 20)
            sheet.set_column(6, 6, 20)
            sheet.set_column(7, 7, 20)

            title1 = workbook.add_format()
            title1.set_bold()
            # title1.set_border(1)
            title1.set_align('center')
            title1.set_align('vcenter')
            title1.set_text_wrap()
            title1.set_font_size(11)
            title1.set_underline(1)
            title2 = workbook.add_format({'fg_color':'#95003a', 'font_color': '#FFFFFF','font_name': 'Montserrat Medium'})
            title2.set_font_size(10)
            title2.set_align('left')
            title2.set_align('vcenter')
            title2.set_text_wrap()
            title2.set_align('Arial')
            title2.set_bold()
            title3 = workbook.add_format()
            title3.set_bold()
            title3.set_border(1)
            title3.set_align('left')
            title3.set_align('vcenter')
            title3.set_text_wrap()
            title3.set_font_size(10)
            title4 = workbook.add_format()
            title4.set_bold()
            title4.set_align('center')
            title4.set_align('vcenter')
            title4.set_text_wrap()
            title4.set_font_size(8)
            title4.set_top(1)
            title4.set_bottom(1)
            content1 = workbook.add_format()
            # content1.set_border(1)
            content1.set_align('center')
            content1.set_align('vcenter')
            content1.set_text_wrap()
            content1.set_font_size(8)
            content2 = workbook.add_format()
            content2.set_border(1)
            content2.set_align('left')
            content2.set_align('vcenter')
            content2.set_text_wrap()
            content2.set_font_size(8)
            content3 = workbook.add_format()
            # content3.set_border(1)
            content3.set_align('right')
            content3.set_align('vcenter')
            content3.set_text_wrap()
            content3.set_font_size(8)
            content3_red = workbook.add_format()
            # content3.set_border(1)
            content3_red.set_align('right')
            content3_red.set_align('vcenter')
            content3_red.set_text_wrap()
            content3_red.set_font_size(8)
            content3_red.set_font_color('red')
            content_red = workbook.add_format()
            content_red.set_align('center')
            content_red.set_align('vcenter')
            content_red.set_text_wrap()
            content_red.set_font_size(8)
            content_red.set_font_color('red')
            table_currency_idr = workbook.add_format({'align': 'right','border':0, 'font_size':8, 'valign': 'vcenter','font_color': 'black'})
            table_currency_idr.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')

            period_from = wizard.start_date.strftime('%d/%m/%Y')
            period_to = wizard.end_date.strftime('%d/%m/%Y')

            month_txt = f'Period: {period_from} - {period_to}'

            row = 0

            company = self.env.company
            details = f"Subcon Report - ({month_txt})"
            if company.xf_report_xlsx_header and company.xf_soa_report_xlsx_details:
                sheet.merge_range('A1:I1', company.xf_report_xlsx_header, title1)
            else:
                sheet.merge_range('A1:I1', 'XING TEK FLOORING PTE LTD', title1)

            sheet.merge_range('A2:I2', details, title1)

            row += 3

            sheet.write(row, 0, 'Contractor', title4)
            sheet.write(row, 1, 'Customer Name', title4)
            sheet.write(row, 2, 'Sales Order', title4)
            sheet.write(row, 3, 'Total SQFT', title4)
            sheet.write(row, 4, 'Installation Type', title4)
            sheet.write(row, 5, 'Jobsite Address', title4)
            sheet.write(row, 6, 'Sales Order Amount before GST', title4)
            sheet.write(row, 7, 'Sales Order Amount after GST', title4)
            row += 1

            for contractor in contractor_ids:
                sale_order_ids = self.env['sale.order'].search([
                    ('xf_contractor_id', '=', contractor.id),
                    ('state', '=', 'sale'),
                    ('date_order', '>=', start_date),
                    ('date_order', '<=', end_date),
                ])

                for sale_order in sale_order_ids:
                    total_sqft = sum(sale_order.order_line.mapped('sqft'))
                    installation_type_ids = sale_order.order_line.mapped('installation_type_id')
                    installation_type = ', '.join([x.name for x in installation_type_ids])

                    # Contractor
                    sheet.write(row, 0, contractor.name, content3)
                    # Customer Name
                    sheet.write(row, 1, sale_order.partner_id.name, content3)
                    # Sales Order
                    sheet.write(row, 2, sale_order.name, content3)
                    # Total SQFT
                    sheet.write(row, 3, total_sqft, content3)
                    # Installation Type
                    sheet.write(row, 4, installation_type, content3)
                    # Jobsite Address
                    sheet.write(row, 5, sale_order.jobsite_address, content3)
                    # Sales Order Amount before GST
                    sheet.write(row, 6, sale_order.amount_untaxed, content3)
                    # Sales Order Amount after GST
                    sheet.write(row, 7, sale_order.amount_total, content3)
                    row += 1

